"""Store fetchers. Each returns a FetchResult; a failed or suspicious read is never "sold out"."""

from .base import FetchResult, SizeInfo

__all__ = ["FetchResult", "SizeInfo"]
