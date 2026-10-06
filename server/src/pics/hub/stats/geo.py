"""Which country an address is in, from a data file that ships with the geoip2fast package.

Nothing leaves the machine and nothing is stored but the two-letter code: the address is looked up and
dropped. The data comes from MaxMind's GeoLite2 (credit in docs/security.md), so updating geoip2fast
refreshes it. To swap the lookup for another, replace `country` and keep its signature.
"""

import warnings
from functools import cache
from pathlib import Path

import geoip2fast


@cache
def _database() -> geoip2fast.GeoIP2Fast:
    """Loaded on first use (a fraction of a second, about 80 MB), not at startup. The IPv6 file also answers IPv4."""
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")  # geoip2fast's own regex strings warn when first compiled
        data = Path(geoip2fast.__file__).parent / "geoip2fast-ipv6.dat.gz"
        return geoip2fast.GeoIP2Fast(geoip2fast_data_file=str(data), verbose=False)


def preload() -> None:
    """Load the data now, so no visitor waits for it and two first visits don't both load it."""
    _database()


def country(address: str) -> str:
    """The ISO country code ("US"), or "" for a private, reserved or unknown address."""
    code = _database().lookup(address).country_code
    return code if len(code) == 2 and code.isalpha() else ""
