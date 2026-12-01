"""Offline tests for pincode delivery checks on the Shopify boutiques, Superkicks, Converse, VegNonVeg and
Culture Circle (responses captured 1 Dec 2026)."""

import gzip
import json
from datetime import date
from pathlib import Path

from sneakerping_scrapers.http import FetchError
from sneakerping_scrapers.stores.base import ListingRef
from sneakerping_scrapers.stores.converse import Converse
from sneakerping_scrapers.stores.crepdog import Crepdog
from sneakerping_scrapers.stores.culturecircle import CultureCircle
from sneakerping_scrapers.stores.hustleculture import HustleCulture
from sneakerping_scrapers.stores.limitededt import LimitedEdt
from sneakerping_scrapers.stores.mainstreet import Mainstreet
from sneakerping_scrapers.stores.superkicks import Superkicks
from sneakerping_scrapers.stores.vegnonveg import VegNonVeg

FIX = Path(__file__).parent / "fixtures"
TODAY = date(2026, 12, 1)


def js(name: str) -> dict:
    return json.loads(gzip.decompress((FIX / name).read_bytes()).decode())


class Resp:
    def __init__(self, data):
        self._d = data
        self.text = json.dumps(data)


class FakeHttp:
    """Returns canned JSON by URL substring and records calls."""

    def __init__(self, routes=None):
        self.routes = routes or {}
        self.calls = []

    def _find(self, url, params):
        self.calls.append((url, params))
        for key, val in self.routes.items():
            if key in url or key in json.dumps(params or {}):
                return val
        raise FetchError(f"unexpected {url}")

    def get(self, url, *, params=None, headers=None):
        return Resp(self._find(url, params))

    def get_json(self, url, *, params=None, headers=None):
        return self._find(url, params)


def gq(name: str) -> dict:
    """The GraphQL `data` payload (what CultureCircle._gql hands to the parsers)."""
    return js(name)["data"]


REF = ListingRef("some-handle", "https://x/products/some-handle")


# --- Superkicks (Zippy widget) ---------------------------------------------------
def test_superkicks_zippy_ok():
    d = Superkicks.parse_zippy(js("pincode_superkicks_zippy_ok.json.gz"), "560001", today=TODAY)
    assert d.serviceable is True and d.eta_days == 6
    assert d.eta_text == "Express delivery by 5th Dec to 7th Dec"


def test_superkicks_zippy_far_and_fail():
    far = Superkicks.parse_zippy(js("pincode_superkicks_zippy_far.json.gz"), "744101", today=TODAY)
    assert far.serviceable is True and far.eta_days == 7 and far.eta_text == "Express delivery by 8th Dec"
    no = Superkicks.parse_zippy(js("pincode_superkicks_zippy_fail.json.gz"), "000000", today=TODAY)
    assert no.serviceable is False and no.eta_text == "Currently we are unavailable here" and no.eta_days is None


def test_superkicks_zippy_garbage_is_unknown():
    assert Superkicks.parse_zippy({"msg": ""}, "560001", today=TODAY).serviceable is None


def test_superkicks_year_rollover():
    d = Superkicks.parse_zippy({"flag": 1, "etd_max_date": "03 Jan", "msg": ""}, "560001", today=date(2026, 12, 30))
    assert d.eta_days == 4


def test_superkicks_check_pincode_flow_caches_scope():
    http = FakeHttp({"scope.php": js("pincode_superkicks_scope.json.gz"), "superkicks.php": js("pincode_superkicks_zippy_ok.json.gz")})
    a = Superkicks(http)
    assert a.check_pincode(REF, "560001").serviceable is True
    assert a.check_pincode(REF, "110001").serviceable is True
    assert [("scope.php" in u) for u, _ in http.calls] == [True, False, False]  # scope fetched once
    assert http.calls[1][1]["set_id"] == 4802 and http.calls[1][1]["q"] == "560001"


def test_superkicks_scope_disabled_is_unknown():
    a = Superkicks(FakeHttp({"scope.php": {"app_enabled": 0}}))
    assert a.check_pincode(REF, "560001").serviceable is None


# --- stores with no pincode checker: policy only, never True/False ------------------
def test_policy_only_stores_make_no_request_and_stay_unknown():
    for cls in (LimitedEdt, Converse, VegNonVeg):
        http = FakeHttp()
        d = cls(http).check_pincode(REF, "795001")
        assert d.serviceable is None and d.note and d.eta_text and http.calls == [], cls
    assert "no real check" in Converse(FakeHttp()).check_pincode(REF, "560001").note
    assert "Blue Dart" in LimitedEdt(FakeHttp()).check_pincode(REF, "560001").note


def test_invalid_pincode_is_rejected_without_requests():
    for cls in (LimitedEdt, Converse, VegNonVeg, Crepdog, Superkicks, CultureCircle):
        http = FakeHttp()
        d = cls(http).check_pincode(REF, "12345")
        assert d.serviceable is None and "valid 6-digit" in d.note and http.calls == []


def test_resellers_keep_sourcing_delay_in_note():
    hustle = {"handle": "h", "options": [{"name": "Shipping Method", "position": 2, "values": ["21 - 28 Days"]}], "variants": []}
    d = HustleCulture(FakeHttp({".js": hustle})).check_pincode(REF, "560001")
    assert d.serviceable is None and "pan-India" in d.note and "SOURCED: ships in 21 - 28 Days" in d.note
    main = {"handle": "h", "options": [{"name": "Delivery Timeline", "position": 2, "values": ["Ships In 28 Days"]}], "variants": []}
    d = Mainstreet(FakeHttp({".js": main})).check_pincode(REF, "795001")
    assert "SOURCED: Ships In 28 Days" in d.note and "Blue Dart" in d.note
    d = Crepdog(FakeHttp({".js": {"handle": "h", "tags": ["IMPORT"], "variants": []}})).check_pincode(REF, "744101")
    assert "SOURCED: tagged IMPORT" in d.note and d.eta_text == "Standard shipping 8-10 business days"


def test_reseller_product_fetch_failure_still_returns_policy():
    d = Crepdog(FakeHttp()).check_pincode(REF, "560001")  # FakeHttp raises FetchError
    assert d.serviceable is None and "no pincode checker" in d.note and "SOURCED" not in d.note


# --- Culture Circle ---------------------------------------------------------------
def test_culturecircle_flash_alone_never_claims_serviceable():
    yes = CultureCircle.parse_flash(gq("pincode_culturecircle_flash_yes.json.gz"), "110001")
    assert yes.serviceable is None and yes.fee == 199 and "Now" in yes.note
    no = CultureCircle.parse_flash(gq("pincode_culturecircle_flash_no.json.gz"), "795001")
    assert no.serviceable is None and no.fee is None and "not available" in no.note


def test_culturecircle_quick_delivery_for_a_size():
    flash = CultureCircle.parse_flash(gq("pincode_culturecircle_flash_yes.json.gz"), "110001")
    d = CultureCircle.merge_buttons(flash, gq("pincode_culturecircle_buttons_flash.json.gz"))
    assert d.serviceable is True and d.eta_days == 0 and d.fee == 199 and d.eta_text.startswith("Same day")


def test_culturecircle_instant_and_sourced_sizes():
    flash = CultureCircle.parse_flash(gq("pincode_culturecircle_flash_no.json.gz"), "560001")
    d = CultureCircle.merge_buttons(flash, gq("pincode_culturecircle_buttons_instant.json.gz"))
    assert d.serviceable is None and d.eta_text == "Ships in 0 - 1 days" and d.eta_days is None
    flash = CultureCircle.parse_flash(gq("pincode_culturecircle_flash_no.json.gz"), "560001")
    d = CultureCircle.merge_buttons(flash, gq("pincode_culturecircle_buttons_sourced.json.gz"))
    assert d.serviceable is None and d.eta_text == "Ships in 18 - 28 days" and d.note.startswith("SOURCED")


def test_culturecircle_check_pincode_flow():
    http = FakeHttp(
        {
            "CheckFlashAvailability": js("pincode_culturecircle_flash_yes.json.gz"),
            "VariantRecommendedButtons": js("pincode_culturecircle_buttons_flash.json.gz"),
        }
    )
    d = CultureCircle(http).check_pincode(REF, "110001", variant_id="VmFyaWFudFR5cGU6MzU4MDczMg==")
    assert d.serviceable is True and len(http.calls) == 2
    http = FakeHttp({"CheckFlashAvailability": js("pincode_culturecircle_flash_no.json.gz")})
    d = CultureCircle(http).check_pincode(REF, "795001")  # no size given: one request, unknown
    assert d.serviceable is None and len(http.calls) == 1
