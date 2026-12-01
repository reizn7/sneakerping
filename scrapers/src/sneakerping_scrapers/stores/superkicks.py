"""Superkicks (Shopify).

search : /search/suggest.json (max 10 results per query, so discovery uses a few queries)
fetch  : /products/<handle>.js -> variants with per-size price, availability and a SKU
         that embeds the brand style code (e.g. 1201A995.200-7).
Seller is always Superkicks (authorised boutique).
"""

from __future__ import annotations

import html as htmllib
import json
import re
from datetime import date, datetime, timedelta, timezone

from ..http import FetchError
from ..models import Delivery, ListingSnapshot, SearchHit, SellerLabel, SizeOffer, StockState, Store
from ..util import find_style_code, norm_style, parse_uk_size, to_int
from .base import ListingRef, StoreAdapter
from .shopify import bad_pincode

BASE = "https://www.superkicks.in"
# Product-page "DELIVERY OPTIONS" box = the Zippy app (risingsigma.com). The page calls:
#   scope.php?shop&page=products&product=<handle>   -> app settings incl. `set_id`
#   <shop>.php?set_id&q=<pincode>&page=products&product=<handle>&shop&type=1 -> JSON answer
ZIPPY = "https://www.risingsigma.com"
ZIPPY_SHOP = "superkicks-store-in"
_IST = timezone(timedelta(hours=5, minutes=30))


def _rupees(paise) -> int | None:
    v = to_int(paise)
    return round(v / 100) if v is not None else None


class Superkicks(StoreAdapter):
    store = Store.SUPERKICKS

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
        hits = []
        for p in ((data.get("resources") or {}).get("results") or {}).get("products") or []:
            hits.append(
                SearchHit(
                    store=Store.SUPERKICKS,
                    store_product_id=p["handle"],
                    url=f"{BASE}/products/{p['handle']}",
                    title=p.get("title", ""),
                    brand=p.get("vendor"),
                    price=to_int(p.get("price")),
                    mrp=to_int(p.get("compare_at_price_max")) or None,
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
        """Same two public calls the product page's Zippy box makes (per product, not per size)."""
        bad = bad_pincode(pincode)
        if bad:
            return bad
        hdr = {"Referer": f"{BASE}/"}
        cache = self.__dict__.setdefault("_zippy_sets", {})  # set_id per product: one scope call, many pincodes
        set_id = cache.get(ref.store_product_id)
        if set_id is None:
            scope = self.http.get_json(
                f"{ZIPPY}/zippy-v2/scope.php",
                params={"shop": ZIPPY_SHOP, "page": "products", "product": ref.store_product_id},
                headers=hdr,
            )
            set_id = scope.get("set_id") if scope.get("app_enabled") else None
            if not set_id:
                return Delivery(pincode=pincode, serviceable=None)
            cache[ref.store_product_id] = set_id
        r = self.http.get(
            f"{ZIPPY}/superkicks.php",
            params={
                "set_id": set_id,
                "q": pincode,
                "clicked": 1,
                "page": "products",
                "product": ref.store_product_id,
                "cart": "",
                "shop": ZIPPY_SHOP,
                "type": 1,
            },
            headers=hdr,
        )
        try:
            data = json.loads(r.text)
        except ValueError as exc:
            raise FetchError(f"superkicks zippy: not JSON: {exc}") from exc
        return Superkicks.parse_zippy(data, pincode)

    @staticmethod
    def parse_zippy(data: dict, pincode: str, today: date | None = None) -> Delivery:
        """`flag` 1/0 = deliverable or not; `msg` is the widget's HTML ("Express delivery by 5th Dec to 7th Dec");
        etd_max_date ("07 Dec") is the slowest courier option."""
        today = today or datetime.now(_IST).date()
        msg = htmllib.unescape(re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", re.sub(r"<(style|svg).*?</\1>", "", data.get("msg") or "", flags=re.S)))).strip()
        flag = data.get("flag")
        if flag not in (0, 1):
            return Delivery(pincode=pincode, serviceable=None, note="Unexpected answer from Superkicks delivery widget")
        if not flag:
            return Delivery(pincode=pincode, serviceable=False, eta_text=msg or None)
        days = None
        m = re.match(r"(\d{1,2}) ([A-Za-z]{3})", data.get("etd_max_date") or "")
        if m:
            try:
                d = datetime.strptime(f"{m.group(1)} {m.group(2)} {today.year}", "%d %b %Y").date()
                if d < today - timedelta(days=30):
                    d = d.replace(year=today.year + 1)
                days = (d - today).days
            except ValueError:
                days = None
        return Delivery(pincode=pincode, serviceable=True, eta_text=msg or None, eta_days=days)

    @staticmethod
    def parse_product(p: dict, ref: ListingRef) -> ListingSnapshot:
        offers, style = [], None
        for v in p.get("variants") or []:
            label = v.get("option1") or v.get("title") or ""
            style = style or find_style_code(v.get("sku"))
            offers.append(
                SizeOffer(
                    size_label=label,
                    size_uk=parse_uk_size(label),
                    stock=StockState.IN_STOCK if v.get("available") else StockState.OUT,
                    price=_rupees(v.get("price")),
                    mrp=_rupees(v.get("compare_at_price")) or _rupees(v.get("price")),
                    seller="Superkicks",
                    seller_label=SellerLabel.STORE,
                    variant_id=str(v.get("id")),
                )
            )
        title = p.get("title") or ref.title
        colour = title.split("{", 1)[1].strip() if "{" in title else None
        return ListingSnapshot(
            store=Store.SUPERKICKS,
            store_product_id=p.get("handle") or ref.store_product_id,
            url=f"{BASE}/products/{p.get('handle') or ref.store_product_id}",
            title=title,
            colour=colour,
            style_code=norm_style(style),
            offers=offers,
        )
