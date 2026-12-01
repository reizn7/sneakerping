"""Shared bits for the marketplace pincode checks (Myntra, Nykaa, Nike).

`post_json` is a thin wrapper over `Http.post` (rate-limited, refusals raise `Blocked`).
`parse_edd` reads the Nykaa-platform delivery-estimate shape that nykaafashion.com and
nike.in both return (skuDetails / pincodeDetails).
"""

from __future__ import annotations

import math
import re
from datetime import datetime

from ..http import FetchError, Http
from ..models import Delivery


def post_json(http: Http, url: str, body: dict, headers: dict[str, str] | None = None):
    """One polite JSON POST (the page's own request), via Http.post: 401/403/429/challenge -> Blocked."""
    r = http.post(url, json=body, headers=headers)
    try:
        return r.json()
    except Exception as exc:
        raise FetchError(f"not JSON from {url}: {exc}") from exc


def valid_pincode(pincode: str) -> bool:
    return bool(re.fullmatch(r"[1-9]\d{5}", pincode or ""))


def strip_tags(s: str | None) -> str | None:
    return re.sub(r"<[^>]+>", "", s).strip() if s else None


def parse_edd(edd: dict | None, pincode: str, sku: str | None = None, free_delivery: bool | None = None) -> Delivery:
    """`edd` = {"skuDetails": {"details": {...}}, "pincodeDetails": {...}} (the `data` of nike.in's
    edd/fetch, or `edd_info` of nykaafashion's V3 product call with &pincode=).

    The pincode-level `pincodeDetails.serviceable` is the verdict the site's "unable to deliver
    here" message follows; the per-sku rows say True even for pincodes it won't ship to
    (795001), so both must agree. Anything missing -> serviceable None.
    """
    pd = (edd or {}).get("pincodeDetails")
    details = (((edd or {}).get("skuDetails") or {}).get("details")) or {}
    if not isinstance(pd, dict) or pd.get("serviceable") is None:
        return Delivery(pincode=pincode, serviceable=None, note="no pincode verdict in response")
    entry = details.get(sku) if sku else None
    if entry is None and details:
        entry = next(iter(details.values()))
    if isinstance(entry, dict) and "serviceable" not in entry and entry:  # Nykaa nests by vendor id
        entry = next((v for v in entry.values() if isinstance(v, dict)), None)
    entry = entry if isinstance(entry, dict) else {}
    sku_ok = entry.get("serviceable")
    if not pd["serviceable"] or sku_ok is False:
        note = "pincode not recognised by the store" if not pd.get("city") and not pd["serviceable"] else (
            "store says it is temporarily unable to deliver here"
        )
        return Delivery(pincode=pincode, serviceable=False, note=note)
    tat = entry.get("o2dTat")  # hours order-to-delivery; the site's date is the ceiling in days
    days = math.ceil(tat / 24) if isinstance(tat, (int, float)) else None
    pm = entry.get("enabledPaymentMethods") or {}
    cod = pm.get("COD") if "COD" in pm else pd.get("codEnabled")
    return Delivery(
        pincode=pincode,
        serviceable=True,
        eta_text=entry.get("message") or None,
        eta_days=days,
        cod=cod if isinstance(cod, bool) else None,
        fee=0 if free_delivery else None,
        note=f"{pd.get('city')}, {pd.get('state')}" if pd.get("city") else None,
    )


def ist_days_until(epoch_ms: int, now: datetime | None = None) -> tuple[int, datetime]:
    from zoneinfo import ZoneInfo

    ist = ZoneInfo("Asia/Kolkata")
    when = datetime.fromtimestamp(epoch_ms / 1000, ist)
    today = (now or datetime.now(ist)).astimezone(ist).date()
    return (when.date() - today).days, when
