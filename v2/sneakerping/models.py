"""Rows of the config sheet. Values arrive as loosely typed sheet cells, so validators are lenient
about format (₹, commas, Y/N/TRUE) but strict about meaning (unknown enum values are errors)."""

from __future__ import annotations

import re
from datetime import datetime
from enum import StrEnum

from pydantic import BaseModel, ConfigDict, field_validator

_TRUE = {"y", "yes", "true", "1", "✓"}
_FALSE = {"n", "no", "false", "0", ""}


def parse_bool(v: object) -> bool:
    if isinstance(v, bool):
        return v
    s = str(v).strip().lower()
    if s in _TRUE:
        return True
    if s in _FALSE:
        return False
    raise ValueError(f"expected Y/N, got {v!r}")


def parse_rupees(v: object) -> int | None:
    """'₹10,999', '10999', 10999.0, 'Rs. 10,999' -> 10999. Blank -> None."""
    if v is None or isinstance(v, bool):
        return None
    if isinstance(v, int | float):
        return round(v)
    s = re.sub(r"(?i)rs\.?|inr|₹|,|\s", "", str(v))
    if not s:
        return None
    return round(float(s))


def blank_to_none(v: object) -> object:
    return None if isinstance(v, str) and not v.strip() else v


class _Row(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="ignore")


class Sku(_Row):
    sku_id: str
    brand: str
    model: str
    colorway: str = ""
    style_code: str = ""
    active: bool = True

    @field_validator("active", mode="before")
    @classmethod
    def _active_bool(cls, v: object) -> bool:
        return parse_bool(v)

    @property
    def name(self) -> str:
        return " ".join(p for p in (self.brand, self.model, self.colorway) if p)


class FetchMethod(StrEnum):
    shopify_js = "shopify_js"
    direct = "direct"
    distill = "distill"
    manual = "manual"


class Listing(_Row):
    listing_id: str
    sku_id: str
    store: str
    url: str
    fetch_method: FetchMethod
    affiliate_url: str | None = None
    commission_pct: float | None = None  # used for the "highest commission wins a price tie" rule
    # Which system the store's bare size numbers use for this listing (uk/us/eu). Blank = trust the
    # page's own label. Set it when a page's labels are wrong (e.g. VegNonVeg shows New Balance
    # in US sizes under a "UK SIZE" header).
    size_system: str | None = None

    @field_validator("affiliate_url", "commission_pct", "size_system", mode="before")
    @classmethod
    def _blank(cls, v: object) -> object:
        return blank_to_none(v)

    @field_validator("size_system")
    @classmethod
    def _system(cls, v: str | None) -> str | None:
        if v is None:
            return None
        v = v.lower()
        if v not in ("uk", "us", "eu"):
            raise ValueError(f"size_system must be uk, us or eu, got {v!r}")
        return v

    @field_validator("fetch_method", mode="before")
    @classmethod
    def _method(cls, v: object) -> object:
        return str(v).strip().lower()

    @field_validator("url", "affiliate_url")
    @classmethod
    def _http(cls, v: str | None) -> str | None:
        if v is not None and not v.startswith(("http://", "https://")):
            raise ValueError(f"not an http(s) URL: {v!r}")
        return v

    @property
    def buy_url(self) -> str:
        return self.affiliate_url or self.url


class StockType(StrEnum):
    in_hand = "in_hand"
    sourced = "sourced"


class Confidence(StrEnum):
    high = "High"
    medium = "Medium"
    low = "Low"


class Seller(_Row):
    store: str
    authorized: bool
    trustpilot_score: float | None = None
    return_policy: str = ""
    typical_delivery_days: str = ""  # free text like "2-4" so it can be shown as-is
    stock_type: StockType = StockType.in_hand
    confidence: Confidence

    @field_validator("authorized", mode="before")
    @classmethod
    def _authorized_bool(cls, v: object) -> bool:
        return parse_bool(v)

    @field_validator("trustpilot_score", mode="before")
    @classmethod
    def _blank(cls, v: object) -> object:
        return blank_to_none(v)

    @field_validator("typical_delivery_days", mode="before")
    @classmethod
    def _days(cls, v: object) -> str:
        return "" if v is None else str(v)

    @field_validator("stock_type", mode="before")
    @classmethod
    def _stock(cls, v: object) -> object:
        return blank_to_none(str(v).strip().lower()) or StockType.in_hand

    @field_validator("confidence", mode="before")
    @classmethod
    def _conf(cls, v: object) -> object:
        return str(v).strip().capitalize()


class ManualPrice(_Row):
    listing_id: str
    uk_size: float
    price: int
    in_stock: bool
    updated_at: datetime | None = None

    @field_validator("in_stock", mode="before")
    @classmethod
    def _in_stock_bool(cls, v: object) -> bool:
        return parse_bool(v)

    @field_validator("price", mode="before")
    @classmethod
    def _price(cls, v: object) -> object:
        p = parse_rupees(v)
        if p is None:
            raise ValueError("price is required")
        return p

    @field_validator("updated_at", mode="before")
    @classmethod
    def _blank(cls, v: object) -> object:
        return blank_to_none(v)


class PaidUser(_Row):
    telegram_username: str
    razorpay_payment_id: str = ""
    paid_on: str = ""

    @field_validator("telegram_username")
    @classmethod
    def _username(cls, v: str) -> str:
        # Matched case-insensitively against Telegram usernames; people often type the @.
        v = v.removeprefix("@").lower()
        if not v:
            raise ValueError("telegram_username is required")
        return v

    @field_validator("razorpay_payment_id", "paid_on", mode="before")
    @classmethod
    def _text(cls, v: object) -> str:
        return "" if v is None else str(v)
