"""Load the co-founder-edited config (local CSVs, one per sheet tab) into validated models.

A bad row never crashes a run: it is skipped and reported in `Config.problems`, so one typo in
the sheet can't stop alerts for every other shoe. Loaded once per process (cached per run).
"""

from __future__ import annotations

import csv
import logging
from collections.abc import Iterable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from pydantic import BaseModel, ValidationError

from .models import Listing, ManualPrice, PaidUser, Seller, Sku
from .settings import Settings, get_settings

log = logging.getLogger(__name__)

# Tabs the code reads, with the model each row must satisfy.
READ_TABS: dict[str, type[BaseModel]] = {
    "skus": Sku,
    "listings": Listing,
    "sellers": Seller,
    "manual_prices": ManualPrice,
    "paid_users": PaidUser,
}
REQUIRED_TABS = ("skus", "listings", "sellers")

# Tabs the code writes (requests, daily metrics).
WRITE_TABS: dict[str, list[str]] = {
    "requests": ["ts", "telegram_user_id", "username", "text"],
    "metrics": [
        "date", "new_users_a", "new_users_b", "new_users_other", "users_with_watch",
        "founding_members", "alerts_free", "alerts_founding", "clicks", "click_through",
        "followups_bought", "followups_arrived", "avg_days_to_arrive",
    ],
}


def tab_headers(tab: str) -> list[str]:
    if tab in WRITE_TABS:
        return WRITE_TABS[tab]
    return list(READ_TABS[tab].model_fields)


def store_key(name: str) -> str:
    return name.strip().casefold()


@dataclass
class Config:
    skus: dict[str, Sku] = field(default_factory=dict)
    listings: list[Listing] = field(default_factory=list)
    sellers: dict[str, Seller] = field(default_factory=dict)  # keyed by store_key()
    manual_prices: list[ManualPrice] = field(default_factory=list)
    paid_users: list[PaidUser] = field(default_factory=list)
    problems: list[str] = field(default_factory=list)
    fatal: bool = False  # a required tab is missing or unreadable

    def active_skus(self) -> list[Sku]:
        return [s for s in self.skus.values() if s.active]

    def listings_for(self, sku_id: str) -> list[Listing]:
        return [lst for lst in self.listings if lst.sku_id == sku_id]

    def active_listings(self) -> list[Listing]:
        active = {s.sku_id for s in self.active_skus()}
        return [lst for lst in self.listings if lst.sku_id in active]

    def seller_for(self, store: str) -> Seller | None:
        return self.sellers.get(store_key(store))

    def paid_usernames(self) -> set[str]:
        return {u.telegram_username for u in self.paid_users}


def _normalize_header(h: str) -> str:
    return h.strip().lower().replace(" ", "_")


def _clean_rows(rows: Iterable[dict[str, Any]]) -> list[tuple[int, dict[str, Any]]]:
    """Normalize headers, drop fully blank rows. Returns (sheet row number, row); header is row 1."""
    out = []
    for i, row in enumerate(rows, start=2):
        row = {_normalize_header(str(k)): v for k, v in row.items() if k is not None and str(k).strip()}
        if all(v is None or str(v).strip() == "" for v in row.values()):
            continue
        out.append((i, row))
    return out


def _format_error(e: ValidationError) -> str:
    return "; ".join(
        f"{'.'.join(str(p) for p in err['loc']) or 'row'}: {err['msg']}" for err in e.errors()
    )


def build_config(raw: dict[str, list[dict[str, Any]] | None]) -> Config:
    """`raw` maps tab name -> list of row dicts (None if the tab is missing)."""
    cfg = Config()
    parsed: dict[str, list[Any]] = {}

    for tab, model in READ_TABS.items():
        rows = raw.get(tab)
        if rows is None:
            if tab in REQUIRED_TABS:
                cfg.problems.append(f"{tab}: tab is missing")
                cfg.fatal = True
            parsed[tab] = []
            continue
        items = []
        for rownum, row in _clean_rows(rows):
            try:
                items.append(model.model_validate(row))
            except ValidationError as e:
                cfg.problems.append(f"{tab} row {rownum}: skipped ({_format_error(e)})")
        parsed[tab] = items

    for sku in parsed["skus"]:
        if sku.sku_id in cfg.skus:
            cfg.problems.append(f"skus: duplicate sku_id {sku.sku_id!r}, kept the first")
            continue
        cfg.skus[sku.sku_id] = sku

    for seller in parsed["sellers"]:
        key = store_key(seller.store)
        if key in cfg.sellers:
            cfg.problems.append(f"sellers: duplicate store {seller.store!r}, kept the first")
            continue
        cfg.sellers[key] = seller

    seen_listing_ids: set[str] = set()
    for lst in parsed["listings"]:
        if lst.listing_id in seen_listing_ids:
            cfg.problems.append(f"listings: duplicate listing_id {lst.listing_id!r}, skipped")
            continue
        if lst.sku_id not in cfg.skus:
            cfg.problems.append(f"listings: {lst.listing_id} points at unknown sku_id {lst.sku_id!r}, skipped")
            continue
        seen_listing_ids.add(lst.listing_id)
        if store_key(lst.store) not in cfg.sellers:
            cfg.problems.append(
                f"listings: {lst.listing_id} store {lst.store!r} has no row in sellers "
                "(no confidence label until added)"
            )
        if lst.affiliate_url is None:
            cfg.problems.append(f"listings: {lst.listing_id} has no affiliate_url (Buy uses the plain URL)")
        cfg.listings.append(lst)

    for mp in parsed["manual_prices"]:
        if mp.listing_id not in seen_listing_ids:
            cfg.problems.append(f"manual_prices: unknown listing_id {mp.listing_id!r}, skipped")
            continue
        cfg.manual_prices.append(mp)

    cfg.paid_users = parsed["paid_users"]
    return cfg


# ---------------------------------------------------------------- sources


def read_csv_dir(directory: Path) -> dict[str, list[dict[str, Any]] | None]:
    raw: dict[str, list[dict[str, Any]] | None] = {}
    for tab in READ_TABS:
        path = directory / f"{tab}.csv"
        if not path.exists():
            raw[tab] = None
            continue
        with path.open(newline="", encoding="utf-8") as f:
            raw[tab] = list(csv.DictReader(f))
    return raw


_cached: Config | None = None


def load_config(settings: Settings | None = None, *, refresh: bool = False) -> Config:
    global _cached
    if _cached is not None and not refresh:
        return _cached
    settings = settings or get_settings()
    try:
        raw = read_csv_dir(settings.config_csv_dir)
    except Exception as e:
        log.exception("could not read config")
        return Config(problems=[f"config source unreadable: {e}"], fatal=True)
    _cached = build_config(raw)
    for p in _cached.problems:
        log.warning("config: %s", p)
    return _cached
