"""Tata CLiQ (tatacliq.com; main site only, not Tata CLiQ Luxury).

search : searchbff.tatacliq.com/products/mpl/search (the JSON the site's own search page calls;
         no auth header needed). Returns product cards: price, mrp, colour, ussid, inStockFlag.
fetch  : www.tatacliq.com/marketplacewebservices/v2/mpl/products/productDetails/<MP code>
         -> `variantOptions` lists every UK size with `isAvailable` and a *separate product code per size*;
         the page's own size also carries the buy-box seller, price, mrp and `winningSellerAvailableStock`.
         For other sizes we fetch their product code (only sizes in `want_sizes`, or every in-stock size
         up to MAX_SIZE_FETCH when none are given) to get exact price / seller / units left. Sizes that were
         not fetched keep price=None (we do not guess a price).

Caveats
- A Puma-style listing groups colourways: variantOptions is colour x size, so we keep only the page's colour.
- Style code is a heuristic: ASICS ussids embed it (seller 129393 + 1203A609 + 001 + n). Other brands: None
  unless the title carries one.
- Tata CLiQ Luxury (luxury.tatacliq.com) is NOT supported: its search API needs a client-computed `x-auth`
  header, which we do not replicate. See README / hand-off notes.
"""

from __future__ import annotations

import re
from datetime import date, datetime
from urllib.parse import urljoin

from ..http import Blocked, FetchError
from ..models import Delivery, ListingSnapshot, SearchHit, SellerLabel, SizeOffer, StockState, Store
from ..util import find_style_code, norm_style, parse_uk_size, seller_label, to_int
from .base import ListingRef, StoreAdapter

BASE = "https://www.tatacliq.com"
SEARCH = "https://searchbff.tatacliq.com/products/mpl/search"
PDP = BASE + "/marketplacewebservices/v2/mpl/products/productDetails/{code}"
PINCHECK = BASE + "/marketplacewebservices/v2/mpl/users/anonymous/checkPincode"
MAX_SIZE_FETCH = 10
LOW_STOCK = 3

_USSID_STYLE = re.compile(r"(1[012]\d{2}[AB]\d{3})(\d{3})")


def _style(ussid: str | None, title: str | None) -> str | None:
    m = _USSID_STYLE.search(ussid or "")
    if m:
        return norm_style("".join(m.groups()))
    return norm_style(find_style_code(title))


def _label(name: str | None) -> SellerLabel:
    if name and re.search(r"\btata\b|\bcliq\b|unistore", name, re.I):
        return SellerLabel.STORE
    return seller_label(name)


def _val(price: dict | None) -> int | None:
    if not price:
        return None
    return to_int(price.get("value") if price.get("value") is not None else price.get("doubleValue"))


class TataCliq(StoreAdapter):
    store = Store.TATACLIQ

    # ---- search ----------------------------------------------------------
    def search(self, query: str) -> list[SearchHit]:
        data = self.http.get_json(
            SEARCH,
            params={
                "searchText": f"{query}:relevance",
                "isKeywordRedirect": "false",
                "isKeywordRedirectEnabled": "true",
                "channel": "WEB",
                "isMDE": "true",
                "page": "0",
                "isTextSearch": "true",
                "isFilter": "false",
                "isPwa": "true",
                "pageSize": "40",
                "typeID": "all",
            },
        )
        return self.parse_search(data)

    @staticmethod
    def parse_search(data: dict) -> list[SearchHit]:
        hits = []
        for p in (data or {}).get("searchresult") or []:
            code = p.get("productId") or p.get("orgProductCode")
            if not code:
                continue
            price = p.get("price") or {}
            title = p.get("productname") or p.get("productTitle") or ""
            hits.append(
                SearchHit(
                    store=Store.TATACLIQ,
                    store_product_id=str(code),
                    url=urljoin(BASE, p.get("webURL") or f"/p-{str(code).lower()}"),
                    title=title,
                    brand=p.get("brandname"),
                    colour=p.get("productColor"),
                    price=_val(price.get("sellingPrice")),
                    mrp=_val(price.get("mrpPrice")),
                    style_code=_style(p.get("ussid"), title),
                    available=bool(p.get("inStockFlag")),
                )
            )
        return hits

    # ---- pincode ---------------------------------------------------------
    def check_pincode(
        self, ref: ListingRef, pincode: str, variant_id: str | None = None, size_uk: float | None = None
    ) -> Delivery:
        """The PDP's "check delivery" call: POST .../users/anonymous/checkPincode?productCode=<size code>&pin=<pin>
        (no auth header needed; the same request the page makes for an anonymous shopper)."""
        params = {"productCode": variant_id or ref.store_product_id, "pin": pincode,
                  "exchangeAvailable": "false", "isMDE": "true"}
        try:
            data = self.http.post(PINCHECK, params=params).json()
        except Blocked:
            raise
        except FetchError:
            raise
        except Exception as exc:
            raise FetchError(f"tatacliq: pincode check not JSON: {exc}") from exc
        return self.parse_pincode(data, pincode)

    @staticmethod
    def parse_pincode(data: dict, pincode: str, today: date | None = None) -> Delivery:
        """`listOfDataList[0].value.pincodeListResponse` has one row per seller (ussid); serviceable if any is "Y"."""
        today = today or date.today()
        value = (((data or {}).get("listOfDataList") or [{}])[0] or {}).get("value") or {}
        rows = value.get("pincodeListResponse") or []
        msg = (data or {}).get("productNotServiceabilityMessage")
        if not rows:
            if msg:
                return Delivery(pincode=pincode, serviceable=False, note=msg)
            return Delivery(pincode=pincode, serviceable=None, note="unrecognised response")
        good = [x for x in rows if x.get("isServicable") == "Y"]
        if not good:
            note = next((x.get("productNotServiceabilityMessage") for x in rows if x.get("productNotServiceabilityMessage")), msg)
            return Delivery(pincode=pincode, serviceable=False, note=note)
        best: date | None = None
        for x in good:
            for m in x.get("validDeliveryModes") or []:
                try:
                    # the store writes MM-DD-YYYY HH:MM:SS
                    d = datetime.strptime(m.get("deliveryDate") or "", "%m-%d-%Y %H:%M:%S").date()
                except ValueError:
                    continue
                if best is None or d < best:
                    best = d
        cod = any(x.get("cod") == "Y" for x in good)
        if best is None:
            return Delivery(pincode=pincode, serviceable=True, cod=cod, note="no delivery date given")
        return Delivery(
            pincode=pincode,
            serviceable=True,
            eta_text=f"Delivery by {best.strftime('%a, ')}{best.day} {best.strftime('%b')}",
            eta_days=(best - today).days,
            cod=cod,
        )

    # ---- fetch -----------------------------------------------------------
    def fetch(self, ref: ListingRef, want_sizes: set[float] | None = None) -> ListingSnapshot:
        data = self.http.get_json(PDP.format(code=ref.store_product_id), params={"isPwa": "true", "isMDE": "true"})
        snap = self.parse_pdp(data, ref)
        # exact per-size price/seller for the other sizes (each size is its own product code)
        codes = self.size_codes(data)
        todo = [
            o for o in snap.offers
            if o.variant_id != snap.store_product_id
            and o.stock != StockState.OUT
            and (o.size_uk in want_sizes if want_sizes else True)
        ][: (None if want_sizes else MAX_SIZE_FETCH)]
        for o in todo:
            code = codes.get(o.variant_id or "")
            if not code:
                continue
            try:
                sub = self.http.get_json(PDP.format(code=code), params={"isPwa": "true", "isMDE": "true"})
            except FetchError:
                continue
            self.apply_size_page(o, sub)
        return snap

    @staticmethod
    def size_codes(data: dict) -> dict[str, str]:
        return {c: c for c in ((v.get("sizelink") or {}).get("productCode") for v in data.get("variantOptions") or []) if c}

    @staticmethod
    def _stock(available: bool, left: int | None) -> StockState:
        if not available:
            return StockState.OUT
        return StockState.LOW if left is not None and left <= LOW_STOCK else StockState.IN_STOCK

    @staticmethod
    def apply_size_page(offer: SizeOffer, sub: dict) -> None:
        """Fill price/seller/stock on `offer` from that size's own productDetails response."""
        if (sub or {}).get("status") != "SUCCESS":
            return
        left = to_int(sub.get("winningSellerAvailableStock"))
        offer.price = _val(sub.get("winningSellerPrice")) or offer.price
        offer.mrp = _val(sub.get("mrpPrice")) or offer.mrp
        offer.stock_left = left
        name = sub.get("winningSellerName")
        offer.seller, offer.seller_label = name, _label(name)
        if sub.get("allOOStock") or (left is not None and left <= 0):
            offer.stock = StockState.OUT
        else:
            offer.stock = TataCliq._stock(True, left)

    @staticmethod
    def parse_pdp(data: dict, ref: ListingRef) -> ListingSnapshot:
        if not data or data.get("status") != "SUCCESS":
            raise FetchError(f"tatacliq: bad product response for {ref.store_product_id}")
        code = str(data.get("productListingId") or ref.store_product_id)
        colour = data.get("productColor")
        seller = data.get("winningSellerName")
        left = to_int(data.get("winningSellerAvailableStock"))
        price = _val(data.get("winningSellerPrice"))
        mrp = _val(data.get("mrpPrice"))
        offers: list[SizeOffer] = []
        seen: set[str] = set()
        for v in data.get("variantOptions") or []:
            sl, cl = v.get("sizelink") or {}, v.get("colorlink") or {}
            pc = sl.get("productCode")
            if not pc or pc in seen:
                continue
            # grouped listings are colour x size; keep this page's colourway
            if colour and cl.get("color") and cl["color"] != colour:
                continue
            seen.add(pc)
            label = sl.get("size") or sl.get("brandSize") or ""
            avail = bool(sl.get("isAvailable"))
            me = pc == code
            offers.append(
                SizeOffer(
                    size_label=label,
                    size_uk=parse_uk_size(re.sub(r"^UK/IND-?", "", label, flags=re.I)),
                    stock=TataCliq._stock(avail, left if me else None),
                    price=price if me and avail else None,
                    mrp=mrp if me and avail else None,
                    stock_left=left if me and avail else None,
                    seller=seller if me and avail else None,
                    seller_label=_label(seller) if me and avail else SellerLabel.UNKNOWN,
                    variant_id=pc,
                )
            )
        delivery = {d.get("key"): d.get("value") for d in data.get("deliveryModesATP") or []}
        title = data.get("productTitle") or data.get("productName") or ref.title
        return ListingSnapshot(
            store=Store.TATACLIQ,
            store_product_id=code,
            url=urljoin(BASE, (data.get("seo") or {}).get("canonicalURL") or ref.url),
            title=title,
            offers=offers,
            colour=colour,
            style_code=_style(data.get("winningUssID"), title),
            delivery_text=delivery.get("home-delivery") or delivery.get("express-delivery"),
            return_days=to_int(data.get("returnPolicy")),
        )
