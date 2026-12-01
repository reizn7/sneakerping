"""Offline parser tests against pages captured on 29 Nov 2026 (tests/fixtures/*.gz)."""

import gzip
import json
from pathlib import Path

from sneakerping_scrapers.models import SellerLabel, StockState
from sneakerping_scrapers.stores.ajio import Ajio
from sneakerping_scrapers.stores.base import ListingRef
from sneakerping_scrapers.stores.flipkart import Flipkart
from sneakerping_scrapers.stores.myntra import Myntra
from sneakerping_scrapers.stores.nykaa import Nykaa
from sneakerping_scrapers.stores.vegnonveg import VegNonVeg
from sneakerping_scrapers.util import find_style_code, parse_uk_size, seller_label

FIX = Path(__file__).parent / "fixtures"


def load(name: str) -> str:
    return gzip.decompress((FIX / name).read_bytes()).decode("utf-8")


def test_parse_uk_size():
    assert parse_uk_size("UK 9") == 9.0
    assert parse_uk_size("UK11") == 11.0
    assert parse_uk_size("6 (EU 39)") == 6.0
    assert parse_uk_size("9.5") == 9.5
    assert parse_uk_size("US 9") is None
    assert parse_uk_size("") is None


def test_style_codes_and_sellers():
    assert find_style_code("1201A995.200-7") == "1201A995200"
    assert find_style_code("Additional Information : 1203A537.106") == "1203A537106"
    assert seller_label("ASICS INDIA PVT LTD") == SellerLabel.BRAND
    assert seller_label("Indiflashmart") == SellerLabel.THIRD_PARTY
    assert seller_label(None) == SellerLabel.UNKNOWN


def test_myntra_pdp():
    snap = Myntra.parse_pdp(load("myntra_pdp.html.gz"), ListingRef("43660644", "https://www.myntra.com/43660644"))
    by = {o.size_uk: o for o in snap.offers}
    assert by[9.0].stock == StockState.IN_STOCK and by[9.0].price == 5309 and by[9.0].stock_left == 63
    assert by[7.0].stock == StockState.LOW  # 2 left
    assert by[13.0].stock == StockState.OUT
    assert by[9.0].seller and by[9.0].seller_label == SellerLabel.THIRD_PARTY


def test_nykaa_product():
    data = json.loads(load("nykaa_product.json.gz"))
    snap = Nykaa.parse_product(data, ListingRef("24359361", ""))
    by = {o.size_uk: o for o in snap.offers}
    assert by[9.0].stock == StockState.LOW and by[9.0].stock_left == 1 and by[9.0].price == 7200
    assert sum(o.stock != StockState.OUT for o in snap.offers) == 1
    assert by[9.0].seller_label == SellerLabel.BRAND
    assert snap.style_code == "1203A609106"
    assert snap.return_days == 7


def test_vegnonveg_pdp():
    snap = VegNonVeg.parse_pdp(load("vnv_pdp.html.gz"), ListingRef("asics-gel-kayano-14-whitefjord-grey", ""))
    assert snap.style_code == "1203A537106"
    assert snap.offers and all(o.price == 9800 and o.mrp == 13999 for o in snap.offers)
    by = {o.size_uk: o for o in snap.offers}
    assert by[5.0].stock == StockState.IN_STOCK
    assert by[9.0].stock == StockState.OUT


def test_flipkart_pdp():
    url = "https://www.flipkart.com/asics-gel-1130-sneakers-unisex/p/itm11bab1499db6f?pid=SHOHP65TQQUHSWCY"
    snap, pages = Flipkart.parse_pdp(load("flipkart_pdp.html.gz"), ListingRef("SHOHP65TQQUHSWCY", url))
    sizes = {o.size_uk for o in snap.offers}
    assert {4.0, 6.0, 9.0, 12.0} <= sizes
    page_offer = next(o for o in snap.offers if o.variant_id == "SHOHP65TQQUHSWCY")
    assert page_offer.price == 8999 and page_offer.seller and "ASICS" in page_offer.seller.upper()
    assert page_offer.seller_label == SellerLabel.BRAND
    assert snap.colour and snap.return_days == 10
    assert 9.0 in pages
    by = {o.size_uk: o for o in snap.offers}
    assert by[4.0].stock == StockState.OUT and by[5.0].stock == StockState.OUT  # disabled buttons
    assert by[6.0].stock == StockState.IN_STOCK  # the page's own size, IN_STOCK per pls


def test_ajio_search_hits():
    data = json.loads(load("ajio_search_api.html.gz"))
    hits = [Ajio._hit(p) for p in data["products"]]
    assert hits[0].store_product_id == "469829762_beige" and hits[0].price == 5199 and hits[0].mrp == 9999
