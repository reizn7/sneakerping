"""One poller pass: fetch every active listing, record snapshots and changes."""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from urllib.parse import urlsplit

from sneakerping.config import Config, Listing
from sneakerping.fetchers import manual, shopify, vegnonveg
from sneakerping.fetchers.base import FetchResult, PoliteClient
from sneakerping.snapshots import RecordOutcome, SizeChange, record_fetch
from sneakerping.store import Store

log = logging.getLogger(__name__)
IST = timezone(timedelta(hours=5, minutes=30))


@dataclass
class ListingReport:
    listing: Listing
    result: FetchResult | None  # None: skipped (method not handled by the poller)
    outcome: RecordOutcome | None
    note: str = ""


@dataclass
class RunReport:
    listings: list[ListingReport] = field(default_factory=list)

    @property
    def changes(self) -> list[SizeChange]:
        return [c for r in self.listings if r.outcome for c in r.outcome.changes]

    @property
    def admin_alerts(self) -> list[ListingReport]:
        return [r for r in self.listings if r.outcome and r.outcome.should_alert_admin]


# `direct` fetchers, by host. Only stores whose pages answer a plain, honest request
# (see docs/store-spike.md).
DIRECT_FETCHERS = {
    "www.vegnonveg.com": vegnonveg.fetch,
}


def fetch_listing(cfg: Config, client: PoliteClient, listing: Listing) -> FetchResult | None:
    sku = cfg.skus[listing.sku_id]
    match listing.fetch_method:
        case "shopify_js":
            return shopify.fetch(client, listing.url, sku.brand, listing.size_system)
        case "manual":
            return manual.fetch(cfg, listing.listing_id)
        case "distill":
            return None  # arrives via POST /ingest/distill
        case "direct":
            fetcher = DIRECT_FETCHERS.get(urlsplit(listing.url).netloc)
            if fetcher is None:
                return FetchResult.failure(f"no direct fetcher for {urlsplit(listing.url).netloc}")
            return fetcher(client, listing.url, sku.brand, listing.size_system)
    return None


def run_once(cfg: Config, store: Store, client: PoliteClient, now: datetime | None = None) -> RunReport:
    report = RunReport()
    for listing in cfg.active_listings():
        result = fetch_listing(cfg, client, listing)
        if result is None:
            report.listings.append(ListingReport(listing, None, None, f"skipped ({listing.fetch_method})"))
            continue
        outcome = record_fetch(store, listing.listing_id, result, now or datetime.now(IST))
        if not result.ok:
            log.warning("%s failed (%d in a row): %s", listing.listing_id, outcome.consecutive_failures,
                        result.error)
        report.listings.append(ListingReport(listing, result, outcome))
    return report
