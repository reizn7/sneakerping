"""Discovery and snapshot cycles. One thread per store (each store has its own rate limit)."""

from __future__ import annotations

import logging
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor

from .catalog import MODELS, Model
from .db import DB
from .http import Blocked, FetchError, Http
from .models import Store
from .stores import ADAPTERS, ListingRef, StoreAdapter, make_adapters

log = logging.getLogger(__name__)


# Listings kept per model per store, in the store's own relevance order. Keeps each
# snapshot cycle light (Flipkart pages are ~1.4 MB). Raise once real demand is known.
MAX_PER_MODEL = 8


def _discover_store(db: DB, adapter: StoreAdapter, models: list[Model], cap: int = MAX_PER_MODEL) -> dict:
    run = db.start_run(adapter.store.value, "discover")
    before = adapter.http.requests_made
    found, failed, blocked, err = 0, 0, False, None
    for model in models:
        kept: dict[str, object] = {}
        for q in model.queries:
            try:
                hits = adapter.search(q)
            except Blocked as exc:
                blocked, err = True, str(exc)
                break
            except FetchError as exc:
                failed += 1
                err = str(exc)
                log.warning("%s search %r failed: %s", adapter.store, q, exc)
                continue
            for h in hits:
                if len(kept) < cap and h.store_product_id not in kept and model.matches(h.title, h.brand):
                    kept[h.store_product_id] = h
        for h in kept.values():
            db.upsert_listing(h, model.id)
        found += len(kept)
        if blocked:
            break
    db.finish_run(run, adapter.http.requests_made - before, found, failed, blocked, err)
    return {"store": adapter.store.value, "matched": found, "failed": failed, "blocked": blocked, "error": err}


def _snapshot_store(
    db: DB, adapter: StoreAdapter, models: list[Model], want_sizes: set[float] | None
) -> dict:
    run = db.start_run(adapter.store.value, "snapshot")
    before = adapter.http.requests_made
    ok = failed = n_events = 0
    blocked, err = False, None
    by_model: dict[str, list] = defaultdict(list)
    for row in db.listings(store=adapter.store.value):
        by_model[row["model_id"]].append(row)
    for model in models:
        rows = by_model.get(model.id) or []
        if not rows:
            continue
        refs = [ListingRef(r["store_product_id"], r["url"], r["title"] or "") for r in rows]
        try:
            if adapter.store == Store.AJIO:
                pairs = list(zip(rows, adapter.fetch_group(model.queries[0], refs, want_sizes)))
            else:
                pairs = []
                for row, ref in zip(rows, refs):
                    try:
                        pairs.append((row, adapter.fetch(ref, want_sizes)))
                    except Blocked:
                        raise
                    except FetchError as exc:
                        failed += 1
                        err = str(exc)
                        if str(exc).startswith("404"):  # product removed; discovery re-adds it if it returns
                            db.deactivate(row["id"], str(exc))
                        else:
                            db.mark_fetch(row["id"], False, str(exc)[:300])
                        log.warning("%s %s: %s", adapter.store, ref.store_product_id, exc)
        except Blocked as exc:
            blocked, err = True, str(exc)
            log.error("%s blocked us: %s — stopping this store for this cycle", adapter.store, exc)
            break
        except FetchError as exc:  # whole Ajio group failed
            failed += len(rows)
            err = str(exc)
            continue
        for row, snap in pairs:
            n_events += len(db.save_snapshot(row["id"], snap))
            ok += 1
    db.finish_run(run, adapter.http.requests_made - before, ok, failed, blocked, err)
    return {
        "store": adapter.store.value,
        "ok": ok,
        "failed": failed,
        "events": n_events,
        "blocked": blocked,
        "requests": adapter.http.requests_made - before,
        "error": err,
    }


# Seconds between requests per store (default 2s). Raised for stores that rate-limited us.
PACE = {Store.ONITSUKA: 6.0}


def _per_store(fn, db: DB, stores: list[Store] | None, *args) -> list[dict]:
    # One Http per store so a slow store never holds up another's rate limit.
    adapters = {s: ADAPTERS[s](Http(min_interval=PACE.get(s, 2.0))) for s in (stores or list(ADAPTERS))}

    def safe(a: StoreAdapter) -> dict:
        try:
            return fn(db, a, *args)
        except Exception as exc:  # one broken store must not stop the others
            log.exception("%s crashed", a.store)
            return {"store": a.store.value, "crashed": repr(exc)}

    with ThreadPoolExecutor(max_workers=len(adapters)) as pool:
        return list(pool.map(safe, adapters.values()))


def discover(db: DB, stores: list[Store] | None = None, models: list[Model] | None = None) -> list[dict]:
    return _per_store(_discover_store, db, stores, models or MODELS)


def snapshot(
    db: DB,
    stores: list[Store] | None = None,
    models: list[Model] | None = None,
    want_sizes: set[float] | None = None,
) -> list[dict]:
    return _per_store(_snapshot_store, db, stores, models or MODELS, want_sizes)
