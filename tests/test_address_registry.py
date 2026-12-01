import json
from unittest.mock import MagicMock
from urllib.parse import parse_qs, urlparse

import pytest
import requests

from mcad.address_registry import lookup_norwegian_address


def address(**updates):
    return {"adressetekst": "Forusbeen 50", "postnummer": "4035", "poststed": "STAVANGER",
        "kommunenavn": "STAVANGER", "representasjonspunkt": {"lat": 58.89281590114451,
            "lon": 5.719110645965184, "epsg": "EPSG:4258"}, **updates}


def registry(monkeypatch, addresses, *, total=None, status=200):
    response = MagicMock(status_code=status)
    response.__enter__.return_value = response
    response.iter_content.return_value = iter([json.dumps({"adresser": addresses,
        "metadata": {"totaltAntallTreff": len(addresses) if total is None else total}}).encode()])
    get = MagicMock(return_value=response)
    monkeypatch.setattr("mcad.address_registry.requests.get", get)
    return get, response


def test_fixed_endpoint_returns_exact_address_point(monkeypatch):
    get, _ = registry(monkeypatch, [address(adressetekst="FORUSBEEN  50"), address(adressetekst="Forusbeen 50A")])
    point = lookup_norwegian_address(" Forusbeen 50 ", "4035", "Stavanger")
    assert (point["latitude"], point["longitude"]) == (58.89281590114451, 5.719110645965184)
    assert "EPSG:4258" in point["snippet"]
    parsed = urlparse(point["url"])
    assert (parsed.scheme, parsed.netloc, parsed.path) == ("https", "api.kartverket.no", "/adresser/v1/sok")
    assert parse_qs(parsed.query) == {"adressetekst": ["Forusbeen 50"], "postnummer": ["4035"], "treffPerSide": ["10"]}
    get.assert_called_once_with(point["url"], stream=True, allow_redirects=False, timeout=(3, 5))


@pytest.mark.parametrize("addresses, total", [
    ([address(adressetekst="Forusbeen 50A")], 1),
    ([address(postnummer="4036")], 1),
    ([address(poststed="BERGEN", kommunenavn="BERGEN")], 1),
    ([address(), address()], 2),
    ([address()], 2),
    ([address(representasjonspunkt={"lat": 58.8, "lon": 5.7, "epsg": "EPSG:4326"})], 1),
    ([address(representasjonspunkt={"lat": 108, "lon": 5.7, "epsg": "EPSG:4258"})], 1),
    ([address(representasjonspunkt={"lat": 58.8, "lon": True, "epsg": "EPSG:4258"})], 1),
])
def test_no_point_without_a_unique_exact_address_and_valid_coordinates(monkeypatch, addresses, total):
    registry(monkeypatch, addresses, total=total)
    assert lookup_norwegian_address("Forusbeen 50", "4035", "Stavanger") is None


def test_payload_accepts_postal_locality_or_municipality(monkeypatch):
    registry(monkeypatch, [address(poststed="FORUS")])
    assert lookup_norwegian_address("Forusbeen 50", "4035", "Stavanger")


@pytest.mark.parametrize("issue", ["oversized", "bad_json", "redirect", "timeout"])
def test_network_and_body_limits_leave_no_marker(monkeypatch, issue):
    get, response = registry(monkeypatch, [address()], status=302 if issue == "redirect" else 200)
    if issue == "oversized":
        response.iter_content.return_value = iter([b"x" * 50000])
    elif issue == "bad_json":
        response.iter_content.return_value = iter([b"invalid"])
    elif issue == "timeout":
        get.side_effect = requests.Timeout
    assert lookup_norwegian_address("Forusbeen 50", "4035", "Stavanger") is None


def test_invalid_query_parameters_are_not_sent(monkeypatch):
    get, _ = registry(monkeypatch, [])
    assert lookup_norwegian_address("Forusbeen 50", "4035&side=7", "Stavanger") is None
    assert lookup_norwegian_address("Forusbeen 50\n", "4035", "Stavanger") is None
    assert lookup_norwegian_address("", "4035", "Stavanger") is None
    get.assert_not_called()
