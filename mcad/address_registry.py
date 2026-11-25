"""Resolve an exact public Norwegian address in the Kartverket address register."""

import json
import math
import re
import time
import unicodedata
from urllib.parse import quote, urlencode

import requests


# API specification: https://api.kartverket.no/adresser/v1
_NORWEGIAN_ADDRESS_SEARCH = "https://api.kartverket.no/adresser/v1/sok"
_MAX_RESULTS = 10
_MAX_RESPONSE_BYTES = 48 * 1024


def _normalized(value):
    return " ".join(unicodedata.normalize("NFKC", value).casefold().split()) if isinstance(value, str) else ""


def _short_name(value, maximum):
    if not isinstance(value, str) or len(value) > maximum or any(unicodedata.category(char) == "Cc" for char in value):
        return ""
    return " ".join(value.split())


def _valid_coordinate(value, limit):
    return type(value) in (int, float) and -limit <= value <= limit and math.isfinite(value)


def lookup_norwegian_address(street, postcode, municipality):
    """Return one representative address point, or None without precise evidence."""
    street = _short_name(street, 140)
    municipality = _short_name(municipality, 80)
    if not street or not municipality or not isinstance(postcode, str) or not re.fullmatch(r"[0-9]{4}", postcode):
        return None
    query = urlencode({"adressetekst": street, "postnummer": postcode, "treffPerSide": _MAX_RESULTS}, quote_via=quote)
    url = f"{_NORWEGIAN_ADDRESS_SEARCH}?{query}"
    deadline = time.monotonic() + 10
    try:
        with requests.get(url, stream=True, allow_redirects=False, timeout=(3, 5)) as response:
            if response.status_code != 200:
                return None
            body = bytearray()
            for chunk in response.iter_content(chunk_size=4096):
                if len(body) + len(chunk) > _MAX_RESPONSE_BYTES or time.monotonic() > deadline:
                    return None
                body.extend(chunk)
        data = json.loads(body)
    except (requests.RequestException, ValueError, UnicodeError):
        return None
    if not isinstance(data, dict):
        return None
    addresses, metadata = data.get("adresser"), data.get("metadata")
    if not isinstance(addresses, list) or not isinstance(metadata, dict) or len(addresses) > _MAX_RESULTS:
        return None
    if metadata.get("totaltAntallTreff") != len(addresses):
        return None  # A later page could contain another exact match.
    normalized_street, normalized_municipality = _normalized(street), _normalized(municipality)
    matches = [address for address in addresses if isinstance(address, dict)
        and _normalized(address.get("adressetekst")) == normalized_street
        and address.get("postnummer") == postcode
        and any(_normalized(address.get(field)) == normalized_municipality for field in ("poststed", "kommunenavn"))]
    if len(matches) != 1:
        return None
    address = matches[0]
    point = address.get("representasjonspunkt")
    if not isinstance(point, dict) or point.get("epsg") != "EPSG:4258":
        return None
    latitude, longitude = point.get("lat"), point.get("lon")
    if not _valid_coordinate(latitude, 90) or not _valid_coordinate(longitude, 180):
        return None
    return {"latitude": latitude, "longitude": longitude, "url": url,
        "snippet": f"Kartverket address point: {street}, {postcode} {municipality}. "
                   f"Latitude {latitude}, longitude {longitude} (EPSG:4258)."}
