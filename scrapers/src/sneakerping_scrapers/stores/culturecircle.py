"""Culture Circle (Next.js app router, culture-circle.com): resale aggregator.

search : /category/<slug-of-query> is server-rendered with the search hits embedded in the
         RSC payload (`"hits":[...]`, India market under `markets.IN`).
fetch  : /products/all/<slug> embeds `initialProduct` with `variants` (title "UK9" or EU "39",
         lowestPrice in INR, instantLowestPrice, isInstantAvailable, isPurchasable).
Seller per offer is NOT in the page (loaded client-side from api.culture-circle.com, not used).
A size with isInstantAvailable=False is sourced from a partner seller after payment.
"""

from __future__ import annotations

import json
import re

from ..http import FetchError
from ..models import Delivery, ListingSnapshot, SearchHit, SellerLabel, SizeOffer, StockState, Store
from ..util import find_style_code, norm_style, parse_uk_size, slug, to_int
from .base import ListingRef, StoreAdapter
from .shopify import bad_pincode

BASE = "https://www.culture-circle.com"
_PUSH = re.compile(r'self\.__next_f\.push\(\[1,("(?:[^"\\]|\\.)*")\]\)')
_DEC = json.JSONDecoder()
GRAPHQL = "https://api.culture-circle.com/graphql"
# The pincode sheet on the product page ("Select Delivery Location") re-runs these public queries with the pincode.
_FLASH_Q = """query CheckFlashAvailability($pincode: String) {
  checkFlashAvailability(pincode: $pincode) { available flashType cutoffTime warehouseId city deliveryCharge message }
}"""
_BUTTONS_Q = """query VariantRecommendedButtons($variantId: GlobalID!, $platform: String, $pincode: String, $market: String) {
  variantRecommendedButtons(variantId: $variantId, platform: $platform, pincode: $pincode, market: $market) {
    variantId buttonCount
    buttons { price availability flashType shippingTime isDefault extraSourcingDays label caption }
  }
}"""


def rsc_text(html: str) -> str:
    """Concatenate the React Server Component flight chunks of a page into one string."""
    return "".join(json.loads(p) for p in _PUSH.findall(html))


def _object_after(text: str, key: str, opener: str):
    i = text.find(f'"{key}":{opener}')
    if i < 0:
        return None
    return _DEC.raw_decode(text[text.find(opener, i) :])[0]


class CultureCircle(StoreAdapter):
    store = Store.CULTURECIRCLE

    def search(self, query: str) -> list[SearchHit]:
        html = self.http.get(f"{BASE}/category/{slug(query)}").text
        return self.parse_search(html)

    @staticmethod
    def parse_search(html: str) -> list[SearchHit]:
        hits_raw = _object_after(rsc_text(html), "hits", "[") or []
        out = []
        for h in hits_raw:
            if not isinstance(h, dict) or not h.get("slug"):
                continue
            m = (h.get("markets") or {}).get("IN") or {}
            price = to_int(m.get("lowestPrice") or h.get("lowestPrice")) or None
            out.append(
                SearchHit(
                    store=Store.CULTURECIRCLE,
                    store_product_id=h["slug"],
                    url=f"{BASE}/products/all/{h['slug']}",
                    title=h.get("title") or h.get("name") or "",
                    brand=h.get("brandName"),
                    colour=h.get("primaryColor"),
                    price=price,
                    style_code=norm_style(find_style_code(h.get("searchableData"))),
                    available=m.get("isAvailable"),
                )
            )
        return out

    def fetch(self, ref: ListingRef, want_sizes: set[float] | None = None) -> ListingSnapshot:
        html = self.http.get(f"{BASE}/products/all/{ref.store_product_id}").text
        return self.parse_pdp(html, ref)

    def _gql(self, query: str, variables: dict) -> dict:
        data = self.http.get_json(GRAPHQL, params={"query": query, "variables": json.dumps(variables)})
        if not isinstance(data, dict) or data.get("errors"):
            raise FetchError(f"culturecircle graphql: {(data or {}).get('errors') if isinstance(data, dict) else data}")
        return data.get("data") or {}

    def check_pincode(
        self, ref: ListingRef, pincode: str, variant_id: str | None = None, size_uk: float | None = None
    ) -> Delivery:
        """Culture Circle never says "not serviceable": its normal delivery shows a date for any pincode.
        The pincode only (a) unlocks the "Now" quick-delivery option, which depends on the pair being in a
        local store (variantRecommendedButtons availability "flash"), and (b) changes the size's shipping
        time. So serviceable is True only when quick delivery is confirmed for this size and pincode,
        otherwise None."""
        bad = bad_pincode(pincode)
        if bad:
            return bad
        flash = self.parse_flash(self._gql(_FLASH_Q, {"pincode": pincode}), pincode)
        if not variant_id:
            return flash
        data = self._gql(
            _BUTTONS_Q, {"variantId": variant_id, "platform": "web", "pincode": pincode, "market": "IN"}
        )
        return self.merge_buttons(flash, data)

    @staticmethod
    def parse_flash(data: dict, pincode: str) -> Delivery:
        """Pincode-level only (not product-specific), so never serviceable=True on its own."""
        f = (data or {}).get("checkFlashAvailability") or {}
        fee = f.get("deliveryCharge")
        fee = int(fee) if isinstance(fee, (int, float)) and f.get("available") else None
        if f.get("available"):
            kind = (f.get("flashType") or "quick").replace("_", " ")
            note = f"{kind} 'Now' delivery exists in this pincode for pairs held in local stores; standard delivery is not pincode-checked"
        else:
            note = "Standard delivery is not pincode-checked (a date is shown for any pincode); 'Now' quick delivery not available here"
        return Delivery(pincode=pincode, serviceable=None, fee=fee, note=note)

    @staticmethod
    def merge_buttons(flash: Delivery, data: dict) -> Delivery:
        """Add the size's own shipping time ("0 - 1 days"; extraSourcingDays > 0 = sourced from a partner)."""
        btns = ((data or {}).get("variantRecommendedButtons") or {}).get("buttons") or []
        b = next((x for x in btns if x.get("isDefault")), btns[0] if btns else None)
        if not b:
            return flash
        text = b.get("shippingTime")
        days = None
        m = re.search(r"(\d+)\s*days?\s*$", text or "")
        if m:
            days = int(m.group(1)) + int(b.get("extraSourcingDays") or 0)
        avail = b.get("availability")
        if avail == "flash":
            kind = (b.get("flashType") or "quick").replace("_", " ")
            return Delivery(
                pincode=flash.pincode,
                serviceable=True,
                eta_text=f"{kind.capitalize()} delivery" + (f" (ships in {text})" if text else ""),
                eta_days=0 if b.get("flashType") == "same_day" else 1 if b.get("flashType") == "next_day" else days,
                fee=flash.fee,
                note="Culture Circle Now quick delivery from a local store",
            )
        flash.eta_text = f"Ships in {text}" if text else None
        flash.eta_days = None  # shippingTime is dispatch time, not a delivery date
        flash.fee = None  # the quick-delivery fee does not apply to this size
        if avail != "instant_ship":
            flash.note = f"SOURCED from a partner seller after order; {flash.note}"
        return flash

    @staticmethod
    def parse_pdp(html: str, ref: ListingRef) -> ListingSnapshot:
        p = _object_after(rsc_text(html), "initialProduct", "{") or {}
        offers, instant, sourced = [], [], []
        for v in p.get("variants") or []:
            label = v.get("title") or ""
            price = to_int(v.get("lowestPrice")) or None
            ok = bool(v.get("isPurchasable")) and price is not None
            is_instant = bool(v.get("isInstantAvailable"))
            uk = parse_uk_size(label)
            if ok:
                (instant if is_instant else sourced).append(label)
            offers.append(
                SizeOffer(
                    size_label=label,
                    size_uk=uk,
                    stock=StockState.IN_STOCK if ok else StockState.OUT,
                    price=price if ok else None,
                    mrp=None,
                    stock_left=to_int(v.get("quantityLeft")) or None,
                    seller="Culture Circle (instant)" if is_instant else "Culture Circle partner seller",
                    seller_label=SellerLabel.RESELLER,
                    variant_id=str(v.get("id")),
                )
            )
        delivery = None
        if sourced and not instant:
            delivery = "SOURCED: no instant stock, partner seller ships after order"
        elif instant:
            delivery = f"Instant in {', '.join(instant)}; other sizes SOURCED from partner sellers"
        slug_ = p.get("slug") or ref.store_product_id
        attrs = p.get("productAttributes") or {}
        return ListingSnapshot(
            store=Store.CULTURECIRCLE,
            store_product_id=slug_,
            url=f"{BASE}/products/all/{slug_}",
            title=p.get("title") or ref.title,
            colour=attrs.get("Colourway"),
            style_code=norm_style(find_style_code(" ".join(str(x) for x in (p.get("skuId"), p.get("model"))))),
            offers=offers,
            delivery_text=delivery,
        )
