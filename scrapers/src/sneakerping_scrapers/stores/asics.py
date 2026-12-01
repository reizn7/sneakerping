"""ASICS India (asics.com/in/en-in redirects to www.asics.co.in, a Magento PWA).

search : Magento GraphQL `products(search: ...)` over GET https://www.asics.co.in/graphql
         (public, no auth/cookies; it is the endpoint the PWA itself calls). Results are
         relevance-ordered and the store matches loosely (total_count is huge), so we
         return only the first page and let discovery filter by title/style code.
fetch  : same endpoint, `products(filter: {sku: {eq: ...}})` with the configurable's
         `variants` -> one child product per size with stock_status and its own price.
         Size labels look like "US10/UK9"; we take the UK half.
Seller is always "ASICS India" (brand's own store).

Caveats
- `store_product_id` is the configurable SKU, e.g. "1203A609.021" (style 1203A609 + colour 021).
  Style code normalised = "1203A609021".
- Magento hides unit counts here (`only_x_left_in_stock` and `quantity` come back null), so
  stock is IN_STOCK/OUT only; LOW is used if `only_x_left_in_stock` ever carries a number.
- `is_returnable` is a Magento option id ("2" = store default), not a day count, so
  return_days is left None.
- Product page URL is https://www.asics.co.in/<url_key>.html.
"""

from __future__ import annotations

import json
import re

from ..models import Delivery, ListingSnapshot, SearchHit, SellerLabel, SizeOffer, StockState, Store
from ..util import norm_style, to_int
from .base import ListingRef, StoreAdapter

BASE = "https://www.asics.co.in"
GRAPHQL = f"{BASE}/graphql"
SELLER = "ASICS India"

_PRICE = "price_range { minimum_price { final_price { value } regular_price { value } } }"

SEARCH_QUERY = (
    '{ products(search: %s, pageSize: 24) { total_count items { sku name url_key stock_status '
    "color_label " + _PRICE + " } } }"
)

PRODUCT_QUERY = (
    '{ products(filter: {sku: {eq: %s}}) { items { sku name url_key stock_status color_label '
    + _PRICE
    + " ... on ConfigurableProduct { variants { attributes { code label value_index } "
    "product { sku stock_status only_x_left_in_stock " + _PRICE + " } } } } } }"
)

PINCODE_QUERY = (
    "query CheckEstimatedDeliveryPincode($pincode: String!, $productId: String!) "
    "{ getPincodeDetails(pincode: $pincode, productId: $productId) "
    "{ iscod status is_cod_on_product isdelivery delivery_days deliverable_date } }"
)

_UK = re.compile(r"UK\s*(\d{1,2})(\.5|H)?\b", re.I)


def _uk(label: str | None) -> float | None:
    """'US10/UK9' -> 9.0; 'US10H/UK9H' and 'UK 9.5' -> 9.5; labels without a UK half -> None."""
    m = _UK.search(label or "")
    if not m:
        return None
    v = float(m.group(1)) + (0.5 if m.group(2) else 0.0)
    return v if 1 <= v <= 16 else None


def _prices(node: dict) -> tuple[int | None, int | None]:
    mp = ((node or {}).get("price_range") or {}).get("minimum_price") or {}
    price = to_int((mp.get("final_price") or {}).get("value"))
    mrp = to_int((mp.get("regular_price") or {}).get("value")) or price
    return price, mrp


def _size_sort(o: SizeOffer):
    return (o.size_uk is None, o.size_uk or 0.0, o.size_label)


class Asics(StoreAdapter):
    store = Store.ASICS

    def search(self, query: str) -> list[SearchHit]:
        q = SEARCH_QUERY % json.dumps(query)
        return self.parse_search(self.http.get_json(GRAPHQL, params={"query": q}))

    def fetch(self, ref: ListingRef, want_sizes: set[float] | None = None) -> ListingSnapshot:
        q = PRODUCT_QUERY % json.dumps(ref.store_product_id)
        return self.parse_product(self.http.get_json(GRAPHQL, params={"query": q}), ref)

    def check_pincode(
        self, ref: ListingRef, pincode: str, variant_id: str | None = None, size_uk: float | None = None
    ) -> Delivery:
        """The PDP's "check delivery" box: GraphQL `getPincodeDetails(pincode, productId)` (public GET,
        same as the page). The answer is per pincode, not per size: an out-of-stock size gets the same reply."""
        data = self.http.get_json(
            GRAPHQL,
            params={
                "query": PINCODE_QUERY,
                "operationName": "CheckEstimatedDeliveryPincode",
                "variables": json.dumps({"pincode": pincode, "productId": variant_id or ref.store_product_id}),
            },
        )
        return self.parse_pincode(data, pincode)

    @staticmethod
    def parse_pincode(data: dict, pincode: str) -> Delivery:
        rows = ((data or {}).get("data") or {}).get("getPincodeDetails")
        errors = (data or {}).get("errors") or []
        if not rows:
            msg = errors[0].get("message") if errors else None
            if msg and "not serviceable" in msg.lower():
                return Delivery(pincode=pincode, serviceable=False, note=msg)
            return Delivery(pincode=pincode, serviceable=None, note=msg or "unrecognised response")
        r = rows[0]
        if not r.get("isdelivery"):
            return Delivery(pincode=pincode, serviceable=False)
        days = str(r.get("delivery_days") or "").strip()
        nums = [int(x) for x in re.findall(r"\d+", days)]
        cod = r.get("iscod") and r.get("is_cod_on_product")
        return Delivery(
            pincode=pincode,
            serviceable=True,
            eta_text=r.get("deliverable_date") or (f"Delivery in {days} days" if days else None),
            eta_days=max(nums) if nums else None,
            cod=bool(cod) if r.get("iscod") is not None else None,
            note="same answer for every size (pincode-level)",
        )

    @staticmethod
    def parse_search(data: dict) -> list[SearchHit]:
        items = (((data or {}).get("data") or {}).get("products") or {}).get("items") or []
        hits = []
        for p in items:
            price, mrp = _prices(p)
            hits.append(
                SearchHit(
                    store=Store.ASICS,
                    store_product_id=p["sku"],
                    url=f"{BASE}/{p['url_key']}.html",
                    title=p.get("name", ""),
                    brand="ASICS",
                    colour=p.get("color_label"),
                    price=price,
                    mrp=mrp,
                    style_code=norm_style(p["sku"]),
                    available=p.get("stock_status") == "IN_STOCK",
                )
            )
        return hits

    @staticmethod
    def parse_product(data: dict, ref: ListingRef) -> ListingSnapshot:
        items = (((data or {}).get("data") or {}).get("products") or {}).get("items") or []
        if not items:
            from ..http import FetchError

            raise FetchError(f"404 asics sku {ref.store_product_id} not found")
        p = items[0]
        offers: list[SizeOffer] = []
        for v in p.get("variants") or []:
            child = v.get("product") or {}
            label = next((a.get("label") for a in v.get("attributes") or [] if a.get("code") == "size"), "") or ""
            price, mrp = _prices(child)
            left = child.get("only_x_left_in_stock")
            left = int(left) if isinstance(left, (int, float)) else None
            if child.get("stock_status") != "IN_STOCK":
                state = StockState.OUT
            elif left is not None and left <= 3:
                state = StockState.LOW
            else:
                state = StockState.IN_STOCK
            offers.append(
                SizeOffer(
                    size_label=label,
                    size_uk=_uk(label),
                    stock=state,
                    price=price,
                    mrp=mrp,
                    stock_left=left,
                    seller=SELLER,
                    seller_label=SellerLabel.BRAND,
                    variant_id=child.get("sku"),
                )
            )
        offers.sort(key=_size_sort)
        sku = p.get("sku") or ref.store_product_id
        return ListingSnapshot(
            store=Store.ASICS,
            store_product_id=sku,
            url=f"{BASE}/{p.get('url_key')}.html" if p.get("url_key") else ref.url,
            title=p.get("name") or ref.title,
            offers=offers,
            colour=p.get("color_label"),
            style_code=norm_style(sku),
        )
