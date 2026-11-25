from copy import deepcopy

import pytest

from mcad.ai_monitor import AIResponseError
from mcad.location_research import research_location
from test_ai_monitor import FakeClient, URL_A, response, source


CONTACT = "https://port-operator.example.com/contact"
ADDRESS = "https://address-registry.example.org/records/123"


def draft():
    original_source = {**source(URL_A, "authority"), "openedByVerifier": True}
    return {"title": "Fictional port outage", "summary": "The company reported a port outage.",
        "source_url": URL_A, "verification_status": "needs_review", "status": "pending",
        "proposed_fields": {"victimIdentity": "Fictional Port", "victimCountry": "Netherlands",
            "incidentCountry": "", "impactArea": "", "latitude": None, "longitude": None,
            "referenceUrls": [URL_A], "sources": [{"url": URL_A}]},
        "evidence": {"sources": [original_source], "searchUrls": [URL_A]}}


def result(kind="victim_headquarters", site_url=CONTACT):
    return {"candidates": [{
        "mapLocation": {"kind": kind, "siteSourceUrl": site_url, "coordinateSourceUrl": ADDRESS},
        "headquartersAddress": None,
        "locationName": "1 Example Wharf, Example City", "latitude": 51.25, "longitude": 4.5,
        "sources": [{**source(site_url, "site"), "evidenceRole": "background" if kind == "victim_headquarters" else "incident_evidence"},
            {**source(ADDRESS, "registry"), "evidenceRole": "background"}],
    }]}


def test_headquarters_lookup_saves_point_without_changing_incident_facts():
    original = draft()
    before = deepcopy(original)
    raw = response(result(), (CONTACT, ADDRESS), opened=True)
    client = FakeClient(raw)
    responses = []
    enriched = research_location(client, "model", original, 5, responses.append)

    assert client.requests[0]["max_tool_calls"] == 5
    assert client.requests[0]["text"]["format"]["name"] == "maritime_location"
    assert responses == [raw]
    assert original == before
    assert enriched["verification_status"] == "needs_review"
    assert enriched["source_url"] == URL_A
    fields = enriched["proposed_fields"]
    assert (fields["latitude"], fields["longitude"]) == (51.25, 4.5)
    assert fields["locationPrecision"] == "victim_headquarters"
    assert fields["locationSource"] == ADDRESS
    assert fields["incidentCountry"] == fields["impactArea"] == ""
    assert fields["referenceUrls"] == [URL_A, CONTACT, ADDRESS]
    assert enriched["evidence"]["mapLocation"]["siteSourceUrl"] == CONTACT
    assert enriched["evidence"]["sources"][0] == before["evidence"]["sources"][0]
    assert {item["evidenceRole"] for item in enriched["evidence"]["sources"][1:]} == {"background"}


@pytest.mark.parametrize("fields, budget", [({"victimIdentity": ""}, 5), ({"latitude": 50, "longitude": 4}, 5), ({}, 0)])
def test_skips_unneeded_or_unfunded_lookup(fields, budget):
    original = draft()
    original["proposed_fields"].update(fields)
    client = FakeClient()
    assert research_location(client, "model", original, budget, lambda _: None) is original
    assert client.requests == []


@pytest.mark.parametrize("changes, site_url", [({"locationName": "An identified facility"}, CONTACT), ({}, URL_A)])
def test_headquarters_does_not_override_named_site_or_incident_source(changes, site_url):
    original = draft()
    original["proposed_fields"].update(changes)
    client = FakeClient(response(result(site_url=site_url), (site_url, ADDRESS), opened=True))
    assert research_location(client, "model", original, 5, lambda _: None) is original


def test_real_site_lookup_may_reuse_existing_incident_source():
    original = draft()
    client = FakeClient(response(result("incident_site", URL_A), (URL_A, ADDRESS), opened=True))
    enriched = research_location(client, "model", original, 5, lambda _: None)
    assert enriched["proposed_fields"]["locationPrecision"] == "source_provided"
    assert enriched["proposed_fields"]["referenceUrls"] == [URL_A, ADDRESS]
    assert enriched["evidence"]["sources"][0] == original["evidence"]["sources"][0]


@pytest.mark.parametrize("has_matching_address", [True, False])
def test_registry_requires_public_headquarters_address_in_opened_evidence(monkeypatch, has_matching_address):
    original = draft()
    checked = result()
    row = checked["candidates"][0]
    row.update(locationName="Example Wharf 12, 1234 Exampleby", latitude=None, longitude=None,
        headquartersAddress={"street": "Example Wharf 12", "postcode": "1234",
            "municipality": "Exampleby", "countryCode": "NO"})
    row["mapLocation"]["coordinateSourceUrl"] = None
    row["sources"] = [{**source(CONTACT, "company"), "evidenceRole": "background", "isPrimary": True,
        "snippet": "Official headquarters: Example Wharf 12, "
                   f"{'1234' if has_matching_address else '4321'} Exampleby, Norway."}]
    looked_up = []

    def lookup(*address):
        looked_up.append(address)
        return {"latitude": 60.1, "longitude": 5.25, "url": ADDRESS,
            "snippet": "Exact address point from the public registry."}

    monkeypatch.setattr("mcad.address_registry.lookup_norwegian_address", lookup)
    enriched = research_location(FakeClient(response(checked, (CONTACT,), opened=True)), "model",
        original, 5, lambda _: None)
    if has_matching_address:
        assert looked_up == [("Example Wharf 12", "1234", "Exampleby")]
        assert enriched["proposed_fields"]["locationSource"] == ADDRESS
        assert enriched["evidence"]["sources"][-1]["evidenceRole"] == "background"
    else:
        assert looked_up == []
        assert enriched is original


@pytest.mark.parametrize("opened, budget", [(False, 5), (True, 2)])
def test_location_lookup_reports_usage_before_rejecting_unopened_or_excess_actions(opened, budget):
    raw = response(result(), (CONTACT, ADDRESS), opened=opened)
    recorded = []
    with pytest.raises(AIResponseError):
        research_location(FakeClient(raw), "model", draft(), budget, recorded.append)
    assert recorded == [raw]
