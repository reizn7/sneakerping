"""Plain data types shared by every store adapter."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from enum import StrEnum


class Store(StrEnum):
    MYNTRA = "myntra"
    AJIO = "ajio"
    FLIPKART = "flipkart"
    NYKAA = "nykaa"
    SUPERKICKS = "superkicks"
    VEGNONVEG = "vegnonveg"
    # added in round 2 (adapters may be missing if the store refused us — see README)
    AMAZON = "amazon"
    TATACLIQ = "tatacliq"
    NIKE = "nike"
    ADIDAS = "adidas"
    PUMA = "puma"
    ASICS = "asics"
    NEWBALANCE = "newbalance"
    ONITSUKA = "onitsuka"
    CONVERSE = "converse"
    LIMITEDEDT = "limitededt"
    CREPDOG = "crepdog"
    HUSTLECULTURE = "hustleculture"
    HYPEFLY = "hypefly"
    MAINSTREET = "mainstreet"
    CULTURECIRCLE = "culturecircle"


class SellerLabel(StrEnum):
    BRAND = "brand"  # sold by the brand's own Indian entity (ASICS India, Nike India, ...)
    STORE = "store"  # sold by an authorised retailer itself (Superkicks, VegNonVeg, ...)
    RESELLER = "reseller"  # resale platform/boutique; often "sourced after payment"
    THIRD_PARTY = "third_party"  # any other marketplace seller
    UNKNOWN = "unknown"  # store doesn't expose the seller


class StockState(StrEnum):
    IN_STOCK = "in_stock"
    LOW = "low"  # store says "only N left" / "scarcity"
    OUT = "out"


@dataclass(slots=True)
class SearchHit:
    """One product card from a store's search results."""

    store: Store
    store_product_id: str
    url: str
    title: str
    brand: str | None = None
    colour: str | None = None
    price: int | None = None
    mrp: int | None = None
    style_code: str | None = None  # normalised, e.g. "1201A995200"
    available: bool | None = None


@dataclass(slots=True)
class SizeOffer:
    """Price and stock for one UK size of one listing."""

    size_label: str  # as the store shows it ("UK 9", "9", "6 (EU 39)")
    size_uk: float | None  # parsed UK size, None if unknown system
    stock: StockState
    price: int | None  # what the store charges for this size now (INR)
    mrp: int | None = None
    offer_price: int | None = None  # coupon/"best price" the store advertises, if any
    stock_left: int | None = None
    seller: str | None = None
    seller_label: SellerLabel = SellerLabel.UNKNOWN
    variant_id: str | None = None  # store's id for this size (sku/pid/variant)


@dataclass(slots=True)
class Delivery:
    """Can this listing/size be delivered to a pincode, and when.

    `serviceable` is None when the store gives us no way to check (shown as
    "check on the store's page"), never guessed.
    """

    pincode: str
    serviceable: bool | None
    eta_text: str | None = None  # store's own wording, e.g. "Delivery by Thu, 4 Dec"
    eta_days: int | None = None  # days from today if we can work it out
    cod: bool | None = None
    fee: int | None = None  # delivery charge in INR if the store states one
    note: str | None = None  # e.g. "ships pan-India per store policy"


@dataclass(slots=True)
class ListingSnapshot:
    """Everything one fetch of one listing told us."""

    store: Store
    store_product_id: str
    url: str
    title: str
    offers: list[SizeOffer] = field(default_factory=list)
    colour: str | None = None
    style_code: str | None = None
    delivery_text: str | None = None
    return_days: int | None = None
    fetched_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))

    def in_stock_sizes(self) -> list[float]:
        return sorted(o.size_uk for o in self.offers if o.size_uk is not None and o.stock != StockState.OUT)

    def to_dict(self) -> dict:
        d = asdict(self)
        d["fetched_at"] = self.fetched_at.isoformat()
        return d
