"""Background and relayed criminal claims cannot corroborate a cyber incident."""
from copy import deepcopy

import pytest
from fastapi import HTTPException

from mcad.ai_monitor import _proposals, _response_result, VERIFICATION_SCHEMA
from mcad.editorial import _require_sources, candidate_review_metadata
from mcad.models import Candidate, utcnow
from test_ai_monitor import URL_A, URL_B, response, verification


def draft(payload=None, *, strict_window=False):
    payload = payload or verification()
    urls = {source["url"] for row in payload["candidates"] for source in row["sources"]}
    proposal = _proposals(payload, urls, urls, "synthetic-run", utcnow(), 48, strict_window=strict_window)[0]
    return Candidate(**proposal)


@pytest.mark.parametrize("strict_window", [False, True])
def test_attacker_claim_and_company_profile_are_not_two_incident_origins(strict_window):
    payload = verification()
    claim, profile = payload["candidates"][0]["sources"]
    claim.update(evidenceRole="attacker_claim", independenceGroup="one-attacker-claim",
        supports=["An attacker named the company in a victim claim."])
    profile.update(evidenceRole="background", independenceGroup="company-profile",
        supports=["The company provides services to maritime operators."])
    candidate = draft(payload, strict_window=strict_window)
    assert candidate.verification_status == "needs_review"
    assert candidate_review_metadata(candidate)["independentSourceCount"] == 0
    assert candidate_review_metadata(candidate)["telegramApprovalEligible"] is False
    assert [source["evidenceRole"] for source in candidate.evidence["sources"]] == ["attacker_claim", "background"]
    assert any("company-profile" in item for item in candidate.evidence["uncertainties"])
    with pytest.raises(HTTPException, match="two independent sources"):
        _require_sources([URL_A, URL_B], True, candidate)


@pytest.mark.parametrize("role", ["attacker_claim", "background"])
def test_one_incident_source_plus_context_is_still_one_source(role):
    payload = verification()
    payload["candidates"][0]["sources"][1]["evidenceRole"] = role
    candidate = draft(payload)
    assert candidate.verification_status == "needs_review"
    assert candidate_review_metadata(candidate)["independentSourceCount"] == 1
    assert candidate_review_metadata(candidate)["telegramApprovalEligible"] is False


def test_two_independent_incident_sources_keep_the_genuine_acceptance_path():
    candidate = draft()
    assert candidate.verification_status == "supported"
    assert candidate.evidence["sourceRoleVersion"] == 1
    assert candidate_review_metadata(candidate)["independentSourceCount"] == 2
    assert candidate_review_metadata(candidate)["telegramApprovalEligible"] is True
    _require_sources([URL_A, URL_B], True, candidate)


def test_two_typed_sources_relaying_the_same_origin_still_count_once():
    payload = verification()
    payload["candidates"][0]["sources"][1]["independenceGroup"] = "authority"
    candidate = draft(payload)
    assert candidate.verification_status == "needs_review"
    assert candidate_review_metadata(candidate)["independentSourceCount"] == 1


@pytest.mark.parametrize("reverse", [False, True])
def test_canonical_alias_with_nonincident_role_fails_closed_in_any_order(reverse):
    payload = verification()
    sources = payload["candidates"][0]["sources"]
    alias = {**deepcopy(sources[1]), "url": "http://www.independent-report.example.net/incident?utm_source=profile",
        "evidenceRole": "background", "supports": ["The operator serves the maritime industry."]}
    sources.insert(0 if reverse else len(sources), alias)
    candidate = draft(payload)
    assert candidate.verification_status == "needs_review"
    assert candidate_review_metadata(candidate)["independentSourceCount"] == 1
    assert candidate_review_metadata(candidate)["telegramApprovalEligible"] is False


def test_missing_roles_cannot_satisfy_new_verifier_schema():
    payload = verification()
    payload["candidates"][0]["sources"][1].pop("evidenceRole")
    with pytest.raises(ValueError, match="missing fields"):
        _response_result(response(payload, opened=True), VERIFICATION_SCHEMA)


def test_legacy_ai_sources_require_web_review_instead_of_one_click_telegram_confirmation():
    candidate = draft()
    candidate.evidence.pop("sourceRoleVersion")
    for source in candidate.evidence["sources"]:
        source.pop("evidenceRole")
    assert candidate_review_metadata(candidate)["telegramApprovalEligible"] is False
    with pytest.raises(HTTPException, match="Confirm"):
        _require_sources([URL_A, URL_B], False, candidate)
    # Retain the existing explicit curator path for older stored evidence.
    _require_sources([URL_A, URL_B], True, candidate)


def test_typed_evidence_missing_a_role_does_not_use_the_legacy_web_exception():
    candidate = draft()
    candidate.evidence["sources"][1].pop("evidenceRole")
    assert candidate_review_metadata(candidate)["independentSourceCount"] == 1
    with pytest.raises(HTTPException, match="two independent sources"):
        _require_sources([URL_A, URL_B], True, candidate)
