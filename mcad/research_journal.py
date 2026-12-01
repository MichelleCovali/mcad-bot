"""Recent tool visits guide reuse; a visit is not proof that content is unchanged."""
from datetime import timedelta
from hashlib import sha256
import ipaddress
from urllib.parse import unquote_plus, urlsplit, urlunsplit

from sqlalchemy import delete, select

from .models import AIRun, ResearchResource
from .service import iso, safe_url, source_identity


RESOURCE_TTL = timedelta(hours=24)
MAX_RESOURCES = 2000
MAX_RESOURCE_CONTEXT_CHARS = 8000
MAX_QUERY_CONTEXT_CHARS = 6000
TRACKING_QUERY_KEYS = {"fbclid", "gclid", "dclid", "msclkid", "mc_cid", "mc_eid", "igshid", "yclid", "_ga", "_gl"}


def canonical_resource_url(value):
    """Normalize public HTTP URLs without dropping incident-specific parameters."""
    try:
        url = safe_url(value)
        if not url:
            return None
        parts = urlsplit(source_identity(url))
        host = parts.hostname or ""
        if host == "localhost" or host.endswith((".localhost", ".local", ".internal")) or "." not in host:
            return None
        try:
            address = ipaddress.ip_address(host)
        except ValueError:
            address = None
        if address is not None and not address.is_global:
            return None
        query = [component for component in parts.query.split("&")
            if not (key := unquote_plus(component.partition("=")[0]).casefold()).startswith("utm_")
            and key not in TRACKING_QUERY_KEYS]
        return urlunsplit((parts.scheme, parts.netloc, parts.path, "&".join(query), ""))
    except (TypeError, ValueError):
        return None


def _opened_urls(response):
    if not isinstance(response, dict) or not isinstance(response.get("output"), list):
        return
    for item in response["output"]:
        if not isinstance(item, dict) or item.get("type") != "web_search_call" or item.get("status", "completed") != "completed":
            continue
        action = item.get("action")
        if isinstance(action, dict) and action.get("type") in {"open_page", "open"}:
            url = canonical_resource_url(action.get("url"))
            if url:
                yield url


def _prune(session, now):
    session.execute(delete(ResearchResource).where(ResearchResource.expires_at <= now))
    # The run allowance bounds incoming rows. Keep the most recent 2,000 even if
    # many runs happen over a day or an imported journal has accumulated more.
    stale = list(session.scalars(select(ResearchResource.url_hash)
        .order_by(ResearchResource.last_checked_at.desc(), ResearchResource.url_hash)
        .offset(MAX_RESOURCES)))
    for offset in range(0, len(stale), 400):
        session.execute(delete(ResearchResource).where(ResearchResource.url_hash.in_(stale[offset:offset + 400])))


def record_response_resources(factory, response, run_id, now):
    """Count completed page opens, including repeat opens within this response.

    Completed tool items still represent visits if the enclosing model response
    later failed validation. Search snippets, returned source lists and unfinished
    opens are never visits. This journal is never publication evidence.
    """
    opened, repeated = 0, 0
    with factory.begin() as session:
        session.execute(delete(ResearchResource).where(ResearchResource.expires_at <= now))
        for url in _opened_urls(response):
            opened += 1
            key = sha256(url.encode()).hexdigest()
            resource = session.get(ResearchResource, key)
            if resource is None:
                session.add(ResearchResource(url_hash=key, url=url,
                    first_checked_at=now, last_checked_at=now, expires_at=now + RESOURCE_TTL,
                    last_run_id=run_id, open_count=1))
                # A second action can open this URL again in the same response.
                session.flush()
            else:
                repeated += 1
                resource.last_checked_at = now
                resource.expires_at = now + RESOURCE_TTL
                resource.last_run_id = run_id
                resource.open_count += 1
        _prune(session, now)
    return {"openedResources": opened, "repeatedResourceOpens": repeated}


def journal_context(factory, now, limit=60, exclude_run_id=None):
    """Return bounded URL/query history, without asserting content or corroboration."""
    limit = max(0, min(int(limit), 60))
    if not limit:
        return {"checkedResources": [], "recentQueries": []}
    with factory.begin() as session:
        _prune(session, now)
        resources = list(session.scalars(select(ResearchResource)
            .where(ResearchResource.last_checked_at <= now)
            .order_by(ResearchResource.last_checked_at.desc(), ResearchResource.url_hash).limit(limit)))
        query = select(AIRun.coverage).where(AIRun.started_at > now - RESOURCE_TTL, AIRun.started_at <= now)
        if exclude_run_id is not None:
            query = query.where(AIRun.id != exclude_run_id)
        coverage = list(session.scalars(query.order_by(AIRun.started_at.desc(), AIRun.id).limit(100)))
    checked, resource_chars = [], 0
    for row in resources:
        if resource_chars + len(row.url) > MAX_RESOURCE_CONTEXT_CHARS:
            continue
        checked.append({"url": row.url, "checkedAt": iso(row.last_checked_at)})
        resource_chars += len(row.url)
    queries, seen, query_chars = [], set(), 0
    for audit in coverage:
        if not isinstance(audit, dict):
            continue
        passes = audit.get("passes", [])
        for stage in passes if isinstance(passes, list) else []:
            if not isinstance(stage, dict) or not isinstance(stage.get("queries"), list):
                continue
            for value in stage["queries"]:
                if not isinstance(value, str):
                    continue
                clean = " ".join(value.split())[:500]
                if clean and clean.casefold() not in seen:
                    if query_chars + len(clean) > MAX_QUERY_CONTEXT_CHARS:
                        continue
                    queries.append(clean)
                    seen.add(clean.casefold())
                    query_chars += len(clean)
                    if len(queries) >= limit:
                        break
            if len(queries) >= limit:
                break
        if len(queries) >= limit:
            break
    return {"checkedResources": checked, "recentQueries": queries}
