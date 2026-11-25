"""Look up a map point without changing a verified report's incident assessment."""

import json

from .editorial import _reference_key
from .service import normalize_payload


def research_location(client, model, proposal, max_calls, on_response):
    """Research one existing proposal inside the caller's verification budget.

    The caller owns its paid run, usage accounting, and handling of provider
    errors. Map references do not change incident facts or corroboration.
    """
    from .ai_monitor import (
        AIResponseError, FIELD_TYPES, MAP_LOCATION_SCHEMA, SOURCE_SCHEMA,
        _object, _public_url, _record_map_location, _request, _response_result, _trace_url_key,
    )

    fields = proposal["proposed_fields"]
    victim = (fields.get("victimIdentity") or "").strip()
    if (max_calls < 1 or not (victim or fields.get("locationName"))
            or any(fields.get(key) is not None for key in ("latitude", "longitude"))):
        return proposal
    evidence = proposal.get("evidence") or {}
    old_sources = evidence.get("sources") or []
    row_schema = _object({
        "locationName": FIELD_TYPES["location_name"],
        "latitude": FIELD_TYPES["latitude"],
        "longitude": FIELD_TYPES["longitude"],
        "mapLocation": MAP_LOCATION_SCHEMA,
        "headquartersAddress": {**_object({name: {"type": "string"} for name in
            ("street", "postcode", "municipality", "countryCode")}), "type": ["object", "null"]},
        "sources": {"type": "array", "maxItems": 2, "items": SOURCE_SCHEMA},
    })
    schema = _object({"candidates": {"type": "array", "maxItems": 1, "items": row_schema}})
    prompt = json.dumps({
        "task": (
            "Research a map point for this incident only. First see whether public reporting names an affected "
            "site, vessel location or incident area. For an incident_site point, OPEN a source identifying that "
            "site in the incident and OPEN a source providing its matching coordinates. If no incident site is "
            "known and the victim is a company or organisation, find and OPEN its own official headquarters "
            "contact page before researching coordinates, even when the search snippet contains the address. "
            "OPEN a public geographic or address record for that same address. Search for "
            "the exact street address and municipality, including the national public address register. "
            "If the register documents a public lookup API, open the matching address query URL and verify "
            "the point in its returned record. Return a victim_headquarters reference with the complete "
            "address and headquartersAddress (street with house number, postcode, municipality, two-letter "
            "countryCode). If the official page confirms the full headquarters address but coordinates cannot "
            "be verified, still return that address and the opened official page with null latitude, longitude "
            "and coordinateSourceUrl. Include the exact street address, postcode and municipality in that "
            "page's snippet for address registry matching. Set headquartersAddress to null for an incident site. "
            "Use coordinateSourceUrl for the page "
            "where both coordinates are actually stated. Do not invent coordinates, use city centroids, or "
            "infer the incident location from a press dateline, office photo or general geography. Only use "
            "public organisation premises, never a private address. Headquarters sources have evidenceRole "
            "background; an incident-site source identifying the affected location has evidenceRole "
            "incident_evidence. Return only opened sources cited in mapLocation with concrete excerpts and "
            "the fact that each source supports. Return an empty candidates array if neither an incident "
            "location nor a full public headquarters address can be verified."
        ),
        "incident": {
            "title": proposal["title"][:400],
            "summary": (proposal.get("summary") or "")[:1600],
            "victim": victim[:300],
            "victimCountry": fields.get("victimCountry"),
            "victimType": fields.get("victimType"),
            "reportedIncidentLocation": fields.get("locationName"),
            "incidentCountry": fields.get("incidentCountry"),
            "eventDate": evidence.get("eventDate"),
            "firstReportedAt": evidence.get("firstReportedAt"),
            "incidentSourceUrls": [row["url"] for row in old_sources
                if row.get("evidenceRole") == "incident_evidence" and row.get("openedByVerifier")][:4],
        },
    }, ensure_ascii=False)
    response = client.create_response(_request(model, prompt, schema, "maritime_location", max_calls, 4500))
    on_response(response)
    result, _, completed_calls, opened = _response_result(response, schema)
    if completed_calls > max_calls:
        raise AIResponseError("The location stage exceeded its configured tool limit.")
    if not result["candidates"]:
        return proposal

    row = result["candidates"][0]
    if not row["mapLocation"]:
        return proposal
    location = {**row["mapLocation"]}
    source_keys = ("siteSourceUrl", "coordinateSourceUrl")
    opened_by_key = {_trace_url_key(url): url for url in sorted(opened)}
    for key in source_keys:
        if location[key] is not None:
            url = _public_url(location[key])
            location[key] = url if url in opened else opened_by_key.get(_trace_url_key(url), url)
    source_urls = {location[key] for key in source_keys if location[key]}
    headquarters = location["kind"] == "victim_headquarters"
    old_by_key = {_reference_key(source["url"]): source for source in old_sources}
    existing_location_sources = [old_by_key[key] for url in source_urls
        if (key := _reference_key(url)) in old_by_key]
    if headquarters and (fields.get("locationName") or any(
            source.get("evidenceRole") != "background" for source in existing_location_sources)):
        return proposal
    previous_site = old_by_key.get(_reference_key(location["siteSourceUrl"]))
    if not headquarters and previous_site and previous_site.get("evidenceRole") != "incident_evidence":
        return proposal
    map_sources = []
    used_urls = set()
    for source in row["sources"]:
        url = _public_url(source["url"])
        url = url if url in opened else opened_by_key.get(_trace_url_key(url), url)
        if url in used_urls or url not in opened or url not in source_urls or len(source["snippet"].strip()) < 20:
            raise AIResponseError("A location citation was not opened or lacks evidence.")
        used_urls.add(url)
        map_sources.append({**source, "url": url, "openedByVerifier": True})

    latitude, longitude = row["latitude"], row["longitude"]
    address = row["headquartersAddress"]
    if headquarters and not location["coordinateSourceUrl"] and address and address["countryCode"].upper() == "NO":
        official = next((source for source in map_sources if source["url"] == location["siteSourceUrl"]
            and source["isPrimary"] and source["evidenceRole"] == "background" and source["supports"]
            and not source["contradicts"]), None)
        parts = (address["street"], address["postcode"], address["municipality"])
        if official and all(part.strip() and " ".join(part.casefold().split()) in
                " ".join(official["snippet"].casefold().split()) for part in parts):
            from .address_registry import lookup_norwegian_address

            point = lookup_norwegian_address(*parts)
            if point:
                latitude, longitude = point["latitude"], point["longitude"]
                location["coordinateSourceUrl"] = point["url"]
                source_urls.add(point["url"])
                map_sources.append({"url": point["url"], "title": "Official address record",
                    "publisher": "Kartverket", "independenceGroup": "Kartverket", "isPrimary": True,
                    "publishedAt": None, "snippet": point["snippet"], "evidenceRole": "background",
                    "openedByVerifier": True, "supports": ["Exact public headquarters address coordinates."],
                    "contradicts": []})

    # Validate the pair before copying the map fields. The existing helper also
    # checks which sources establish an address or an affected site.
    point = normalize_payload({"title": proposal["title"], "locationName": row["locationName"],
        "latitude": latitude, "longitude": longitude})
    recorded = _record_map_location(point, location, map_sources, [])
    if not recorded or point["latitude"] is None:
        return proposal

    new_fields = {**fields, "locationName": point["location_name"], "latitude": point["latitude"],
        "longitude": point["longitude"], "locationPrecision": point["location_precision"],
        "locationSource": point["location_source"]}
    refs = list(fields.get("referenceUrls") or [])
    ref_keys = {_reference_key(url) for url in refs}
    public_sources = list(fields.get("sources") or [])
    saved_map_sources = []
    for source in map_sources:
        key = _reference_key(source["url"])
        if key not in ref_keys:
            refs.append(source["url"])
            public_sources.append({"url": source["url"], "short_name": source["title"], "raw_text": source["snippet"]})
            ref_keys.add(key)
        if key not in old_by_key:
            # A location-only lookup cannot supply an additional origin for an
            # incident assertion. It may reference an existing incident source.
            saved_map_sources.append({**source, "evidenceRole": "background"})
    new_fields.update(referenceUrls=refs, sources=public_sources)
    refreshed_background = {_reference_key(source["url"]): source for source in map_sources}
    retained = [refreshed_background.get(_reference_key(source["url"]), source)
        if source["evidenceRole"] == "background" else source for source in old_sources]
    enriched = {**evidence, "mapLocation": recorded, "sources": [*retained, *saved_map_sources],
        "searchUrls": sorted(set(evidence.get("searchUrls") or []) | source_urls)}
    return {**proposal, "proposed_fields": new_fields, "evidence": enriched}
