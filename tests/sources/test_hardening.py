"""Safety checks that apply to every connector."""
from decimal import Decimal

import pytest

from ceeledger_sources.connectors.binance import BinanceConnector as Binance
from ceeledger_sources.core.errors import ParseError
from ceeledger_sources.core.parse import strict_decimal


def test_base_url_host_is_pinned():
    Binance({"api_key": "k", "api_secret": "s"}, base_url="https://api.binance.com/")
    for bad in ("https://evil.example.com", "http://api.binance.com", "https://api.binance.com.evil.io"):
        with pytest.raises(ValueError):
            Binance({"api_key": "k", "api_secret": "s"}, base_url=bad)


def test_strict_decimal_distinguishes_missing_from_corrupt():
    assert strict_decimal(None) is None and strict_decimal("") is None
    assert strict_decimal(" 1.50 ") == Decimal("1.50")
    for bad in ("abc", "NaN", "Infinity", "1,5x"):
        with pytest.raises(ParseError):
            strict_decimal(bad)


def test_transport_does_not_follow_redirects():
    import inspect
    from ceeledger_sources.core.http import RequestsTransport
    assert "allow_redirects=False" in inspect.getsource(RequestsTransport.send)
