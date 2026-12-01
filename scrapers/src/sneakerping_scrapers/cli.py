"""Command line.

  uv run sneakerping discover [--store myntra] [--model asics-gel-1130]
  uv run sneakerping snapshot [--store ...] [--model ...] [--sizes 9,10]
  uv run sneakerping show asics-gel-1130 --size 9
  uv run sneakerping events [--limit 30]
  uv run sneakerping health
  uv run sneakerping loop --every 600       # snapshot every 10 min, discover daily
"""

from __future__ import annotations

import argparse
import json
import logging
import os
import time
from datetime import datetime, timezone

from .catalog import BY_ID, MODELS
from .db import DB
from .models import Store
from .runner import discover, snapshot

DEFAULT_DB = os.environ.get("SNEAKERPING_DB", "data/sneakerping.db")
STALE_MIN = 30


def _age_min(ts: str) -> int:
    return int((datetime.now(timezone.utc) - datetime.fromisoformat(ts)).total_seconds() // 60)


def _stores(arg: str | None) -> list[Store] | None:
    return [Store(s.strip()) for s in arg.split(",")] if arg else None


def _models(arg: str | None):
    return [BY_ID[m.strip()] for m in arg.split(",")] if arg else None


def cmd_show(db: DB, model_id: str, size: float | None) -> None:
    q = """SELECT l.store, l.colour, l.title, l.style_code, l.url, t.size_label, t.size_uk, t.stock, t.price, t.mrp,
                  t.offer_price, t.stock_left, t.seller, t.seller_label, t.updated_at
           FROM latest t JOIN listings l ON l.id=t.listing_id
           WHERE l.model_id=? AND l.active=1"""
    args: list = [model_id]
    if size is not None:
        q += " AND t.size_uk=?"
        args.append(size)
    rows = db.conn.execute(q + " ORDER BY (t.stock='out'), t.price", args).fetchall()
    print(f"{BY_ID[model_id].brand} {BY_ID[model_id].name}" + (f" · UK {size:g}" if size else "") + f" · {len(rows)} rows")
    for r in rows:
        age = _age_min(r["updated_at"])
        stale = "  STALE" if age > STALE_MIN else ""
        price = f"₹{r['price']:,}" if r["price"] else "—"
        mrp = f"(MRP ₹{r['mrp']:,})" if r["mrp"] and r["mrp"] != r["price"] else ""
        offer = f" coupon ₹{r['offer_price']:,}" if r["offer_price"] else ""
        left = f" {r['stock_left']} left" if r["stock_left"] and r["stock_left"] <= 3 else ""
        print(
            f"  {r['store']:10} {('UK ' + format(r['size_uk'], 'g')) if r['size_uk'] else r['size_label']:7} "
            f"{r['stock']:8} {price:>8} {mrp:16}{offer}{left}  {r['seller_label']:11} "
            f"{(r['colour'] or '')[:28]:28} {age}m{stale}"
        )


def cmd_health(db: DB) -> None:
    rows = db.conn.execute(
        """SELECT r.* FROM runs r JOIN (SELECT store, kind, MAX(id) id FROM runs GROUP BY store, kind) x ON x.id=r.id
           ORDER BY r.kind, r.store"""
    ).fetchall()
    for r in rows:
        status = "BLOCKED" if r["blocked"] else ("FAILING" if r["failed"] and not r["ok"] else "ok")
        print(
            f"{r['kind']:9} {r['store']:10} {status:8} ok={r['ok']} failed={r['failed']} req={r['requests']} "
            f"at={r['finished_at']} {('err=' + r['error'][:80]) if r['error'] else ''}"
        )
    print()
    for r in db.conn.execute(
        "SELECT store, model_id, COUNT(*) n, SUM(style_code IS NOT NULL) coded FROM listings WHERE active=1 GROUP BY store, model_id ORDER BY model_id, store"
    ):
        print(f"  {r['model_id']:22} {r['store']:10} listings={r['n']:3} with_style_code={r['coded']}")


def cmd_events(db: DB, limit: int) -> None:
    for r in db.conn.execute(
        """SELECT e.*, l.store, l.model_id, l.colour FROM events e JOIN listings l ON l.id=e.listing_id
           ORDER BY e.id DESC LIMIT ?""",
        (limit,),
    ):
        print(
            f"{r['ts']} {r['kind']:10} {r['store']:10} {r['model_id']:20} UK {r['size_uk'] or '?'} "
            f"{r['old_price']} -> {r['new_price']} {r['colour'] or ''}"
        )


def main() -> None:
    ap = argparse.ArgumentParser(prog="sneakerping")
    ap.add_argument("--db", default=DEFAULT_DB)
    ap.add_argument("-v", "--verbose", action="store_true")
    sub = ap.add_subparsers(dest="cmd", required=True)
    for name in ("discover", "snapshot", "loop"):
        p = sub.add_parser(name)
        p.add_argument("--store")
        p.add_argument("--model")
        if name != "discover":
            p.add_argument("--sizes", help="UK sizes people track, e.g. 8,9,10 (Flipkart/Ajio use it)")
        if name == "loop":
            p.add_argument("--every", type=int, default=600)
            p.add_argument("--discover-every", type=int, default=86400)
    p = sub.add_parser("show")
    p.add_argument("model", choices=[m.id for m in MODELS])
    p.add_argument("--size", type=float)
    p = sub.add_parser("events")
    p.add_argument("--limit", type=int, default=30)
    sub.add_parser("health")
    a = ap.parse_args()

    logging.basicConfig(level=logging.INFO if a.verbose else logging.WARNING, format="%(asctime)s %(levelname)s %(message)s")
    db = DB(a.db)
    sizes = {float(s) for s in a.sizes.split(",")} if getattr(a, "sizes", None) else None

    if a.cmd == "discover":
        print(json.dumps(discover(db, _stores(a.store), _models(a.model)), indent=1))
    elif a.cmd == "snapshot":
        print(json.dumps(snapshot(db, _stores(a.store), _models(a.model), sizes), indent=1))
    elif a.cmd == "show":
        cmd_show(db, a.model, a.size)
    elif a.cmd == "events":
        cmd_events(db, a.limit)
    elif a.cmd == "health":
        cmd_health(db)
    elif a.cmd == "loop":
        last_discover = 0.0
        while True:
            started = time.monotonic()
            if started - last_discover > a.discover_every:
                print(json.dumps(discover(db, _stores(a.store), _models(a.model))))
                last_discover = time.monotonic()
            print(json.dumps(snapshot(db, _stores(a.store), _models(a.model), sizes)))
            time.sleep(max(0, a.every - (time.monotonic() - started)))


if __name__ == "__main__":
    main()
