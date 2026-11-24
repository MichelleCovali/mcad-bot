"""Retain new corroboration on the same untouched pending AI report."""
from copy import deepcopy

from sqlalchemy import select

from .models import Candidate
from .research_followups import _manual, _snapshot, _title, _url_key, _utc
from .service import iso


def _urls(fields, evidence, primary=None):
    values = [primary, fields.get("sourceUrl"), *fields.get("referenceUrls", [])]
    values.extend(source.get("url") for source in evidence.get("sources", []) if isinstance(source, dict))
    return {key for url in values if (key := _url_key(url))}


def _same_event(candidate, proposal):
    fields, old = candidate.proposed_fields or {}, candidate.evidence or {}
    new_fields, new = proposal["proposed_fields"], proposal["evidence"]
    if _title(candidate.title) != _title(proposal["title"]):
        return False
    for key in ("year", "victimIdentity"):
        left, right = fields.get(key), new_fields.get(key)
        if left and right and _title(left) != _title(right):
            return False
    # A rolling article and repeated headline can concern a later attack. Known
    # months remain distinct even when neither report has a precise event day.
    months = [value.get("month") for value in (fields, new_fields)]
    if all(value not in (None, "") for value in months):
        try:
            if int(months[0]) != int(months[1]):
                return False
        except (TypeError, ValueError):
            if _title(months[0]) != _title(months[1]):
                return False
    dates = [_utc(evidence.get("eventDate")) for evidence in (old, new)]
    if all(dates) and dates[0].date() != dates[1].date():
        return False
    before, after = old.get("materialUpdate"), new.get("materialUpdate")
    if bool(before) != bool(after):
        if not (after and after.get("kind") == "source_update" and not before):
            return False
    if (before and after and after.get("kind") != "source_update"
            and _title(before.get("summary")) != _title(after.get("summary"))):
        return False
    return bool(_urls(fields, old, candidate.source_url) & _urls(new_fields, new, proposal.get("source_url")))


def pending_snapshots(factory):
    """Capture trusted content before paid research; model output supplies no ID."""
    with factory() as session:
        return {row.id: _snapshot(row) for row in session.scalars(select(Candidate).where(
            Candidate.status == "pending", Candidate.origin == "ai"))}


def pending_evidence_context(factory, leads):
    titles = {_title(lead["title"]) for lead in leads}
    keys = {key for lead in leads for url in lead["sourceUrls"] if (key := _url_key(url))}
    result = []
    with factory() as session:
        rows = session.scalars(select(Candidate).where(Candidate.status == "pending", Candidate.origin == "ai")
            .order_by(Candidate.first_seen_at.desc()))
        for row in rows:
            evidence = row.evidence or {}
            if _title(row.title) not in titles and not keys.intersection(_urls(row.proposed_fields or {}, evidence, row.source_url)):
                continue
            result.append({"title": row.title, "knownSummary": row.summary[:500],
                "development": evidence.get("materialUpdate"),
                "sources": [{key: source.get(key) for key in ("url", "evidenceRole", "independenceGroup",
                    "openedByVerifier", "publishedAt", "supports", "contradicts")}
                    for source in evidence.get("sources", [])[:4] if isinstance(source, dict)]})
            if len(result) == 10:
                break
    return result


def _merge_source(before, after, checked_at, *, fresh=False):
    result = {**before}
    for key, value in after.items():
        if key not in result:
            result[key] = deepcopy(value)
    for key in ("supports", "contradicts"):
        values = [value for record in (before, after)
            for value in (record.get(key) if isinstance(record.get(key), list) else [])]
        result[key] = list(dict.fromkeys(values))
    for key in ("evidenceRole", "independenceGroup"):
        different = (before.get(key) != after.get(key)) if key == "evidenceRole" else (
            _title(before.get(key)) != _title(after.get(key)))
        if before.get(key) and after.get(key) and different:
            result["openedByVerifier"] = False
            result["evidenceConflict"] = "Source role or reporting origin changed; curator review required."
    if after.get("evidenceConflict"):
        result["evidenceConflict"] = after["evidenceConflict"]
    if result.get("evidenceConflict"):
        result["openedByVerifier"] = False
    elif fresh and after.get("openedByVerifier") is True:
        valid_roles = {"incident_evidence", "attacker_claim", "background"}
        same_role = after.get("evidenceRole") in valid_roles and before.get("evidenceRole") in (None, after.get("evidenceRole"))
        same_origin = bool(after.get("independenceGroup")) and (
            not before.get("independenceGroup") or _title(before.get("independenceGroup")) == _title(after.get("independenceGroup")))
        if same_role and same_origin:
            for key in ("title", "publisher", "publishedAt", "snippet", "researchRunId", "evidenceRole", "independenceGroup"):
                if key in after:
                    result[key] = deepcopy(after[key])
            result.update(openedByVerifier=True, checkedAt=checked_at)
        else:
            # A fresh open still needs concrete role/origin metadata.
            result["openedByVerifier"] = False
    elif fresh and (not before.get("evidenceRole") or not before.get("independenceGroup")):
        # Merely adding labels from search snippets does not reverify a legacy page.
        result["openedByVerifier"] = False
    elif not fresh:
        # Several legacy aliases describe one page, not several opportunities to
        # erase an unopened or disputed observation with a later clean alias.
        result["openedByVerifier"] = bool(before.get("openedByVerifier") is True and after.get("openedByVerifier") is True)
    return result


def merge_retained_sources(previous_sources, incoming_sources, checked_at, *, run_id=None):
    """Retain omitted source observations and merge canonical aliases fail-closed.

    Only an actually reopened incoming record with compatible role/origin metadata
    can refresh an existing observation. Callers retain earlier metadata in their
    normal refresh/recheck audit; missing records never get a fresh timestamp.
    """
    merged = {}
    for source in previous_sources:
        if not isinstance(source, dict) or not (key := _url_key(source.get("url"))):
            continue
        if key in merged:
            merged[key] = _merge_source(merged[key], source, None)
        else:
            merged[key] = deepcopy(source)
    for source in incoming_sources:
        if not isinstance(source, dict) or not (key := _url_key(source.get("url"))):
            continue
        record = deepcopy(source)
        record["checkedAt"] = source.get("checkedAt") or checked_at
        if run_id is not None:
            record["researchRunId"] = run_id
        if key in merged:
            merged[key] = _merge_source(merged[key], record, record["checkedAt"], fresh=True)
        else:
            merged[key] = record
    return list(merged.values())


def refresh_pending_sources(session, proposal, run_id, now, snapshots=None):
    """Merge evidence without rewriting report facts or an intervening human edit."""
    matches = list(session.scalars(select(Candidate).where(Candidate.status == "pending", Candidate.origin == "ai")
        .with_for_update().execution_options(populate_existing=True)))
    matches = [candidate for candidate in matches if _same_event(candidate, proposal)]
    if not matches:
        return "not_match", None
    if len(matches) != 1:
        return "protected", None
    candidate = matches[0]
    if (_manual(candidate) or candidate.baseline or candidate.incident_id or candidate.rejection_reason or candidate.rejection_notes
            or (snapshots is not None and snapshots.get(candidate.id) != _snapshot(candidate))):
        return "protected", candidate.id
    old_fields, previous = deepcopy(candidate.proposed_fields or {}), deepcopy(candidate.evidence or {})
    incoming = proposal["evidence"]
    old_sources = [source for source in previous.get("sources", []) if isinstance(source, dict)]
    merged_sources = merge_retained_sources(old_sources, incoming.get("sources", []),
        incoming.get("checkedAt") or iso(now), run_id=run_id)
    # A timestamp or repeated research run alone is not additional evidence.
    def meaningful(sources):
        return [{key: value for key, value in source.items() if key not in {"checkedAt", "researchRunId"}}
            for source in sources]
    if meaningful(merged_sources) == meaningful(old_sources):
        return "unchanged", candidate.id
    evidence = deepcopy(previous)
    evidence["sources"] = merged_sources
    for key in ("uncertainties", "contradictions"):
        evidence[key] = list(dict.fromkeys([*previous.get(key, []), *incoming.get(key, [])]))
    if previous.get("materialUpdate") and incoming.get("materialUpdate"):
        material = evidence["materialUpdate"]
        material["supportingUrls"] = list(dict.fromkeys([*material.get("supportingUrls", []),
            *incoming["materialUpdate"].get("supportingUrls", [])]))
    evidence["sourceRoleVersion"] = 1
    evidence["sourceRefreshes"] = [*previous.get("sourceRefreshes", []), {
        "runId": run_id, "checkedAt": iso(now), "previousVerificationStatus": candidate.verification_status,
        "previousSources": old_sources}]
    evidence["lastEvidenceAddedAt"] = iso(now)
    evidence["recheckAttemptAt"] = iso(now)
    urls, seen = [], set()
    for url in [candidate.source_url, *old_fields.get("referenceUrls", []),
            *proposal["proposed_fields"].get("referenceUrls", [])]:
        key = _url_key(url)
        if key and key not in seen:
            urls.append(url)
            seen.add(key)
    old_fields["referenceUrls"] = urls
    old_fields["sourceUrl"] = candidate.source_url
    structured = list(old_fields.get("sources", []))
    known = {_url_key(source.get("url")) for source in structured if isinstance(source, dict)}
    for source in proposal["proposed_fields"].get("sources", []):
        if isinstance(source, dict) and (key := _url_key(source.get("url"))) and key not in known:
            structured.append(deepcopy(source))
            known.add(key)
    old_fields["sources"] = structured
    candidate.proposed_fields, candidate.evidence = old_fields, evidence
    from .editorial import _origin_count
    contradicted = bool(evidence["contradictions"] or any(source.get("contradicts") or source.get("evidenceConflict") for source in merged_sources))
    supported = proposal.get("verification_status") == "supported" and _origin_count(urls, candidate) >= 2
    candidate.verification_status = "contradicted" if contradicted else "supported" if supported else "needs_review"
    candidate.evidence = {**evidence, "assessment": candidate.verification_status}
    candidate.ai_run_id = run_id
    return "updated", candidate.id
