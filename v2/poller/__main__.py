"""Poller entry point.

    uv run python -m poller                 # one pass: fetch all active listings, record changes
    uv run python -m poller --dry-run       # print config only; no fetching, no writes
    uv run python -m poller --fetch URL --brand Adidas   # print one Shopify page's sizes, no writes
    uv run python -m poller --check-db      # open the local SQLite db and count rows
"""

from __future__ import annotations

import argparse
import logging
import sys

from sneakerping.config import Config, load_config
from sneakerping.fetchers import shopify
from sneakerping.fetchers.base import FetchResult, PoliteClient
from sneakerping.settings import get_settings
from sneakerping.sizes import format_uk
from sneakerping.store import Store

from .run import RunReport, run_once


def print_config(cfg: Config) -> None:
    active = cfg.active_skus()
    print(f"{len(active)} active SKUs, {len(cfg.active_listings())} listings, "
          f"{len(cfg.sellers)} sellers, {len(cfg.paid_users)} paid users\n")
    for sku in active:
        listings = cfg.listings_for(sku.sku_id)
        code = f" ({sku.style_code})" if sku.style_code else ""
        print(f"{sku.sku_id}  {sku.name}{code}  [{len(listings)} listings]")
        for lst in listings:
            seller = cfg.seller_for(lst.store)
            conf = seller.confidence.value if seller else "no seller row"
            aff = "affiliate" if lst.affiliate_url else "NO affiliate"
            print(f"    {lst.store:<14} {lst.fetch_method.value:<10} {conf:<13} {aff:<12} {lst.url}")
    print_problems(cfg)


def print_problems(cfg: Config) -> None:
    if cfg.problems:
        print(f"\n{len(cfg.problems)} config problem(s):")
        for p in cfg.problems:
            print(f"  - {p}")


def format_sizes(r: FetchResult) -> str:
    cells = []
    for uk, s in sorted(r.sizes.items()):
        mark = f"₹{s.price:,}" if s.in_stock and s.price is not None else "—"
        cells.append(f"UK{format_uk(uk)} {mark}")
    return "  ".join(cells)


def print_result(label: str, r: FetchResult) -> None:
    if not r.ok:
        print(f"{label}: FAILED ({r.error})")
        return
    in_stock = sum(s.in_stock for s in r.sizes.values())
    mrp = f" (MRP ₹{r.mrp:,})" if r.mrp and r.price and r.mrp > r.price else ""
    price = f"₹{r.price:,}" if r.price else "?"
    print(f"{label}: {price}{mrp}, {in_stock}/{len(r.sizes)} sizes in stock")
    print(f"    {format_sizes(r)}")
    if r.unknown_labels:
        print(f"    skipped unknown size labels: {r.unknown_labels}")


def print_report(cfg: Config, report: RunReport) -> None:
    for lr in report.listings:
        sku = cfg.skus[lr.listing.sku_id]
        label = f"{lr.listing.store} · {sku.name}"
        if lr.result is None:
            print(f"{label}: {lr.note}")
            continue
        print_result(label, lr.result)
        if lr.outcome and not lr.outcome.ok:
            print(f"    {lr.outcome.consecutive_failures} failure(s) in a row; last good snapshot kept")
        for c in lr.outcome.changes if lr.outcome else []:
            if c.is_first_sighting:
                continue
            what = ("RESTOCK" if c.restocked else "PRICE DROP" if c.price_dropped
                    else "sold out" if not c.new_in_stock else "price up")
            print(f"    {what}: UK{format_uk(c.uk_size)} ₹{c.old_price} -> ₹{c.new_price}")
    first = sum(c.is_first_sighting for c in report.changes)
    print(f"\n{len(report.listings)} listings, {len(report.changes)} size changes recorded "
          f"({first} first sightings)")
    for lr in report.admin_alerts:
        print(f"ADMIN ALERT: {lr.listing.listing_id} failed 3 times in a row ({lr.result.error})")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="poller")
    parser.add_argument("--dry-run", action="store_true",
                        help="load config and print what would be polled; fetch and write nothing")
    parser.add_argument("--check-db", action="store_true", help="open the local SQLite db and count rows")
    parser.add_argument("--fetch", metavar="URL", help="fetch one Shopify product URL and print sizes")
    parser.add_argument("--brand", default="", help="brand for --fetch (needed for US/EU conversion)")
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
    logging.getLogger("httpx").setLevel(logging.WARNING)

    settings = get_settings()

    if args.fetch:
        client = PoliteClient(settings)
        print_result(args.fetch, shopify.fetch(client, args.fetch, args.brand))
        return 0

    print(f"config: {settings.config_csv_dir} · db: {settings.db_path}")
    if args.check_db:
        with Store(settings.db_path) as store:
            print(store.counts())

    cfg = load_config(settings)
    if args.dry_run:
        print_config(cfg)
        return 1 if cfg.fatal else 0
    if args.check_db:
        return 0
    if cfg.fatal:
        print("config is unusable, not polling:", *cfg.problems, sep="\n  ")
        return 1

    client = PoliteClient(settings)
    try:
        with Store(settings.db_path) as store:
            report = run_once(cfg, store, client)
    finally:
        client.close()
    print_report(cfg, report)
    return 0


if __name__ == "__main__":
    sys.exit(main())
