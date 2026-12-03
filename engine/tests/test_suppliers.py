import httpx

from hwagent import suppliers as s
from hwagent.cache import Cache


def _resp(json):
    return httpx.Response(200, json=json, request=httpx.Request("POST", "http://x"))


def test_mouser_parse_and_cache(monkeypatch):
    monkeypatch.setenv("MOUSER_API_KEY", "k")
    calls = []

    def post(*a, **kw):
        calls.append(1)
        return _resp({"Errors": [], "SearchResults": {"Parts": [{
            "MouserPartNumber": "358-RP2040", "ManufacturerPartNumber": "RP2040", "Manufacturer": "Raspberry Pi",
            "Description": "MCU", "AvailabilityInStock": "1,234",
            "PriceBreaks": [{"Quantity": 1, "Price": "$1.10"}, {"Quantity": 10, "Price": "$1.00"}]}]}})

    monkeypatch.setattr(s.httpx, "post", post)
    c, m = Cache(":memory:"), s.Mouser()
    p = m.search("RP2040", c)[0]
    assert (p.stock, p.price_at(5), p.price_at(10)) == (1234, 1.10, 1.00)
    m.search("RP2040", c)
    assert len(calls) == 1


def test_digikey_parse(monkeypatch):
    monkeypatch.setenv("DIGIKEY_CLIENT_ID", "i")
    monkeypatch.setenv("DIGIKEY_CLIENT_SECRET", "x")

    def post(url, **kw):
        if "oauth2" in url:
            return _resp({"access_token": "t", "expires_in": 600})
        return _resp({"Products": [{"ManufacturerProductNumber": "RP2040", "Manufacturer": {"Name": "RPi"},
                                    "Description": {"ProductDescription": "MCU"}, "QuantityAvailable": 9,
                                    "ProductVariations": [{"DigiKeyProductNumber": "2648-RP2040CT-ND",
                                                           "StandardPricing": [{"BreakQuantity": 1, "UnitPrice": 1.0}]}]}]})

    monkeypatch.setattr(s.httpx, "post", post)
    p = s.DigiKey()._search("RP2040", 1)[0]
    assert (p.sku, p.stock, p.prices) == ("2648-RP2040CT-ND", 9, [(1, 1.0)])


def test_unconfigured_health(monkeypatch):
    monkeypatch.delenv("MOUSER_API_KEY", raising=False)
    assert s.Mouser().health() == (False, "not configured")


def test_jlc_no_results_is_an_empty_list_not_a_crash(monkeypatch):
    """Regression: JLC answers "no results" with componentPageInfo.list = null, which used to raise TypeError."""
    for body in ({"code": 200, "data": {"componentPageInfo": {"total": 0, "list": None}}}, {"code": 200, "data": {"componentPageInfo": None}},
                 {"code": 200, "data": None}):
        monkeypatch.setattr(s.httpx, "post", lambda *a, **kw: _resp(body))
        assert s.JLC()._search("zzz-no-such-part", 3) == []
