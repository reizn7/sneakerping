"""Offline pincode-check tests (responses captured live 1 Dec 2026)."""

import gzip
import json
from datetime import date
from pathlib import Path

from sneakerping_scrapers.stores.amazon import Amazon
from sneakerping_scrapers.stores.asics import Asics
from sneakerping_scrapers.stores.base import ListingRef
from sneakerping_scrapers.stores.onitsuka import Onitsuka
from sneakerping_scrapers.stores.tatacliq import TataCliq

FIX = Path(__file__).parent / "fixtures"
TODAY = date(2026, 12, 1)


def load(name: str) -> dict:
    return json.loads(gzip.decompress((FIX / name).read_bytes()).decode("utf-8"))


def test_tatacliq_serviceable():
    d = TataCliq.parse_pincode(load("pincode_tatacliq_560001.json.gz"), "560001", today=TODAY)
    assert d.serviceable is True and d.cod is True
    assert d.eta_text == "Delivery by Mon, 7 Dec" and d.eta_days == 6


def test_tatacliq_not_serviceable_and_invalid():
    d = TataCliq.parse_pincode(load("pincode_tatacliq_744101.json.gz"), "744101", today=TODAY)
    assert d.serviceable is False and d.note
    d = TataCliq.parse_pincode(load("pincode_tatacliq_999999.json.gz"), "999999", today=TODAY)
    assert d.serviceable is False and d.note == "Unable to service this location"
    assert TataCliq.parse_pincode({}, "1", today=TODAY).serviceable is None


def test_asics_serviceable():
    d = Asics.parse_pincode(load("pincode_asics_560001.json.gz"), "560001")
    assert d.serviceable is True and d.cod is True
    assert d.eta_text == "Delivery in 5-7 days" and d.eta_days == 7


def test_asics_not_serviceable():
    d = Asics.parse_pincode(load("pincode_asics_795001.json.gz"), "795001")
    assert d.serviceable is False and "not serviceable" in d.note
    assert Asics.parse_pincode({"errors": [{"message": "boom"}]}, "1").serviceable is None


def test_onitsuka_and_amazon_stay_unknown():
    ref = ListingRef("x", "u")
    assert Onitsuka(None).check_pincode(ref, "560001").serviceable is None
    d = Amazon(None).check_pincode(ref, "560001")
    assert d.serviceable is None and d.note == "set your pincode on Amazon"
