from __future__ import annotations

import logging
from abc import ABC, abstractmethod
from dataclasses import dataclass

from ..http import Http
from ..models import Delivery, ListingSnapshot, SearchHit, Store

log = logging.getLogger(__name__)


@dataclass(slots=True)
class ListingRef:
    """What the runner knows about a listing it wants refreshed."""

    store_product_id: str
    url: str
    title: str = ""


class StoreAdapter(ABC):
    store: Store

    def __init__(self, http: Http) -> None:
        self.http = http

    @abstractmethod
    def search(self, query: str) -> list[SearchHit]:
        """Product cards for a free-text query (used by discovery)."""

    @abstractmethod
    def fetch(self, ref: ListingRef, want_sizes: set[float] | None = None) -> ListingSnapshot:
        """Per-size price/stock/seller for one listing.

        `want_sizes`: UK sizes someone actually tracks. Stores where each size is a
        separate page (Flipkart) fetch those extra pages to get exact prices.
        """

    def check_pincode(
        self, ref: ListingRef, pincode: str, variant_id: str | None = None, size_uk: float | None = None
    ) -> Delivery:
        """Delivery to `pincode` for this listing (and size, via `variant_id` = SizeOffer.variant_id).

        Default: unknown. Stores override this with the same check their own product
        page runs when a shopper types a pincode.
        """
        return Delivery(pincode=pincode, serviceable=None)

    def fetch_group(
        self, query: str, refs: list[ListingRef], want_sizes: set[float] | None = None
    ) -> list[ListingSnapshot]:
        """Refresh several listings of the same model. Default: one fetch each.
        Stores that can only see stock through search (Ajio) override this."""
        out = []
        for ref in refs:
            out.append(self.fetch(ref, want_sizes))
        return out
