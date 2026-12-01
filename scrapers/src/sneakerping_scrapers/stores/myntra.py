"""Myntra.

search : public search page, `window.__myx.searchData` (the gateway JSON returns 403)
fetch  : public product page, `window.__myx.pdpData` -> per-size stock count,
         per-seller price, seller names. (The product JSON endpoint needs login.)
No style codes are exposed; matching uses model + colour.
pincode: the PDP's own "Delivery Options" check, POST /gateway/v2/serviceability/check, per size
         (skuId) with the seller/warehouse data from `pdpData`. Plain JSON, no auth.
"""

from __future__ import annotations


from datetime import datetime

from ..http import FetchError
from ..models import Delivery, ListingSnapshot, SearchHit, SizeOffer, StockState, Store
from ..util import embedded_json, parse_uk_size, seller_label, slug, to_int
from ._mkt_pincode import valid_pincode, ist_days_until, post_json
from .base import ListingRef, StoreAdapter

BASE = "https://www.myntra.com"


class Myntra(StoreAdapter):
    store = Store.MYNTRA

    def search(self, query: str) -> list[SearchHit]:
        # The gateway search JSON started returning 403 to us, so use the public search page.
        html = self.http.get(f"{BASE}/{slug(query)}", params={"rawQuery": query}).text
        myx = embedded_json(html, "__myx") or {}
        products = ((myx.get("searchData") or {}).get("results") or {}).get("products") or []
        return [self._hit(p) for p in products]

    @staticmethod
    def _hit(p: dict) -> SearchHit:
        return SearchHit(
            store=Store.MYNTRA,
            store_product_id=str(p["productId"]),
            url=f"{BASE}/{p.get('landingPageUrl') or p['productId']}",
            title=p.get("productName") or p.get("product") or "",
            brand=p.get("brand"),
            colour=p.get("primaryColour"),
            price=to_int(p.get("price")),
            mrp=to_int(p.get("mrp")),
        )

    def fetch(self, ref: ListingRef, want_sizes: set[float] | None = None) -> ListingSnapshot:
        html = self.http.get(f"{BASE}/{ref.store_product_id}").text
        return self.parse_pdp(html, ref)

    @staticmethod
    def parse_pdp(html: str, ref: ListingRef) -> ListingSnapshot:
        myx = embedded_json(html, "__myx")
        if not myx or "pdpData" not in myx:
            raise FetchError("myntra: no pdpData on page")
        p = myx["pdpData"]
        sellers = {s["sellerPartnerId"]: (s.get("displayName") or s.get("sellerName")) for s in p.get("sellers") or []}
        price = p.get("price") or {}
        page_price = to_int(price.get("discounted")) or to_int(price.get("mrp"))
        mrp = to_int(p.get("mrp")) or to_int(price.get("mrp"))
        offers: list[SizeOffer] = []
        for sz in p.get("sizes") or []:
            label = str(sz.get("label", ""))
            ssd = [x for x in sz.get("sizeSellerData") or [] if (x.get("availableCount") or 0) > 0]
            best = min(ssd, key=lambda x: x.get("discountedPrice") or 10**9) if ssd else None
            count = sum(x.get("availableCount") or 0 for x in ssd)
            if best and sz.get("available"):
                stock = StockState.LOW if count <= 3 else StockState.IN_STOCK
                seller = sellers.get(best.get("sellerPartnerId"))
                offers.append(
                    SizeOffer(
                        size_label=label,
                        size_uk=parse_uk_size(label),
                        stock=stock,
                        price=to_int(best.get("discountedPrice")),
                        mrp=to_int(best.get("mrp")) or mrp,
                        stock_left=count,
                        seller=seller,
                        seller_label=seller_label(seller),
                        variant_id=str(sz.get("skuId")),
                    )
                )
            else:
                offers.append(
                    SizeOffer(
                        size_label=label,
                        size_uk=parse_uk_size(label),
                        stock=StockState.OUT,
                        price=page_price,
                        mrp=mrp,
                        variant_id=str(sz.get("skuId")),
                    )
                )
        return ListingSnapshot(
            store=Store.MYNTRA,
            store_product_id=str(p.get("id") or ref.store_product_id),
            url=ref.url or f"{BASE}/{ref.store_product_id}",
            title=p.get("name") or ref.title,
            colour=p.get("baseColour"),
            offers=offers,
        )

    # --- pincode ------------------------------------------------------------------

    def check_pincode(
        self, ref: ListingRef, pincode: str, variant_id: str | None = None, size_uk: float | None = None
    ) -> Delivery:
        if not valid_pincode(pincode):
            return Delivery(pincode=pincode, serviceable=None, note="not a 6-digit Indian pincode")
        try:
            html = self.http.get(f"{BASE}/{ref.store_product_id}").text
            body = self.serviceability_body(html, pincode, variant_id, size_uk)
            if body is None:
                return Delivery(pincode=pincode, serviceable=None, note="no in-stock size to check")
            data = post_json(
                self.http,
                f"{BASE}/gateway/v2/serviceability/check",
                body,
                # the same headers the page sends (the pincode is also echoed in x-location-context)
                {
                    "Accept": "application/json",
                    "X-myntraweb": "Yes",
                    "X-Requested-With": "browser",
                    "x-location-context": f"pincode={pincode};source=USER",
                },
            )
        except FetchError as exc:  # includes Blocked: stay "unknown", never guess
            return Delivery(pincode=pincode, serviceable=None, note=f"myntra check failed: {exc}")
        return self.parse_serviceability(data, pincode, variant_id=(body["items"][0]["skuId"]))

    @staticmethod
    def serviceability_body(
        html: str, pincode: str, variant_id: str | None = None, size_uk: float | None = None, now_ms: int | None = None
    ) -> dict | None:
        """The request body the product page builds for one size (sku + its seller's warehouses)."""
        import time

        myx = embedded_json(html, "__myx")
        if not myx or "pdpData" not in myx:
            raise FetchError("myntra: no pdpData on page")
        p = myx["pdpData"]
        flags = p.get("flags") or {}
        order = p.get("buyButtonSellerOrder") or []

        def pick(sz: dict) -> dict | None:
            ssd = [x for x in sz.get("sizeSellerData") or [] if (x.get("availableCount") or 0) > 0]
            if not ssd:
                return None
            for o in order:  # the seller the page's buy button would use
                if str(o.get("skuId")) == str(sz.get("skuId")):
                    hit = next((x for x in ssd if x.get("sellerPartnerId") == o.get("sellerPartnerId")), None)
                    if hit:
                        return hit
            return min(ssd, key=lambda x: x.get("discountedPrice") or 10**9)

        sizes = [s for s in p.get("sizes") or [] if s.get("available") and pick(s)]
        if variant_id is not None:
            sizes = [s for s in sizes if str(s.get("skuId")) == str(variant_id)]
        elif size_uk is not None:
            sizes = [s for s in sizes if parse_uk_size(str(s.get("label", ""))) == size_uk]
        if not sizes:
            return None
        sz = sizes[0]
        d = pick(sz)
        price = to_int(d.get("discountedPrice")) or to_int(d.get("mrp"))
        ts = now_ms if now_ms is not None else int(time.time() * 1000)
        return {
            "pincode": pincode,
            "clientReferenceId": f"guest_{ts}",
            "clientId": "2297",
            "consolidationEnabled": False,
            "paymentMode": "ALL",
            "serviceType": "FORWARD",
            "shippingMethod": "ALL",
            "nonWorkingDays": [],
            "items": [
                {
                    "itemReferenceId": str(d.get("sellerPartnerId")),
                    "codValue": price,
                    "itemValue": price,
                    "isHazmat": bool(flags.get("isHazmat")),
                    "isLarge": bool(flags.get("isLarge")),
                    "isJewellery": bool(flags.get("isJewellery")),
                    "isFragile": bool(flags.get("isFragile")),
                    "codEnabled": bool(flags.get("codEnabled")),
                    "openBoxPickupEnabled": bool(flags.get("openBoxPickupEnabled")),
                    "tryAndBuyEnabled": bool(flags.get("tryAndBuyEnabled")),
                    "isReturnable": bool(flags.get("isReturnable")),
                    "procurementTimeInDays": d.get("procurementTimeInDays") or 0,
                    "launchDate": "",
                    "availableInWarehouses": [str(w) for w in d.get("warehouses") or []],
                    "skuId": str(sz.get("skuId")),
                    "articleType": (p.get("analytics") or {}).get("articleType") or "",
                }
            ],
        }

    @staticmethod
    def parse_serviceability(
        data: dict, pincode: str, variant_id: str | None = None, now: datetime | None = None
    ) -> Delivery:
        """Response of /gateway/v2/serviceability/check for one sku."""
        if not isinstance(data, dict) or data.get("serviceable") is None:
            return Delivery(pincode=pincode, serviceable=None, note="unexpected myntra response")
        items = data.get("itemServiceabilityEntries") or []
        item = next((i for i in items if variant_id is None or str(i.get("skuId")) == str(variant_id)), None)
        if item is None:
            if data["serviceable"] is False:
                return Delivery(pincode=pincode, serviceable=False)
            return Delivery(pincode=pincode, serviceable=None, note="sku missing from myntra response")
        if not item.get("serviceable") or not data["serviceable"]:
            return Delivery(pincode=pincode, serviceable=False)
        entry = next((e for e in item.get("serviceabilityEntries") or [] if e.get("serviceType") == "DELIVERY"), None)
        if entry is None:
            return Delivery(pincode=pincode, serviceable=None, note="no DELIVERY entry in myntra response")
        modes = entry.get("availablePaymentModes") or []
        days = text = None
        if entry.get("promiseDate"):
            days, when = ist_days_until(int(entry["promiseDate"]), now)
            text = f"Get it by {when.strftime('%a')}, {when.day} {when.strftime('%b')}"
        return Delivery(pincode=pincode, serviceable=True, eta_text=text, eta_days=days, cod="CASH_ON_DELIVERY" in modes)
