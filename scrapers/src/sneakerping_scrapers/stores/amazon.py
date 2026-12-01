"""Amazon India (amazon.in).

search : /s?k=<query> HTML. Result cards carry ASIN, brand + title, price, M.R.P. (no per-size data).
fetch  : /dp/<ASIN> HTML. Each size is its *own ASIN*. The landing page embeds the variation tables
         (`dimensionValuesDisplayData`: asin -> [size, colour]) and one swatch per size
         (`data-initiallyUnavailable`), but prices of the other sizes are loaded lazily, so:
           - the page's own ASIN gives exact price, M.R.P., buy-box seller, "Only N left", delivery, returns;
           - other sizes get stock from their swatch and price=None, unless the size is in `want_sizes`
             (or no `want_sizes` and we are told nothing): then we fetch that size's ASIN page (≈2 MB each,
             capped at MAX_SIZE_FETCH) for exact price/seller/stock.

Caveats
- The swatch flag is not fully reliable: a swatch can read "available" while the size's own page says
  "Currently unavailable" (seen on GEL-1130). Fetching the size's ASIN is the only exact check.
- Sizes are labelled "11 UK Men/ 10 UK Women" or "9 UK"; we take the first (men's/unisex) UK number.
- Only the buy-box seller of each ASIN is visible; other offers need the (heavier) offers listing.
- Amazon's robot check / 503 is raised as Blocked by Http or `_check_not_robot`; we never work around it.
  The official route for volume is the Product Advertising API (needs an Associates account).
"""

from __future__ import annotations

import html
import json
import re
from urllib.parse import urljoin

from ..http import Blocked, FetchError
from ..models import Delivery, ListingSnapshot, SearchHit, SellerLabel, SizeOffer, StockState, Store
from ..util import find_style_code, norm_style, parse_uk_size, seller_label, to_int
from .base import ListingRef, StoreAdapter

BASE = "https://www.amazon.in"
MAX_SIZE_FETCH = 6
LOW_STOCK = 3

_ROBOT = ("Robot Check", "Enter the characters you see", "api-services-support@amazon", "Type the characters")
_TAGS = re.compile(r"<[^>]+>")


def _text(s: str) -> str:
    return re.sub(r"\s+", " ", html.unescape(_TAGS.sub(" ", s))).strip()


def _check_not_robot(page: str) -> None:
    head = page[:200000]
    if any(m in head for m in _ROBOT):
        raise Blocked("amazon.in served a robot check")


def _json_after(page: str, key: str):
    """Value of `"key" : {...}` / `[...]` in an inline script, by bracket matching."""
    m = re.search(r'"%s"\s*:\s*' % re.escape(key), page)
    if not m:
        return None
    i = m.end()
    if page[i] not in "{[":
        return None
    open_c = page[i]
    close_c = "}" if open_c == "{" else "]"
    depth, in_str, esc = 0, False, False
    for j in range(i, len(page)):
        ch = page[j]
        if in_str:
            if esc:
                esc = False
            elif ch == "\\":
                esc = True
            elif ch == '"':
                in_str = False
        elif ch == '"':
            in_str = True
        elif ch == open_c:
            depth += 1
        elif ch == close_c:
            depth -= 1
            if depth == 0:
                try:
                    return json.loads(page[i : j + 1])
                except ValueError:
                    return None
    return None


def _uk(label: str) -> float | None:
    if re.search(r"\b(US|EU|CM)\b", label, re.I) and not re.search(r"\b(UK|IND)\b", label, re.I):
        return None
    return parse_uk_size(label)


def _label(name: str | None) -> SellerLabel:
    if name and re.match(r"\s*amazon\b", name, re.I):
        return SellerLabel.STORE
    return seller_label(name)


def _price(s: str | None) -> int | None:
    return to_int(s)


class Amazon(StoreAdapter):
    store = Store.AMAZON

    # ---- search ----------------------------------------------------------
    def check_pincode(
        self, ref: ListingRef, pincode: str, variant_id: str | None = None, size_uk: float | None = None
    ) -> Delivery:
        """Deliberately unknown. Changing Amazon's delivery location is a POST that needs an
        anti-CSRF token scraped from the page plus session state, which we do not do (and Amazon's terms
        forbid automated access). No request is made."""
        return Delivery(pincode=pincode, serviceable=None, note="set your pincode on Amazon")

    def search(self, query: str) -> list[SearchHit]:
        r = self.http.get(f"{BASE}/s", params={"k": query})
        return self.parse_search(r.text)

    @staticmethod
    def parse_search(page: str) -> list[SearchHit]:
        _check_not_robot(page)
        starts = [m.start() for m in re.finditer(r'data-component-type="s-search-result"', page)]
        starts.append(len(page))
        hits, seen = [], set()
        for a, b in zip(starts, starts[1:]):
            seg = page[max(0, a - 400) : b]
            m = re.search(r'data-asin="([A-Z0-9]{10})"', seg)
            if not m or m.group(1) in seen:
                continue
            asin = m.group(1)
            seg = re.sub(r"<(script|style)[^>]*>.*?</\1>", "", seg, flags=re.S)
            h2 = re.findall(r"<h2[^>]*>(.*?)</h2>", seg, re.S)
            texts = [_text(x) for x in h2[:2]]  # brand line + title; later h2s are carousels
            if not texts:
                continue
            brand = texts[0] if len(texts) > 1 else None
            title = " ".join(texts) if len(texts) > 1 else texts[0]
            link = re.search(r'href="(/[^"]*?/dp/%s)' % asin, seg)
            offs = re.findall(r'a-offscreen">([^<]+)<', seg)
            price = _price(offs[0]) if offs else None
            mrp = None
            for x in offs[1:]:
                if "M.R.P" in x or "MRP" in x:
                    mrp = _price(re.sub(r"M\.?R\.?P\.?:?", "", x))
                    break
            if mrp is None and len(offs) > 1:
                mrp = _price(offs[-1])
            if price is not None and mrp is not None and mrp < price:
                mrp = None
            seen.add(asin)
            hits.append(
                SearchHit(
                    store=Store.AMAZON,
                    store_product_id=asin,
                    url=urljoin(BASE, link.group(1) if link else f"/dp/{asin}"),
                    title=title,
                    brand=brand,
                    price=price,
                    mrp=mrp,
                    style_code=norm_style(find_style_code(title)),
                    available=price is not None,
                )
            )
        return hits

    # ---- fetch -----------------------------------------------------------
    def fetch(self, ref: ListingRef, want_sizes: set[float] | None = None) -> ListingSnapshot:
        asin = ref.store_product_id
        snap = self.parse_pdp(self.http.get(f"{BASE}/dp/{asin}").text, ref)
        if not want_sizes:
            return snap
        todo = [
            o for o in snap.offers
            if o.size_uk in want_sizes and o.variant_id != snap.store_product_id and o.stock != StockState.OUT
        ][:MAX_SIZE_FETCH]
        for o in todo:
            try:
                page = self.http.get(f"{BASE}/dp/{o.variant_id}").text
            except Blocked:
                raise
            except FetchError:
                continue
            self.apply_size_page(o, page)
        return snap

    @staticmethod
    def _buybox(page: str) -> dict:
        """Price, M.R.P., seller, units left, availability of the ASIN this page is for."""
        out_of_stock = 'id="outOfStock"' in page or ('id="add-to-cart-button"' not in page and "apex-pricetopay-value" not in page)
        price = mrp = seller = left = None
        i = page.find("apex-pricetopay-value")
        if i >= 0:
            m = re.search(r'a-price-whole">([\d,]+)', page[i : i + 800])
            price = _price(m.group(1)) if m else None
        m = re.search(r'data-basisprice-label[^>]*>\s*M\.R\.P\.?:?\s*₹?([\d,]+)', page) or re.search(
            r"M\.R\.P\.?:?\s*(?:&#x20b9;|₹)\s*([\d,]+)", page
        )
        if m:
            mrp = _price(m.group(1))
        m = re.search(r"id='sellerProfileTriggerId'[^>]*>([^<]+)<", page) or re.search(
            r'offer-display-feature-name="desktop-merchant-info".*?offer-display-feature-text-message[^>]*>\s*([^<]+?)\s*<',
            page,
            re.S,
        )
        if m:
            seller = html.unescape(m.group(1)).strip()
        m = re.search(r"Only (\d+) left in stock", page)
        if m:
            left = int(m.group(1))
        return {"oos": out_of_stock or price is None, "price": price, "mrp": mrp, "seller": seller, "left": left}

    @staticmethod
    def apply_size_page(offer: SizeOffer, page: str) -> None:
        """Fill `offer` from that size's own ASIN page."""
        _check_not_robot(page)
        b = Amazon._buybox(page)
        if b["oos"]:
            offer.stock, offer.price, offer.mrp, offer.stock_left = StockState.OUT, None, None, None
            return
        offer.price, offer.mrp, offer.stock_left = b["price"], b["mrp"], b["left"]
        offer.seller, offer.seller_label = b["seller"], _label(b["seller"])
        offer.stock = StockState.LOW if b["left"] is not None and b["left"] <= LOW_STOCK else StockState.IN_STOCK

    @staticmethod
    def parse_pdp(page: str, ref: ListingRef) -> ListingSnapshot:
        _check_not_robot(page)
        m = re.search(r'id="productTitle"[^>]*>(.*?)</span>', page, re.S)
        t = re.search(r"<title>([^<]*)</title>", page)
        title = _text(m.group(1)) if m else (html.unescape(t.group(1)).strip() if t else ref.title)
        if not m and not t:
            raise FetchError(f"amazon: no product page for {ref.store_product_id}")

        cur = (re.search(r'"currentAsin"\s*:\s*"(\w{10})"', page) or re.search(r"/dp/(\w{10})", page))
        asin = cur.group(1) if cur else ref.store_product_id
        b = Amazon._buybox(page)
        left = b["left"]

        display = _json_after(page, "dimensionValuesDisplayData") or {}
        dims = _json_after(page, "dimensions") or []
        values = _json_after(page, "variationValues") or {}
        selected = _json_after(page, "selectedVariationValues") or {}
        size_i = next((i for i, d in enumerate(dims) if "size" in d.lower()), None)
        colour_i = next((i for i, d in enumerate(dims) if "colo" in d.lower()), None)
        colour = None
        if colour_i is not None:
            cname = dims[colour_i]
            try:
                colour = values[cname][selected[cname]]
            except (KeyError, IndexError, TypeError):
                colour = None
        unavailable = {
            a: u == "true"
            for a, u in re.findall(r'data-asin="(\w{10})"[^>]*?data-initiallyUnavailable="(\w+)"', page)
        }

        offers: list[SizeOffer] = []
        if size_i is not None and display:
            for a, vals in display.items():
                if colour_i is not None and colour is not None and vals[colour_i] != colour:
                    continue
                label = vals[size_i]
                me = a == asin
                if me:
                    out = b["oos"]
                else:
                    out = unavailable.get(a, False)
                live = me and not out
                offers.append(
                    SizeOffer(
                        size_label=label,
                        size_uk=_uk(label),
                        stock=StockState.OUT if out else (
                            StockState.LOW if live and left is not None and left <= LOW_STOCK else StockState.IN_STOCK
                        ),
                        price=b["price"] if live else None,
                        mrp=b["mrp"] if live else None,
                        stock_left=left if live else None,
                        seller=b["seller"] if live else None,
                        seller_label=_label(b["seller"]) if live else SellerLabel.UNKNOWN,
                        variant_id=a,
                    )
                )
            offers.sort(key=lambda o: (o.size_uk is None, o.size_uk or 0, o.size_label))
        else:  # single-size or non-variant page: one offer with the size from the title, if any
            sm = re.search(r"-\s*([\d.]+)\s*UK\b", title) or re.search(r"<title>[^<]*-\s*([\d.]+)\s*UK\b", page)
            label = f"{sm.group(1)} UK" if sm else ""
            offers.append(
                SizeOffer(
                    size_label=label,
                    size_uk=_uk(label),
                    stock=StockState.OUT if b["oos"] else StockState.IN_STOCK,
                    price=b["price"],
                    mrp=b["mrp"],
                    stock_left=left,
                    seller=b["seller"],
                    seller_label=_label(b["seller"]),
                    variant_id=asin,
                )
            )

        dm = re.search(r"FREE delivery\s+(.{3,45}?)\s*\.?\s+(?:Details|Or fastest)", _text(page[page.find("FREE delivery") - 50 :][:1500])) if "FREE delivery" in page else None
        rm = re.search(r"(\d+) days? Return", page)
        full_title = html.unescape(t.group(1)) if t else title
        return ListingSnapshot(
            store=Store.AMAZON,
            store_product_id=asin,
            url=f"{BASE}/dp/{asin}",
            title=title,
            offers=offers,
            colour=colour,
            style_code=norm_style(find_style_code(full_title) or find_style_code(title)),
            delivery_text=("FREE delivery " + dm.group(1)) if dm else None,
            return_days=int(rm.group(1)) if rm else None,
        )
