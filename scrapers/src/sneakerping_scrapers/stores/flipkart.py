"""Flipkart.

On Flipkart every size is its own listing (own pid + seller + price).
fetch  : product page -> `window.__INITIAL_STATE__`
         - size swatches: size, pid per size; a disabled swatch = out of stock
           (verified against each size's own page), "Scarcity" = low stock
         - price/MRP of the page's own size (`ppd`), seller from the rendered
           "Fulfilled by <seller> <rating>" line, colour, return policy
         For sizes in `want_sizes` we also fetch that size's own page, so the
         price and seller we report for a tracked size are exact.
search : search page -> product links (pid) + title.
"""

from __future__ import annotations

import re
from urllib.parse import parse_qs, urljoin, urlparse

from selectolax.lexbor import LexborHTMLParser

from ..http import FetchError
from ..models import ListingSnapshot, SearchHit, SizeOffer, StockState, Store
from ..util import embedded_json, find_style_code, norm_style, parse_uk_size, seller_label, to_int
from .base import ListingRef, StoreAdapter

BASE = "https://www.flipkart.com"
_STOCK = {"InStock": StockState.IN_STOCK, "Scarcity": StockState.LOW, "OutOfStock": StockState.OUT}
_SELLER = re.compile(r"(?:Fulfilled|Sold) by\s+(.+?)\s+(\d(?:\.\d)?)\s*•")


def _walk(o, fn):
    if isinstance(o, dict):
        fn(o)
        for v in o.values():
            _walk(v, fn)
    elif isinstance(o, list):
        for v in o:
            _walk(v, fn)


def _pid(url: str) -> str | None:
    return (parse_qs(urlparse(url).query).get("pid") or [None])[0]


class Flipkart(StoreAdapter):
    store = Store.FLIPKART

    def search(self, query: str) -> list[SearchHit]:
        html = self.http.get(f"{BASE}/search", params={"q": query}).text
        return self.parse_search(html)

    @staticmethod
    def parse_search(html: str) -> list[SearchHit]:
        tree = LexborHTMLParser(html)
        hits: dict[str, SearchHit] = {}
        for a in tree.css("a[href*='/p/itm']"):
            href = a.attributes.get("href") or ""
            pid = _pid(href)
            if not pid or pid in hits:
                continue
            path = urlparse(href).path
            title = a.attributes.get("title") or path.split("/p/")[0].strip("/").replace("-", " ")
            hits[pid] = SearchHit(
                store=Store.FLIPKART,
                store_product_id=pid,
                url=urljoin(BASE, f"{path}?pid={pid}"),
                title=title,
            )
        return list(hits.values())

    def fetch(self, ref: ListingRef, want_sizes: set[float] | None = None) -> ListingSnapshot:
        html = self.http.get(ref.url).text
        snap, size_pages = self.parse_pdp(html, ref)
        for size in want_sizes or ():
            url = size_pages.get(size)
            offer = next((o for o in snap.offers if o.size_uk == size), None)
            if not url or offer is None or offer.stock == StockState.OUT or offer.price is not None:
                continue
            try:
                sub, _ = self.parse_pdp(self.http.get(url).text, ListingRef(_pid(url) or "", url))
            except FetchError:
                continue
            exact = next((o for o in sub.offers if o.size_uk == size), None)
            if exact and exact.price is not None:
                offer.price, offer.mrp, offer.seller, offer.seller_label = (
                    exact.price,
                    exact.mrp,
                    exact.seller,
                    exact.seller_label,
                )
        return snap

    @staticmethod
    def parse_pdp(html: str, ref: ListingRef) -> tuple[ListingSnapshot, dict[float, str]]:
        state = embedded_json(html, "__INITIAL_STATE__")
        if not state:
            raise FetchError("flipkart: no __INITIAL_STATE__")

        swatches: dict[str, dict] = {}
        main: dict = {}

        def visit(d: dict) -> None:
            action = d.get("action")
            if isinstance(action, dict):
                tr = action.get("tracking") or {}
                if tr.get("swatchId") == "size" and tr.get("selectedOptionValue"):
                    swatches.setdefault(
                        tr["selectedOptionValue"],
                        {
                            "state": (tr.get("contentType") or "").split(":")[0],
                            "url": action.get("url") or "",
                            # Verified 29 Nov 2026: a disabled size button == OUT_OF_STOCK on that size's page.
                            # contentType says "InStock" for every size, so it can't be trusted alone.
                            "disabled": bool((action.get("params") or {}).get("isClickDisabled")),
                        },
                    )
            pls = d.get("pls")
            if not main and isinstance(pls, dict) and "ppd" in d and pls.get("listingState") == "current":
                main.update(d)

        _walk(state, visit)

        page_pid = _pid(ref.url) or ref.store_product_id
        page_status = (main.get("pls") or {}).get("availabilityStatus")
        page_price = to_int((main.get("ppd") or {}).get("finalPrice"))
        page_mrp = to_int((main.get("ppd") or {}).get("mrp"))
        colour = next((a.get("attributeValue") for a in main.get("swa") or [] if a.get("attributeName") == "color"), None)
        rp = ((main.get("pi") or {}).get("returnPolicy")) or ""
        rdays = to_int(re.match(r"(\d+)", rp).group(1)) if re.match(r"(\d+)", rp) else None

        text_tree = LexborHTMLParser(html)
        for n in text_tree.css("script,style"):
            n.decompose()
        text = re.sub(r"\s+", " ", text_tree.body.text(separator=" ")) if text_tree.body else ""
        m = _SELLER.search(text)
        seller = m.group(1).strip() if m else None
        title_node = text_tree.css_first("h1")
        title = title_node.text(strip=True) if title_node else ref.title

        offers, size_pages = [], {}
        for label, sw in swatches.items():
            uk = parse_uk_size(label)
            sw_pid = _pid(sw["url"])
            is_page_size = sw_pid == page_pid
            if uk is not None and sw["url"]:
                size_pages[uk] = urljoin(BASE, sw["url"])
            if is_page_size and page_status:
                stock = StockState.OUT if page_status != "IN_STOCK" else _STOCK.get(sw["state"], StockState.IN_STOCK)
            elif sw["disabled"] or not sw["url"]:
                stock = StockState.OUT
            else:
                stock = _STOCK.get(sw["state"], StockState.IN_STOCK)
            offers.append(
                SizeOffer(
                    size_label=label,
                    size_uk=uk,
                    stock=stock,
                    price=page_price if is_page_size else None,
                    mrp=page_mrp,
                    seller=seller if is_page_size else None,
                    seller_label=seller_label(seller) if is_page_size else seller_label(None),
                    variant_id=sw_pid,
                )
            )
        if not offers and page_price is not None:  # single-size listing
            offers.append(
                SizeOffer(size_label="", size_uk=None, stock=StockState.IN_STOCK, price=page_price, mrp=page_mrp, seller=seller, seller_label=seller_label(seller))
            )

        style = None
        spec = re.search(r"Style Code\W{1,40}([A-Z0-9][A-Z0-9.\-]{5,20})", html)
        if spec:
            style = norm_style(find_style_code(spec.group(1)) or spec.group(1))
        return (
            ListingSnapshot(
                store=Store.FLIPKART,
                store_product_id=page_pid,
                url=ref.url,
                title=title,
                colour=colour,
                style_code=style,
                return_days=rdays,
                offers=offers,
            ),
            size_pages,
        )
