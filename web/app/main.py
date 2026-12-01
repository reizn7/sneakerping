"""sneakerping website.

  /                      pick a shoe
  /s/<model>             pick a UK size (with how many stores have it)
  /s/<model>?size=9      every store's price for that size, trust labels, lowest seen, alert form
  /go/<listing>?size=9   logs the click, then redirects to the store (affiliate link later)
  POST /alert            saves an alert request (WhatsApp/email delivery wired separately)
"""

from __future__ import annotations

import re
from pathlib import Path

from fastapi import FastAPI, Form, HTTPException, Request
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

from . import delivery
from .data import Data

BASE = Path(__file__).parent
app = FastAPI(title="sneakerping", docs_url=None, redoc_url=None)
app.mount("/static", StaticFiles(directory=BASE / "static"), name="static")
templates = Jinja2Templates(directory=BASE / "templates")
templates.env.filters["inr"] = lambda v: f"₹{v:,}" if isinstance(v, int) else "—"
templates.env.filters["uk"] = lambda v: f"{v:g}" if isinstance(v, (int, float)) else str(v)
data = Data()


def _size(size: str | None) -> float | None:
    try:
        v = float(size) if size not in (None, "") else None
    except ValueError:
        return None
    return v if v is not None and 3 <= v <= 14 else None


@app.get("/", response_class=HTMLResponse)
def home(request: Request):
    return templates.TemplateResponse(
        request,
        "home.html",
        {"models": data.models(), "summaries": data.model_summaries(), "updated": data.last_updated_min()},
    )


PIN_COOKIE = "pin"


def _pin_error(pin: str | None, pincode: str | None) -> str | None:
    if pin is None or not pin.strip() or pincode:
        return None
    if not delivery.PIN_RE.match(pin.strip()):
        return "Enter a 6-digit pincode"
    return f"{pin.strip()} isn't in India Post's pincode list. Check for a typo?"


@app.get("/s/{model_id}", response_class=HTMLResponse)
def shoe(request: Request, model_id: str, size: str | None = None, alert: str | None = None, pin: str | None = None):
    model = data.model(model_id)
    if not model:
        raise HTTPException(404, "Unknown shoe")
    sizes = data.sizes(model_id)
    uk = _size(size)
    # ?pin= sets the pincode (and remembers it); "?pin=" with nothing clears it.
    pincode = delivery.valid_pin(pin) if pin is not None else delivery.valid_pin(request.cookies.get(PIN_COOKIE))
    ctx = {
        "model": model, "sizes": sizes, "size": uk, "alert": alert, "updated": data.last_updated_min(),
        "pincode": pincode, "place": delivery.place(pincode), "pin_error": _pin_error(pin, pincode),
    }
    if uk is not None:
        offers = data.offers(model_id, uk)
        buyable = [o for o in offers if o.stock != "out" and o.price]
        ctx.update(
            offers=offers,
            buyable=buyable,
            sold_out=[o for o in offers if o.stock == "out"],
            unpriced=[o for o in offers if o.stock != "out" and not o.price],
            best_trusted=next((o for o in buyable if o.tier == "trusted"), None),
            best_any=buyable[0] if buyable else None,
            lowest=data.lowest_seen(model_id, uk),
        )
    resp = templates.TemplateResponse(request, "shoe.html", ctx)
    if pin is not None:
        if pincode:
            resp.set_cookie(PIN_COOKIE, pincode, max_age=60 * 60 * 24 * 180, samesite="lax")
        elif not pin.strip():
            resp.delete_cookie(PIN_COOKIE)
    return resp


@app.get("/delivery/{model_id}")
def delivery_status(model_id: str, size: str, pin: str):
    """Delivery to `pin` for the cheapest in-stock offers of a shoe+size (called by the page)."""
    uk, pincode = _size(size), delivery.valid_pin(pin)
    if not data.model(model_id) or uk is None or not pincode:
        raise HTTPException(400, "Need a shoe, a UK size and a 6-digit pincode")
    offers = [o for o in data.offers(model_id, uk) if o.stock != "out" and o.price]
    # Always include the cheapest trusted offer even if it's not among the cheapest few.
    trusted = next((o for o in offers if o.tier == "trusted"), None)
    if trusted and trusted not in offers[: delivery.MAX_CHECKS]:
        offers.insert(0, offers.pop(offers.index(trusted)))
    rows = [
        {"listing_id": o.listing_id, "store": o.store, "store_product_id": o.store_product_id, "url": o.url,
         "title": o.title, "variant_id": o.variant_id, "size_uk": o.size_uk}
        for o in offers
    ]
    status = delivery.check_offers(data.db, rows, pincode)
    return JSONResponse({"pincode": pincode, "status": {str(k): v for k, v in status.items()}})


@app.get("/go/{listing_id}")
def go(listing_id: int, size: str | None = None, p: int | None = None, src: str | None = None):
    url = data.listing_url(listing_id)
    if not url:
        raise HTTPException(404)
    data.log_click(listing_id, _size(size), p, src or "web")
    # TODO: swap in the affiliate deep link per store once networks approve us.
    return RedirectResponse(url, status_code=302)


@app.post("/alert")
def alert(
    model_id: str = Form(...),
    size: str = Form(...),
    target_price: str = Form(""),
    whatsapp: str = Form(""),
    email: str = Form(""),
    whatsapp_optin: str = Form(""),
    trusted_only: str = Form(""),
):
    model = data.model(model_id)
    uk = _size(size)
    if not model or uk is None:
        raise HTTPException(400, "Pick a shoe and a size")
    phone = re.sub(r"\D", "", whatsapp)
    if phone and len(phone) == 10:
        phone = "91" + phone
    phone = phone if 11 <= len(phone) <= 13 else ""
    mail = email.strip() if re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email.strip()) else ""
    if not phone and not mail:
        return RedirectResponse(f"/s/{model_id}?size={uk:g}&alert=contact#alert", status_code=303)
    if phone and not whatsapp_optin:
        return RedirectResponse(f"/s/{model_id}?size={uk:g}&alert=optin#alert", status_code=303)
    target = int(re.sub(r"\D", "", target_price)) if re.search(r"\d", target_price) else None
    data.add_alert(
        model_id=model_id,
        size_uk=uk,
        target_price=target,
        whatsapp=phone or None,
        email=mail or None,
        whatsapp_optin=int(bool(phone and whatsapp_optin)),
        trusted_only=int(bool(trusted_only)),
        source="web",
    )
    return RedirectResponse(f"/s/{model_id}?size={uk:g}&alert=ok#alert", status_code=303)


@app.get("/healthz")
def healthz():
    return {"ok": True, "updated_min_ago": data.last_updated_min()}
