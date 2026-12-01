"""Ajio.

Ajio's product page and product API refuse automated requests (Akamai 403), so we
don't use them. Its search API is open and supports a size filter, so per-size
stock comes from size-filtered searches:

  base search            -> every colourway of the model with price, MRP and the
                            advertised coupon price ("offerPrice")
  search + "UK 9" filter -> which of those colourways can be bought in UK 9

One model costs 1 + (number of sizes checked) requests. Seller isn't exposed.
Caveat to validate live: we assume the size filter only returns colourways with that
size in stock (it shrinks results, e.g. 61 -> 34 for UK 9).
"""

from __future__ import annotations

from urllib.parse import urljoin

from ..models import ListingSnapshot, SearchHit, SizeOffer, StockState, Store
from ..util import to_int
from .base import ListingRef, StoreAdapter

BASE = "https://www.ajio.com"
DEFAULT_SIZES = [4.0, 5.0, 6.0, 7.0, 8.0, 9.0, 10.0, 11.0, 12.0]


def _fmt(size: float) -> str:
    return f"UK {int(size)}" if size == int(size) else f"UK {size:g}"


class Ajio(StoreAdapter):
    store = Store.AJIO

    def _search_raw(self, query: str, size: float | None = None, page_size: int = 100) -> list[dict]:
        q = f"{query}:relevance:verticalsizegroupformat:{_fmt(size)}" if size is not None else query
        data = self.http.get_json(
            f"{BASE}/api/search",
            params={
                "fields": "SITE",
                "currentPage": 0,
                "pageSize": page_size,
                "format": "json",
                "query": q,
                "sortBy": "relevance",
                "advfilter": "true",
            },
        )
        return data.get("products") or []

    @staticmethod
    def _key(p: dict) -> str:
        return (p.get("fnlColorVariantData") or {}).get("colorGroup") or str(p.get("code"))

    @classmethod
    def _hit(cls, p: dict) -> SearchHit:
        group = cls._key(p)
        return SearchHit(
            store=Store.AJIO,
            store_product_id=group,
            url=urljoin(BASE, p.get("url") or ""),
            title=f"{p.get('brandTypeName', '')} {p.get('name', '')}".strip(),
            brand=(p.get("fnlColorVariantData") or {}).get("brandName") or p.get("brandTypeName"),
            colour=group.split("_", 1)[1] if "_" in group else None,
            price=to_int((p.get("price") or {}).get("value")),
            mrp=to_int((p.get("wasPriceData") or {}).get("value")),
        )

    def search(self, query: str) -> list[SearchHit]:
        return [self._hit(p) for p in self._search_raw(query)]

    def fetch(self, ref: ListingRef, want_sizes: set[float] | None = None) -> ListingSnapshot:
        return self.fetch_group(ref.title, [ref], want_sizes)[0]

    def fetch_group(
        self, query: str, refs: list[ListingRef], want_sizes: set[float] | None = None
    ) -> list[ListingSnapshot]:
        base = {self._key(p): p for p in self._search_raw(query)}
        sizes = sorted(want_sizes) if want_sizes else DEFAULT_SIZES
        stocked: dict[float, set[str]] = {s: {self._key(p) for p in self._search_raw(query, s)} for s in sizes}
        out = []
        for ref in refs:
            p = base.get(ref.store_product_id)
            price = to_int(((p or {}).get("price") or {}).get("value"))
            mrp = to_int(((p or {}).get("wasPriceData") or {}).get("value"))
            offer_price = to_int(((p or {}).get("offerPrice") or {}).get("value"))
            offers = [
                SizeOffer(
                    size_label=_fmt(s),
                    size_uk=s,
                    stock=StockState.IN_STOCK if ref.store_product_id in stocked[s] else StockState.OUT,
                    price=price,
                    mrp=mrp,
                    offer_price=offer_price if offer_price and price and offer_price < price else None,
                )
                for s in sizes
            ]
            if p is None:  # listing no longer in search results: treat all sizes as out
                for o in offers:
                    o.stock = StockState.OUT
            out.append(
                ListingSnapshot(
                    store=Store.AJIO,
                    store_product_id=ref.store_product_id,
                    url=ref.url,
                    title=ref.title or (self._hit(p).title if p else ""),
                    colour=ref.store_product_id.split("_", 1)[1] if "_" in ref.store_product_id else None,
                    offers=offers,
                )
            )
        return out
