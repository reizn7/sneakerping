"""Reusable Shopify adapter.

search : /search/suggest.json (max 10 products per query), unavailable products last
fetch  : /products/<handle>.js -> variants with per-size price (paise), compare_at_price,
         availability and a SKU that may embed the brand style code.
Subclasses set `store`, `base_url`, `seller_name`, `seller_label` and may override
`size_label`, `delivery_text` or `parse_product` hooks.
"""

from __future__ import annotations

import re

from ..http import FetchError
from ..models import Delivery, ListingSnapshot, SearchHit, SellerLabel, SizeOffer, StockState, Store
from ..util import find_style_code, norm_style, parse_uk_size, to_int
from .base import ListingRef, StoreAdapter


PINCODE_RE = re.compile(r"^[1-9]\d{5}$")


def bad_pincode(pincode: str) -> Delivery | None:
    """A Delivery to return straight away when `pincode` is not a 6-digit Indian pincode."""
    if PINCODE_RE.match(pincode or ""):
        return None
    return Delivery(pincode=pincode, serviceable=None, note="Not a valid 6-digit Indian pincode")


def policy_delivery(pincode: str, policy: str, eta_text: str | None = None, extra: str | None = None) -> Delivery:
    """Stores with no pincode checker on the product page: never True/False, only what the
    store's own shipping policy says."""
    note = "; ".join(x for x in (policy, extra) if x)
    return Delivery(pincode=pincode, serviceable=None, eta_text=eta_text, note=note)


def rupees(paise) -> int | None:
    v = to_int(paise)
    return round(v / 100) if v is not None else None


class ShopifyAdapter(StoreAdapter):
    store: Store
    base_url: str
    seller_name: str
    seller_label: SellerLabel = SellerLabel.STORE
    # No pincode checker on these stores' product pages (verified Dec 2026): answer from the
    # shipping-policy page, serviceable stays None. Subclasses fill these in.
    policy_note: str = ""
    policy_eta: str | None = None
    sourcing_note: bool = False  # resellers: append the product's own "ships in N days" text

    def search(self, query: str) -> list[SearchHit]:
        data = self.http.get_json(
            f"{self.base_url}/search/suggest.json",
            params={
                "q": query,
                "resources[type]": "product",
                "resources[limit]": 10,
                "resources[options][unavailable_products]": "last",
            },
        )
        return self.parse_search(data)

    @classmethod
    def parse_search(cls, data: dict) -> list[SearchHit]:
        hits = []
        for p in ((data.get("resources") or {}).get("results") or {}).get("products") or []:
            hits.append(
                SearchHit(
                    store=cls.store,
                    store_product_id=p["handle"],
                    url=f"{cls.base_url}/products/{p['handle']}",
                    title=p.get("title", ""),
                    brand=p.get("vendor"),
                    price=to_int(p.get("price")),
                    mrp=to_int(p.get("compare_at_price_max")) or None,
                    available=p.get("available"),
                )
            )
        return hits

    def fetch(self, ref: ListingRef, want_sizes: set[float] | None = None) -> ListingSnapshot:
        data = self.http.get_json(f"{self.base_url}/products/{ref.store_product_id}.js")
        return self.parse_product(data, ref)

    def check_pincode(
        self, ref: ListingRef, pincode: str, variant_id: str | None = None, size_uk: float | None = None
    ) -> Delivery:
        bad = bad_pincode(pincode)
        if bad or not self.policy_note:
            return bad or Delivery(pincode=pincode, serviceable=None)
        extra = None
        if self.sourcing_note:  # one more request: the product's variants carry the sourcing delay
            try:
                extra = self.delivery_text(self.http.get_json(f"{self.base_url}/products/{ref.store_product_id}.js"))
            except FetchError:
                extra = None
        return policy_delivery(pincode, self.policy_note, self.policy_eta, extra)

    # --- hooks ---------------------------------------------------------------
    @classmethod
    def size_label(cls, p: dict, v: dict) -> str:
        """Value of the option called 'Size' (some stores put colour or a delivery
        timeline in another option); falls back to option1 / variant title."""
        for o in p.get("options") or []:
            if str(o.get("name", "")).strip().lower() in ("size", "uk size", "shoe size"):
                return v.get(f"option{o.get('position')}") or ""
        return v.get("option1") or v.get("title") or ""

    @classmethod
    def size_uk(cls, label: str) -> float | None:
        return parse_uk_size(label)

    @classmethod
    def delivery_text(cls, p: dict) -> str | None:
        return None

    @classmethod
    def style_code(cls, p: dict, sku: str | None) -> str | None:
        """Brand style code: variant SKU first, then title/tags/description text."""
        found = find_style_code(sku)
        if found:
            return found
        desc = re.sub(r"<[^>]+>", " ", p.get("description") or "")
        return find_style_code(" ".join([p.get("title") or "", " ".join(p.get("tags") or []), desc]))

    @classmethod
    def colour(cls, p: dict) -> str | None:
        title = p.get("title") or ""
        return title.split("{", 1)[1].strip() if "{" in title else None

    # --- parsing -------------------------------------------------------------
    @classmethod
    def parse_product(cls, p: dict, ref: ListingRef) -> ListingSnapshot:
        offers, style = [], None
        for v in p.get("variants") or []:
            label = cls.size_label(p, v)
            style = style or find_style_code(v.get("sku"))
            price = rupees(v.get("price"))
            offers.append(
                SizeOffer(
                    size_label=label,
                    size_uk=cls.size_uk(label),
                    stock=StockState.IN_STOCK if v.get("available") else StockState.OUT,
                    price=price,
                    mrp=rupees(v.get("compare_at_price")) or price,
                    seller=cls.seller_name,
                    seller_label=cls.seller_label,
                    variant_id=str(v.get("id")),
                )
            )
        handle = p.get("handle") or ref.store_product_id
        if not style:
            style = cls.style_code(p, None)
        return ListingSnapshot(
            store=cls.store,
            store_product_id=handle,
            url=f"{cls.base_url}/products/{handle}",
            title=p.get("title") or ref.title,
            colour=cls.colour(p),
            style_code=norm_style(style),
            offers=offers,
            delivery_text=cls.delivery_text(p),
        )
