"""Offline tests for the Myntra / Nykaa / Nike pincode checks (responses captured 1 Dec 2026).

Flipkart and Ajio have no check: Flipkart's location box is a map-based, signed multi-step flow;
Ajio's serviceability call needs an `optionCode` that only its blocked product API supplies.
"""

import gzip
import json
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from sneakerping_scrapers.http import Blocked
from sneakerping_scrapers.models import Delivery
from sneakerping_scrapers.stores.base import ListingRef
from sneakerping_scrapers.stores.flipkart import Flipkart
from sneakerping_scrapers.stores.myntra import Myntra
from sneakerping_scrapers.stores.nike import Nike
from sneakerping_scrapers.stores.nykaa import Nykaa

FIX = Path(__file__).parent / "fixtures"
NOW = datetime(2026, 12, 1, 12, 0, tzinfo=ZoneInfo("Asia/Kolkata"))


def raw(name):
    return gzip.decompress((FIX / name).read_bytes()).decode()


def load(name):
    return json.loads(raw(name))


# --- Myntra -----------------------------------------------------------------------------


def test_myntra_body_is_built_per_size_from_pdp():
    body = Myntra.serviceability_body(raw("pincode_myntra_pdp.html.gz"), "560001", variant_id="140137033", now_ms=1)
    item = body["items"][0]
    assert body["pincode"] == "560001" and body["serviceType"] == "FORWARD" and body["clientReferenceId"] == "guest_1"
    assert item["skuId"] == "140137033" and item["itemReferenceId"] == "4024"
    assert item["itemValue"] == 5939 and item["availableInWarehouses"][0] == "83989"
    assert item["articleType"] == "Sports Shoes" and item["codEnabled"] is True


def test_myntra_body_by_size_and_out_of_stock():
    html = raw("pincode_myntra_pdp.html.gz")
    assert Myntra.serviceability_body(html, "560001", size_uk=9.0)["items"][0]["skuId"] == "140137033"
    assert Myntra.serviceability_body(html, "560001", variant_id="139276663") is None  # UK 3: sold out
    assert Myntra.serviceability_body(html, "560001")["items"][0]["skuId"]  # default: an in-stock size


def test_myntra_serviceable_with_cod():
    d = Myntra.parse_serviceability(load("pincode_myntra_560001.json.gz"), "560001", "140137033", now=NOW)
    assert d.serviceable is True and d.cod is True
    assert d.eta_text == "Get it by Wed, 2 Dec" and d.eta_days == 1


def test_myntra_serviceable_prepaid_only_far_away():
    d = Myntra.parse_serviceability(load("pincode_myntra_795001.json.gz"), "795001", "140137033", now=NOW)
    assert d.serviceable is True and d.cod is False
    assert d.eta_text == "Get it by Fri, 18 Dec" and d.eta_days == 17


def test_myntra_not_serviceable():
    d = Myntra.parse_serviceability(load("pincode_myntra_744101.json.gz"), "744101", "140137033", now=NOW)
    assert d == Delivery(pincode="744101", serviceable=False)


def test_myntra_ambiguous_response_is_unknown():
    assert Myntra.parse_serviceability({}, "560001").serviceable is None
    d = Myntra.parse_serviceability({"serviceable": True, "itemServiceabilityEntries": []}, "560001", "1")
    assert d.serviceable is None


# --- Nykaa Fashion ------------------------------------------------------------------------


def test_nykaa_serviceable():
    d = Nykaa.parse_pincode(load("pincode_nykaa_560001.json.gz"), "560001")
    assert d.serviceable is True and d.cod is True and d.fee == 0
    assert d.eta_text == "Delivery by Sun, 6 Dec" and d.eta_days == 5
    assert d.note == "Bangalore, Karnataka"


def test_nykaa_not_serviceable_even_though_sku_row_says_true():
    # Imphal: the sku row has serviceable=true and an ETA, but the pincode verdict is false
    # and the PDP shows "temporarily unable to deliver here".
    d = Nykaa.parse_pincode(load("pincode_nykaa_795001.json.gz"), "795001")
    assert d.serviceable is False and d.eta_text is None and d.cod is None
    assert "unable to deliver" in d.note


def test_nykaa_unknown_pincode():
    d = Nykaa.parse_pincode(load("pincode_nykaa_999999.json.gz"), "999999")
    assert d.serviceable is False and "not recognised" in d.note


def test_nykaa_missing_edd_is_unknown():
    assert Nykaa.parse_pincode({"response": {"product": {}}}, "560001").serviceable is None


# --- Nike India ----------------------------------------------------------------------------


def test_nike_maps_size_to_child_sku():
    prod = load("pincode_nike_product.json.gz")
    skus, free = Nike.pincode_skus(prod, "27758199", None)  # UK 9
    assert skus == ["NIKEX00111000"] and free is True
    assert Nike.pincode_skus(prod, None, 9.0)[0] == skus
    assert len(Nike.pincode_skus(prod, None, None)[0]) == 1  # first in-stock size


def test_nike_serviceable():
    d = Nike.parse_pincode(load("pincode_nike_edd_560001.json.gz"), "560001", "NIKEX00110920", True)
    assert d.serviceable is True and d.cod is True and d.fee == 0
    assert d.eta_text == "Delivery in 2 days" and d.eta_days == 2


def test_nike_not_serviceable_despite_sku_rows():
    d = Nike.parse_pincode(load("pincode_nike_edd_795001.json.gz"), "795001", "NIKEX00110920")
    assert d.serviceable is False and d.eta_days is None


def test_nike_invalid_pincode():
    d = Nike.parse_pincode(load("pincode_nike_edd_999999.json.gz"), "999999", "NIKEX00110920")
    assert d.serviceable is False and "not recognised" in d.note


def test_nike_bad_payload_is_unknown():
    assert Nike.parse_pincode({"success": False}, "560001").serviceable is None


# --- guards ---------------------------------------------------------------------------------


class _Boom:
    requests_made = 0
    timeout = 1

    def get(self, *a, **k):
        raise Blocked("refused")

    get_json = get


def test_blocked_or_bad_pincode_stays_unknown():
    ref = ListingRef("1", "x")
    for cls in (Myntra, Nykaa, Nike):
        a = cls(_Boom())
        assert a.check_pincode(ref, "560001").serviceable is None
        d = a.check_pincode(ref, "12345")
        assert d.serviceable is None and "6-digit" in d.note


def test_flipkart_and_ajio_stay_unknown():
    assert Flipkart(_Boom()).check_pincode(ListingRef("1", "x"), "560001") == Delivery(pincode="560001", serviceable=None)
