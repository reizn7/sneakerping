"""Onitsuka Tiger India (onitsukatiger.com/in/en-in, Adobe Commerce / Magento).

The storefront renders listings client-side (Live Search), but the site's own public Magento GraphQL
endpoint answers plain GET requests with no challenge:
  https://www.onitsukatiger.com/in/en-in/graphql?query=...

search : products(search: "<q>") -> sku, name, url_key, colour, price_range, stock_status, categories
         (only products in a "Shoes" category are kept).
fetch  : products(filter:{sku:{eq:..}}) -> ConfigurableProduct.variants[] each with footwear_size
         attribute, stock_status, per-size price_range. Page URL = /in/en-in/<url_key>.html.

Sizes: labels are "Men US 9/Women US 10.5" (US only, "H" = half size). The site's own size guide
(/in/en-in/size-guide, men's/unisex UK table) maps Men US N -> UK N-1 (US 4 -> UK 3 ... US 13H -> UK 12H),
so size_uk = men's US - 1. Kids' sizes ("K4", "1".."4") get size_uk=None.

Caveats: stock is IN_STOCK/OUT only (`only_x_left_in_stock` is always null for this store, but it is
honoured if it ever appears). Style code = SKU (1183A201.126 -> 1183A201126). Seller is always
"Onitsuka Tiger India" (BRAND; the site calls itself "The Only Official Website in India").
"""

from __future__ import annotations

import re

from ..http import FetchError
from ..models import Delivery, ListingSnapshot, SearchHit, SellerLabel, SizeOffer, StockState, Store
from ..util import norm_style, to_int
from .base import ListingRef, StoreAdapter

SITE = "https://www.onitsukatiger.com/in/en-in"
SELLER = "Onitsuka Tiger India"

_PRICE = "price_range{minimum_price{regular_price{value} final_price{value}}}"

SEARCH_Q = (
    '{products(search:%s,pageSize:20,currentPage:1){total_count items{sku name url_key stock_status '
    "categories{name} " + _PRICE + "}}}"
)
PRODUCT_Q = (
    '{products(filter:{sku:{eq:"%s"}}){items{sku name url_key stock_status ' + _PRICE + " "
    "... on ConfigurableProduct{variants{attributes{code label} product{sku stock_status only_x_left_in_stock "
    + _PRICE
    + "}}}}}}"
)

_MEN_US = re.compile(r"Men\s+US\s+(\d{1,2}(?:\.5)?)", re.I)


def uk_from_label(label: str | None) -> float | None:
    """'Men US 10.5/Women US 12' -> 9.5 (UK = men's US - 1, per the site's size guide)."""
    m = _MEN_US.search(label or "")
    if not m:
        return None
    uk = float(m.group(1)) - 1
    return uk if 1 <= uk <= 16 else None


def _gql_str(s: str) -> str:
    return '"' + s.replace("\\", "\\\\").replace('"', '\\"') + '"'


def _prices(node: dict) -> tuple[int | None, int | None]:
    mp = ((node.get("price_range") or {}).get("minimum_price")) or {}
    final = to_int((mp.get("final_price") or {}).get("value"))
    regular = to_int((mp.get("regular_price") or {}).get("value"))
    return final, regular or final


class Onitsuka(StoreAdapter):
    store = Store.ONITSUKA

    def _gql(self, query: str) -> dict:
        data = self.http.get_json(f"{SITE}/graphql", params={"query": query})
        if data.get("errors") and not data.get("data"):
            raise FetchError(f"onitsuka graphql: {data['errors'][0].get('message')}")
        return data.get("data") or {}

    def check_pincode(
        self, ref: ListingRef, pincode: str, variant_id: str | None = None, size_uk: float | None = None
    ) -> Delivery:
        """No request to make: the product page has no pincode box (checked 1 Dec 2026), and cart
        shipping estimates need a quote/session. The store's shipping page only says "we deliver
        throughout India, Mon-Fri", so we report unknown rather than guess."""
        return Delivery(
            pincode=pincode,
            serviceable=None,
            note="Onitsuka Tiger India has no pincode check on its product page; its shipping page says it delivers across India",
        )

    def search(self, query: str) -> list[SearchHit]:
        return self.parse_search(self._gql(SEARCH_Q % _gql_str(query)))

    @staticmethod
    def parse_search(data: dict) -> list[SearchHit]:
        hits = []
        for it in (data.get("products") or {}).get("items") or []:
            if not any("shoe" in (c.get("name") or "").lower() for c in it.get("categories") or []):
                continue
            price, mrp = _prices(it)
            hits.append(
                SearchHit(
                    store=Store.ONITSUKA,
                    store_product_id=it["sku"],
                    url=f"{SITE}/{it['url_key']}.html",
                    title=it.get("name", ""),
                    brand="Onitsuka Tiger",
                    price=price,
                    mrp=mrp,
                    style_code=norm_style(it["sku"]),
                    available=it.get("stock_status") == "IN_STOCK",
                )
            )
        return hits

    def fetch(self, ref: ListingRef, want_sizes: set[float] | None = None) -> ListingSnapshot:
        return self.parse_product(self._gql(PRODUCT_Q % ref.store_product_id.replace('"', "")), ref)

    @staticmethod
    def parse_product(data: dict, ref: ListingRef) -> ListingSnapshot:
        items = (data.get("products") or {}).get("items") or []
        if not items:
            raise FetchError(f"onitsuka: sku {ref.store_product_id} not found")
        p = items[0]
        offers, colour = [], None
        for v in p.get("variants") or []:
            attrs = {a["code"]: a["label"] for a in v.get("attributes") or []}
            colour = colour or attrs.get("color")
            label = attrs.get("footwear_size") or ""
            vp = v.get("product") or {}
            price, mrp = _prices(vp)
            left = to_int(vp.get("only_x_left_in_stock"))
            if vp.get("stock_status") != "IN_STOCK":
                stock = StockState.OUT
            elif left is not None and left <= 3:
                stock = StockState.LOW
            else:
                stock = StockState.IN_STOCK
            offers.append(
                SizeOffer(
                    size_label=label,
                    size_uk=uk_from_label(label),
                    stock=stock,
                    price=price,
                    mrp=mrp,
                    stock_left=left,
                    seller=SELLER,
                    seller_label=SellerLabel.BRAND,
                    variant_id=vp.get("sku"),
                )
            )
        return ListingSnapshot(
            store=Store.ONITSUKA,
            store_product_id=p["sku"],
            url=f"{SITE}/{p['url_key']}.html",
            title=p.get("name") or ref.title,
            colour=colour,
            style_code=norm_style(p["sku"]),
            offers=offers,
        )
