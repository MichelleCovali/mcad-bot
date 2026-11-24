import pytest

from mcad.db import get_session_factory, make_engine
from mcad.migrations import migrate
from mcad.models import Incident
from mcad.service import incident_dict, normalize_payload, update_incident, upsert_incident


HEADQUARTERS = {
    "title": "Incident with a headquarters reference",
    "victimCountry": "Norway",
    "locationPrecision": "victim_headquarters",
    "locationName": "Main Office, Example Road 1, Stavanger, Norway",
    "latitude": 58.95,
    "longitude": 5.70,
    "locationSource": "https://example.org/public-address",
}


@pytest.fixture
def session():
    engine = make_engine("sqlite+pysqlite:///:memory:")
    try:
        migrate(engine)
        with get_session_factory(engine).begin() as session:
            yield session
    finally:
        engine.dispose()


@pytest.mark.parametrize(("changes", "message"), [
    ({"latitude": None, "longitude": None}, "requires latitude and longitude"),
    ({"latitude": 91}, "latitude is outside"),
    ({"locationName": "  "}, "requires a headquarters address"),
    ({"locationSource": ""}, "requires an HTTP"),
    ({"locationSource": "file:///tmp/address.html"}, "requires an HTTP"),
    ({"locationSource": "https://owner:password@example.org/office"}, "requires an HTTP"),
])
def test_headquarters_reference_requires_a_sourced_address_point(changes, message):
    with pytest.raises(ValueError, match=message):
        normalize_payload({**HEADQUARTERS, **changes})


def test_headquarters_cannot_be_relabelled_as_incident_site_without_confirming_both_coordinates():
    incident = Incident(**normalize_payload(HEADQUARTERS))
    assert normalize_payload({"summary": "Response details updated."}, existing=incident) == {
        "summary": "Response details updated."
    }
    with pytest.raises(ValueError, match="Replace or clear both headquarters coordinates"):
        normalize_payload({"locationPrecision": "exact"}, existing=incident)
    with pytest.raises(ValueError, match="must be supplied together"):
        normalize_payload({"locationPrecision": "exact", "latitude": 60}, existing=incident)


@pytest.mark.parametrize("precision, location_name, country, latitude, longitude, source", [
    ("unknown", "", "", None, None, ""),
    ("exact", "Verified facility", "Denmark", 55.67, 12.56, "https://example.net/incident-facility"),
])
def test_headquarters_reference_can_be_cleared_or_replaced_after_review(
    session, precision, location_name, country, latitude, longitude, source,
):
    incident, _ = upsert_incident(session, HEADQUARTERS)
    marker = incident_dict(incident)
    assert marker["locationPrecision"] == "victim_headquarters"
    assert marker["locationSource"] == HEADQUARTERS["locationSource"]
    assert marker["victimCountry"] == "Norway"
    assert marker["incidentCountry"] == ""
    changes = {"locationPrecision": precision, "latitude": latitude, "longitude": longitude}
    if precision == "exact":
        changes.update(locationName=location_name, incidentCountry=country, locationSource=source)
    update_incident(session, incident, changes)
    verified = incident_dict(incident)
    assert verified["locationPrecision"] == precision
    assert verified["locationName"] == location_name
    assert verified["locationSource"] == source
    assert (verified["latitude"], verified["longitude"]) == (latitude, longitude)
    assert verified["incidentCountry"] == country
