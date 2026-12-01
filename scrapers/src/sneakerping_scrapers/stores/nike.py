"""Nike India (nike.in; nike.com/in redirects there).

Nike India's e-commerce is run by Nykaa: https://www.nike.in is Nykaa's "Nike store" storefront and
serves the same `rest/appapi` JSON as nykaafashion.com, but only Nike's catalogue and with no
marketplace vendors (everything is sold by Nike India through Nykaa).

search : /rest/appapi/V2/categories/products?searchTerm=...  (no auth, plain JSON). Some queries
         ("air force 1") answer with a `redirect_page` to a category instead of products; we then
         call the same endpoint with categoryId.
fetch  : /rest/appapi/V3/products/id/<id> -> sizeOptions[] with sizeName "UK 9", isOutOfStock,
         discountedPrice/price per size, product_summary.attributes "Style" (e.g. IO7953-001),
         delivery_details.text, return_period.

pincode: POST /fe-api/edd/pincode-product/edd/default/fetch {pincode, skus:[child SKUs], domain:"nike",
         source:"pdp", countryCode:"IN", type:"configurable"} (what the PDP's check box sends). Per size:
         `variant_id` (the size's product id) is mapped to its child SKU via the V3 product JSON.

Caveats: no per-size units left (stock is IN_STOCK / OUT only, never LOW), no vendor field
(seller is fixed to "Nike India", label BRAND). Colourways are separate product ids.
"""

from __future__ import annotations

import re
from urllib.parse import urljoin

from ..http import FetchError
from ..models import Delivery, ListingSnapshot, SearchHit, SellerLabel, SizeOffer, StockState, Store
from ..util import find_style_code, norm_style, parse_uk_size, to_int
from ._mkt_pincode import valid_pincode, parse_edd, post_json
from .base import ListingRef, StoreAdapter

BASE = "https://www.nike.in"
SELLER = "Nike India"


_IMG_STYLE = re.compile(r"Nike-([A-Z]{2}\d{4})-(\d{3})", re.I)


def _style_from_image(url: str | None) -> str | None:
    """Image names look like .../cd7f033Nike-IO7953-001_1.jpg (find_style_code trips on the '_1')."""
    m = _IMG_STYLE.search((url or "").split("/")[-1])
    return "".join(m.groups()).upper() if m else find_style_code(url)


def _strip_tags(s: str | None) -> str | None:
    return re.sub(r"<[^>]+>", "", s).strip() if s else None


class Nike(StoreAdapter):
    store = Store.NIKE

    def _listing(self, params: dict) -> dict:
        data = self.http.get_json(
            f"{BASE}/rest/appapi/V2/categories/products",
            params={"PageSize": 36, "currentPage": 1, "sort": "popularity", **params},
        )
        return data.get("response") or {}

    def search(self, query: str) -> list[SearchHit]:
        resp = self._listing({"searchTerm": query})
        redirect = resp.get("redirect_page") or {}
        if not resp.get("products") and redirect.get("type") == "category" and redirect.get("id"):
            resp = self._listing({"categoryId": redirect["id"]})
        return self.parse_listing(resp)

    @staticmethod
    def parse_listing(resp: dict) -> list[SearchHit]:
        hits = []
        for p in resp.get("products") or []:
            hits.append(
                SearchHit(
                    store=Store.NIKE,
                    store_product_id=str(p["id"]),
                    url=urljoin(BASE, p.get("actionUrl") or p.get("action_url") or f"/p/{p['id']}"),
                    title=f"{p.get('title', '')} {p.get('subTitle', '')}".strip(),
                    brand="Nike",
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
            raise FetchError("nike.in: no product in response")
        size_opts = p.get("sizeOptions") or []
        if isinstance(size_opts, dict):
            size_opts = size_opts.get("options") or []
        offers = []
        for o in size_opts:
            size = o.get("sizeName") or ""
            offers.append(
                SizeOffer(
                    size_label=size,
                    size_uk=parse_uk_size(size),
                    stock=StockState.OUT if o.get("isOutOfStock") else StockState.IN_STOCK,
                    price=to_int(o.get("discountedPrice")),
                    mrp=to_int(o.get("price")),
                    seller=SELLER,
                    seller_label=SellerLabel.BRAND,
                    variant_id=str(o.get("id")),
                )
            )
        attrs = {(a.get("label") or "").lower(): a.get("value") for a in (p.get("product_summary") or {}).get("attributes") or []}
        style = attrs.get("style") or _style_from_image(p.get("imageUrl"))
        colour = attrs.get("colour shown") or (p.get("color") or {}).get("name")
        return ListingSnapshot(
            store=Store.NIKE,
            store_product_id=str(p.get("id") or ref.store_product_id),
            url=urljoin(BASE, p.get("action_url") or ref.url),
            title=f"{p.get('title', '')} {p.get('subTitle', '')}".strip() or ref.title,
            colour=colour.replace("|", " / ") if colour else None,
            style_code=norm_style(style),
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
            prod = self.http.get_json(f"{BASE}/rest/appapi/V3/products/id/{ref.store_product_id}")
            skus, free = self.pincode_skus(prod, variant_id, size_uk)
            if not skus:
                return Delivery(pincode=pincode, serviceable=None, note="no in-stock size to check")
            data = post_json(
                self.http,
                f"{BASE}/fe-api/edd/pincode-product/edd/default/fetch",
                {"pincode": pincode, "skus": skus, "domain": "nike", "source": "pdp", "countryCode": "IN", "type": "configurable"},
                {"n-access-enabled": "true"},
            )
        except FetchError as exc:  # includes Blocked: stay "unknown"
            return Delivery(pincode=pincode, serviceable=None, note=f"nike check failed: {exc}")
        return self.parse_pincode(data, pincode, skus[0], free)

    @staticmethod
    def pincode_skus(prod: dict, variant_id: str | None, size_uk: float | None) -> tuple[list[str], bool]:
        """Child SKU(s) to check: the requested size, else the first in-stock one."""
        p = ((prod or {}).get("response") or {}).get("product")
        if not p:
            raise FetchError("nike.in: no product in response")
        opts = p.get("sizeOptions") or []
        if isinstance(opts, dict):
            opts = opts.get("options") or []
        if variant_id is not None:
            opts = [o for o in opts if str(o.get("id")) == str(variant_id)]
        elif size_uk is not None:
            opts = [o for o in opts if parse_uk_size(o.get("sizeName") or "") == size_uk]
        else:
            opts = [o for o in opts if not o.get("isOutOfStock")]
        free = bool((p.get("delivery_details") or {}).get("is_free_delivery"))
        return [o["sku"] for o in opts[:1] if o.get("sku")], free

    @staticmethod
    def parse_pincode(data: dict, pincode: str, sku: str | None = None, free_delivery: bool | None = None) -> Delivery:
        if not isinstance(data, dict) or not data.get("success") or not isinstance(data.get("data"), dict):
            return Delivery(pincode=pincode, serviceable=None, note="unexpected nike.in response")
        d = data["data"]
        return parse_edd(
            {"skuDetails": d.get("skuDetails"), "pincodeDetails": d.get("pincodeDetails")},
            pincode,
            sku,
            free_delivery,
        )
