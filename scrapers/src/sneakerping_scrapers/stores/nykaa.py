"""Nykaa Fashion (also sells Nike India's catalogue).

search : rest/appapi search JSON (price, mrp, image url -> style code for ASICS etc.)
fetch  : rest/appapi V3 product JSON (V2 omits the vendor) -> sizeOptions with isOutOfStock, stock_remaining,
         per-size price, vendor, delivery date text, return period.
pincode: the same V3 product call with `&pincode=` (what the PDP's "Check delivery date" box sends)
         adds `edd_info` -> serviceable, delivery estimate, COD. One answer per product, not per size.
"""

from __future__ import annotations

import re
from urllib.parse import urljoin

from ..http import FetchError
from ..models import Delivery, ListingSnapshot, SearchHit, SellerLabel, SizeOffer, StockState, Store
from ..util import find_style_code, norm_style, parse_uk_size, to_int
from ._mkt_pincode import valid_pincode, parse_edd
from .base import ListingRef, StoreAdapter

BASE = "https://www.nykaafashion.com"

# Nykaa vendor ids we've identified. Extend as new ones show up in logs.
VENDORS: dict[str, tuple[str, SellerLabel]] = {
    "ASIPL": ("ASICS India", SellerLabel.BRAND),
}

_IMG_STYLE = re.compile(r"(1[012]\d{2}[AB]\d{3})(\d{3})")


def _style_from_image(url: str | None) -> str | None:
    if not url:
        return None
    m = _IMG_STYLE.search(url.split("/")[-1])
    return "".join(m.groups()) if m else find_style_code(url)


def _vendor(vendor_id: str | None, vendor_type: str | None) -> tuple[str | None, SellerLabel]:
    if vendor_id in VENDORS:
        return VENDORS[vendor_id]
    if vendor_type and vendor_type != "MP":
        return "Nykaa", SellerLabel.STORE
    if vendor_id:
        return vendor_id, SellerLabel.THIRD_PARTY
    return None, SellerLabel.UNKNOWN


def _strip_tags(s: str | None) -> str | None:
    return re.sub(r"<[^>]+>", "", s).strip() if s else None


class Nykaa(StoreAdapter):
    store = Store.NYKAA

    def search(self, query: str) -> list[SearchHit]:
        data = self.http.get_json(
            f"{BASE}/rest/appapi/V2/categories/products",
            params={"searchTerm": query, "PageSize": 36, "currentPage": 1, "sort": "popularity"},
        )
        hits = []
        for p in (data.get("response") or {}).get("products") or []:
            hits.append(
                SearchHit(
                    store=Store.NYKAA,
                    store_product_id=str(p["id"]),
                    url=urljoin(BASE, p.get("actionUrl") or f"/p/{p['id']}"),
                    title=f"{p.get('title', '')} {p.get('subTitle', '')}".strip(),
                    brand=p.get("title"),
                    price=to_int(p.get("discountedPrice")),
                    mrp=to_int(p.get("price")),
                    style_code=norm_style(_style_from_image(p.get("imageUrl"))),
                    available=not bool(p.get("isOutOfStock")),
                )
            )
        return hits

    def fetch(self, ref: ListingRef, want_sizes: set[float] | None = None) -> ListingSnapshot:
        data = self.http.get_json(f"{BASE}/rest/appapi/V3/products/id/{ref.store_product_id}")
        return self.parse_product(data, ref)

    @staticmethod
    def parse_product(data: dict, ref: ListingRef) -> ListingSnapshot:
        p = ((data or {}).get("response") or {}).get("product")
        if not p:
            raise FetchError("nykaa: no product in response")
        offers = []
        size_opts = p.get("sizeOptions") or []
        if isinstance(size_opts, dict):  # V3 wraps the list as {"title":..., "options": [...]}
            size_opts = size_opts.get("options") or []
        for o in size_opts:
            size = o.get("sizeName") or ""
            # The V2 API puts the vendor on each size; V3 also has it on the parent.
            seller, label = _vendor(o.get("vendor_id") or p.get("vendor_id"), o.get("vendor_type") or p.get("vendor_type"))
            left = o.get("stock_remaining")
            if o.get("isOutOfStock"):
                stock = StockState.OUT
            elif left is not None and int(left) <= 3:
                stock = StockState.LOW
            else:
                stock = StockState.IN_STOCK
            offers.append(
                SizeOffer(
                    size_label=size,
                    size_uk=parse_uk_size(size),
                    stock=stock,
                    price=to_int(o.get("discountedPrice")),
                    mrp=to_int(o.get("price")),
                    stock_left=to_int(left),
                    seller=seller,
                    seller_label=label,
                    variant_id=str(o.get("id")),
                )
            )
        return ListingSnapshot(
            store=Store.NYKAA,
            store_product_id=str(p.get("id") or ref.store_product_id),
            url=urljoin(BASE, p.get("action_url") or ref.url),
            title=f"{p.get('title', '')} {p.get('subTitle', '')}".strip() or ref.title,
            colour=p.get("product_detail_color") or (p.get("color") or {}).get("name"),
            style_code=norm_style(_style_from_image(p.get("imageUrl"))),
            delivery_text=_strip_tags((p.get("delivery_details") or {}).get("text")),
            return_days=to_int(p.get("return_period")),
            offers=offers,
        )

    def check_pincode(
        self, ref: ListingRef, pincode: str, variant_id: str | None = None, size_uk: float | None = None
    ) -> Delivery:
        if not valid_pincode(pincode):
            return Delivery(pincode=pincode, serviceable=None, note="not a 6-digit Indian pincode")
        try:
            data = self.http.get_json(
                f"{BASE}/rest/appapi/V3/products/id/{ref.store_product_id}",
                params={
                    "currency": "INR",
                    "country_code": "IN",
                    "size_data": "true",
                    "store_version": "v1",
                    "catalog_tag_filter": "fashion_web",
                    "pincode": pincode,
                    "platform": "MSITE",
                },
            )
        except FetchError as exc:  # includes Blocked: stay "unknown"
            return Delivery(pincode=pincode, serviceable=None, note=f"nykaa check failed: {exc}")
        return Nykaa.parse_pincode(data, pincode)

    @staticmethod
    def parse_pincode(data: dict, pincode: str) -> Delivery:
        p = ((data or {}).get("response") or {}).get("product") or {}
        edd = p.get("edd_info")
        if not edd:
            return Delivery(pincode=pincode, serviceable=None, note="no edd_info in response")
        return parse_edd(edd, pincode, free_delivery=bool((p.get("delivery_details") or {}).get("is_free_delivery")))
