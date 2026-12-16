from itertools import permutations

from mcad.ai_monitor import _merge_leads, _prioritize_update, _prompt_lead


DISCLOSURE = "https://operator.example.org/document?id=36152"
ADVISORY = "https://carrier.example.net/terminal-advisory"
NEWS_REPORT = "https://news.example.net/force-majeure"
FOLLOWUP = "https://operator.example.org/document?id=36220"


def lead(title, urls, *, event="2026-12-04", first_report="2026-12-05", summary="", development=None):
    return {"title": title, "summary": summary, "sourceUrls": list(urls), "eventDate": event,
        "firstReportedAt": first_report, "development": development}


def development(date, summary):
    return {"kind": "material_update", "reportedAt": date, "summary": summary}


def test_early_update_slot_preserves_oldest_and_matching_retry_fingerprints():
    update = development("2026-12-06", "The affected terminal resumed operations.")
    queue = [
        lead("First", [ADVISORY]),
        lead("Same publisher", [DISCLOSURE, FOLLOWUP], development=update),
        lead("New report", [ADVISORY, NEWS_REPORT]),
        lead("Port update", [NEWS_REPORT, DISCLOSURE], development=update),
        lead("Other update", [ADVISORY, NEWS_REPORT], development=update),
    ]
    fingerprints = [item["title"] for item in queue]
    _prioritize_update(queue, fingerprints)
    assert fingerprints == ["First", "Port update", "Same publisher", "New report", "Other update"]
    assert fingerprints == [item["title"] for item in queue]
    queue[-1]["developmentEvidence"] = [
        update, development("2026-12-05", "The affected terminal closed."),
    ]
    _prioritize_update(queue, fingerprints)
    assert fingerprints[:3] == ["First", "Other update", "Port update"]
    assert fingerprints == [item["title"] for item in queue]


def test_aliased_port_reports_retain_distinct_developments_and_grounded_urls():
    summary = "The operator confirmed the breach on December 4. Durban Gateway Terminal was unaffected."
    original = lead("Transnet Port Terminals confirms malware detection and server quarantine", [DISCLOSURE], summary=summary)
    advisory = lead("Transnet malware incident: advisory reports suspension of container processing",
        [DISCLOSURE + "&utm_campaign=alerts", ADVISORY], summary=summary,
        development=development("2026-12-05", "Truck access was restricted during the suspension."))
    declaration = lead("Transnet declares force majeure as cyber incident affects five container terminals",
        [NEWS_REPORT, DISCLOSURE], summary=summary,
        development=development("2026-12-06T12:08:00Z", "The operator declared force majeure."))
    statement = lead("Transnet's new statement identifies NAVIS isolation and confirms five-terminal disruption",
        [FOLLOWUP, NEWS_REPORT], summary=summary,
        development=development("2026-12-06", "The operator reported NAVIS isolation."))

    for discovered in permutations([original, advisory, declaration, statement]):
        assert len(merged := _merge_leads(discovered)) == 1
        incident = merged[0]
        assert incident["title"] == original["title"]
        assert incident["eventDate"] == "2026-12-04"
        assert incident["firstReportedAt"] == "2026-12-05"
        assert incident["includesInitialReport"] is True
        assert incident["development"] == declaration["development"]
        assert set(incident["sourceUrls"]) == {DISCLOSURE, ADVISORY, NEWS_REPORT, FOLLOWUP}
        assert incident["developmentEvidence"] == [
            {**declaration["development"], "sourceUrls": [NEWS_REPORT, DISCLOSURE]},
            {**statement["development"], "sourceUrls": [FOLLOWUP, NEWS_REPORT]},
            {**advisory["development"], "sourceUrls": [DISCLOSURE + "&utm_campaign=alerts", ADVISORY]},
        ]
        assert _merge_leads([incident, declaration]) == [incident]


def test_shared_digest_cannot_coalesce_unrelated_organisations_or_new_episodes():
    digest = "https://tracker.example.net/live"
    first = lead("Northern Ferry confirms cyber incident", [digest],
        summary="Maintenance affected Northern Ferry customers at the local port.")
    unrelated = lead("Eastern Logistics confirms cyber incident", [digest],
        summary="Maintenance affected Eastern Logistics customers at the local port.")
    new_episode = lead(first["title"], [digest], event="2026-12-06", first_report="2026-12-06",
        summary=first["summary"])
    assert _merge_leads([first, unrelated, new_episode]) == [first, unrelated, new_episode]


def test_same_event_date_with_unshared_articles_stays_eligible_for_verification():
    initial = lead("Northern Ferry confirms cyber incident", [DISCLOSURE])
    update = lead(initial["title"], [FOLLOWUP],
        development=development("2026-12-06", "The ferry reservation service recovered."))
    assert _merge_leads([initial, update]) == [initial, update]


def test_merged_queue_keeps_citations_beyond_the_prompt_limit():
    urls = [f"https://news.example.org/{index}" for index in range(24)]
    rows = [lead("Oakpier incident", [DISCLOSURE, *urls[i:i+8]]) for i in range(0, 24, 8)]
    merged, = _merge_leads(rows)
    assert len(_prompt_lead(merged)["sourceUrls"]) == 10
    assert len(_prompt_lead(merged, verification=True)["sourceUrls"]) == 20
    assert merged["sourceUrls"] == [DISCLOSURE, *urls]
    assert _merge_leads([merged, *rows]) == [merged]
