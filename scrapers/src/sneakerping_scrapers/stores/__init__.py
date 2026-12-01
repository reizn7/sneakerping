from ..http import Http
from ..models import Store
from .ajio import Ajio
from .amazon import Amazon
from .asics import Asics
from .base import ListingRef, StoreAdapter
from .converse import Converse
from .crepdog import Crepdog
from .culturecircle import CultureCircle
from .flipkart import Flipkart
from .hustleculture import HustleCulture
from .limitededt import LimitedEdt
from .mainstreet import Mainstreet
from .myntra import Myntra
from .nike import Nike
from .nykaa import Nykaa
from .onitsuka import Onitsuka
from .superkicks import Superkicks
from .tatacliq import TataCliq
from .vegnonveg import VegNonVeg

ADAPTERS: dict[Store, type[StoreAdapter]] = {
    Store.MYNTRA: Myntra,
    Store.AJIO: Ajio,
    Store.FLIPKART: Flipkart,
    Store.NYKAA: Nykaa,
    Store.SUPERKICKS: Superkicks,
    Store.VEGNONVEG: VegNonVeg,
    Store.ASICS: Asics,
    Store.AMAZON: Amazon,
    Store.TATACLIQ: TataCliq,
    Store.NIKE: Nike,
    Store.ONITSUKA: Onitsuka,
    Store.CONVERSE: Converse,
    Store.LIMITEDEDT: LimitedEdt,
    Store.CREPDOG: Crepdog,
    Store.HUSTLECULTURE: HustleCulture,
    Store.MAINSTREET: Mainstreet,
    Store.CULTURECIRCLE: CultureCircle,
}


def make_adapters(http: Http | None = None) -> dict[Store, StoreAdapter]:
    http = http or Http()
    return {s: cls(http) for s, cls in ADAPTERS.items()}


__all__ = ["ADAPTERS", "ListingRef", "StoreAdapter", "make_adapters"]
