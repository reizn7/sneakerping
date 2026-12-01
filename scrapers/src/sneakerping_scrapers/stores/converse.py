"""Converse India (converse.in, Shopify).

search : /search/suggest.json (max 10 results per query, so discovery needs a few queries)
fetch  : /products/<handle>.js -> one product per colourway; variants are "<colour> / <n> UK" with
         price (paise), availability and a SKU like 162050C-Black-9 (style code 162050C / A18851C).

Caveats: Shopify exposes only available true/false (no units left, so no LOW). `compare_at_price`
is empty unless the item is discounted, so mrp falls back to the price. The site does not name the
operating company, so seller is "Converse India" (BRAND).
"""

from __future__ import annotations

import re

from ..models import Delivery, ListingSnapshot, SearchHit, SellerLabel, SizeOffer, StockState, Store
from ..util import norm_style, parse_uk_size, to_int
from .base import ListingRef, StoreAdapter
from .shopify import bad_pincode, policy_delivery

BASE = "https://converse.in"
SELLER = "Converse India"

# 162050C, A18851C, 172354C (6 digits or A + 5 digits, then C)
_STYLE = re.compile(r"\b(A\d{5}C|\d{6}C)\b", re.I)


def find_converse_style(text: str | None) -> str | None:
    m = _STYLE.search(text or "")
    return norm_style(m.group(1)) if m else None


def _rupees(paise) -> int | None:
    v = to_int(paise)
    return round(v / 100) if v is not None else None


class Converse(StoreAdapter):
    store = Store.CONVERSE

    def search(self, query: str) -> list[SearchHit]:
        data = self.http.get_json(
            f"{BASE}/search/suggest.json",
            params={
                "q": query,
                "resources[type]": "product",
                "resources[limit]": 10,
                "resources[options][unavailable_products]": "last",
            },
        )
        return self.parse_suggest(data)

    @staticmethod
    def parse_suggest(data: dict) -> list[SearchHit]:
        hits = []
        for p in ((data.get("resources") or {}).get("results") or {}).get("products") or []:
            tags = " ".join(p.get("tags") or []).lower()
            if tags and "sneaker" not in tags and "shoe" not in tags:
                continue  # hoodies, bags, socks...
            hits.append(
                SearchHit(
                    store=Store.CONVERSE,
                    store_product_id=p["handle"],
                    url=f"{BASE}/products/{p['handle']}",
                    title=p.get("title", ""),
                    brand=p.get("vendor"),
                    price=to_int(p.get("price")),
                    mrp=to_int(p.get("compare_at_price_max")) or None,
                    style_code=find_converse_style(p["handle"]),
                    available=p.get("available"),
                )
            )
        return hits

    def fetch(self, ref: ListingRef, want_sizes: set[float] | None = None) -> ListingSnapshot:
        data = self.http.get_json(f"{BASE}/products/{ref.store_product_id}.js")
        return self.parse_product(data, ref)

    def check_pincode(
        self, ref: ListingRef, pincode: str, variant_id: str | None = None, size_uk: float | None = None
    ) -> Delivery:
        """The product page's "Check Expected Delivery Date" box makes no request: its script
        shows "today + 7 days" for any 6 digits. That is not a serviceability check, so we only
        report the shipping policy (/policies/shipping-policy, checked 1 Dec 2026)."""
        return bad_pincode(pincode) or policy_delivery(
            pincode,
            "Free shipping pan-India per store policy; product page box shows a fixed +7 days for any pincode (no real check)",
            eta_text="5-7 business working days",
        )

    @staticmethod
    def parse_product(p: dict, ref: ListingRef) -> ListingSnapshot:
        offers, style, colour = [], None, None
        for v in p.get("variants") or []:
            colour = colour or v.get("option1")
            label = v.get("option2") or v.get("title") or ""  # "9 UK"
            style = style or find_converse_style(v.get("sku"))
            price = _rupees(v.get("price"))
            offers.append(
                SizeOffer(
                    size_label=label,
                    size_uk=parse_uk_size(label),
                    stock=StockState.IN_STOCK if v.get("available") else StockState.OUT,
                    price=price,
                    mrp=_rupees(v.get("compare_at_price")) or price,
                    seller=SELLER,
                    seller_label=SellerLabel.BRAND,
                    variant_id=str(v.get("id")),
                )
            )
        handle = p.get("handle") or ref.store_product_id
        return ListingSnapshot(
            store=Store.CONVERSE,
            store_product_id=handle,
            url=f"{BASE}/products/{handle}",
            title=p.get("title") or ref.title,
            colour=colour,
            style_code=style or find_converse_style(handle),
            offers=offers,
        )
