"""Plan continuous UTC discovery without advancing past an unsearched interval.

The checkpoint describes successful discovery, not confirmed incidents. Verification
may remain pending in the separately persisted queue after discovery has completed.
"""
from datetime import datetime, timedelta, timezone

from sqlalchemy import select

from .models import AIRun


MAX_CATCHUP_HOURS = 24
MIN_RETRY_SPAN = timedelta(hours=1)


def _timestamp(value):
    if not isinstance(value, str):
        return None
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
    if parsed.tzinfo is None:
        return None
    return parsed.astimezone(timezone.utc).replace(tzinfo=None)


def _queries(plan):
    values = plan.get("queries")
    if not isinstance(values, list):
        return set()
    return {" ".join(value.casefold().split()) for value in values
        if isinstance(value, str) and value.strip()}


def _limitations(audit):
    values = audit.get("limitations", [])
    return [value.casefold() for value in values if isinstance(value, str)] if isinstance(values, list) else []


def _attempt_interval(run, now):
    """A real attempted range remains recoverable even if its first search fails."""
    audit = run.coverage
    if not isinstance(audit, dict) or audit.get("version") != 1:
        return None
    if run.status not in {"running", "completed", "failed", "interrupted"}:
        return None
    if audit.get("exactReportingWindow") or audit.get("windowMode") == "exact" or any(audit.get(key) for key in (
            "replayed", "reusedDiscovery", "reusedDiscoveryRunId", "replayedFromRunId")):
        return None
    notes = _limitations(audit)
    if any("replay" in note or ("discovery" in note and "reus" in note) for note in notes):
        return None
    start, end = _timestamp(audit.get("windowStart")), _timestamp(audit.get("windowEnd"))
    if start is None or end is None or not start < end <= now:
        return None
    return start, end


def _completed_passes(audit):
    passes = audit.get("passes")
    if not isinstance(passes, list) or len(passes) != 2:
        return []
    if not all(isinstance(item, dict) and item.get("status") == "completed" for item in passes):
        return []
    if {item.get("name") for item in passes} != {"primary", "gap_check"}:
        return []
    return passes


def _discovery_interval(run, attempted, passes):
    """Accept recorded, non-replayed discovery; never infer success from run status."""
    audit = run.coverage
    limitations = audit.get("limitations", [])
    if not isinstance(limitations, list) or any(not isinstance(value, str) for value in limitations):
        return None
    if any(item.get("candidateLimitReached") for item in passes):
        return None
    primary, gap = (_queries(next(item for item in passes if item["name"] == name))
        for name in ("primary", "gap_check"))
    if not primary or not gap or not gap - primary:
        return None
    if any("candidate limit reached" in note for note in _limitations(audit)):
        return None
    eligible = audit.get("discoveryCheckpointEligible")
    if eligible is not None and eligible is not True:
        return None
    # Older audits predate the explicit durable-queue eligibility marker. They
    # qualify only when the entire run finished; failed legacy runs are retried.
    if eligible is None and run.status != "completed":
        return None
    if run.status != "completed" and not (
            eligible is True and isinstance(audit.get("deferredLeads"), list)
            and audit["deferredLeads"]):
        return None
    return attempted


def plan_window(factory, now, runs_per_day, exclude_run_id=None):
    """Return a schedule-aware research interval using portable naive UTC dates.

    Persist the returned window and ``discoveryCheckpointEligible`` on the run
    audit after BOTH discovery passes and their recoverable queue are saved.
    Catch up by at most one day per run. A saturated interval is retried in
    smaller slices without advancing past the first unsearched instant.
    """
    if not isinstance(now, datetime):
        raise ValueError("The research clock must be a datetime.")
    if now.tzinfo is not None:
        now = now.astimezone(timezone.utc).replace(tzinfo=None)
    if isinstance(runs_per_day, bool) or not isinstance(runs_per_day, int) or runs_per_day <= 0:
        raise ValueError("The schedule must have a positive number of runs per day.")
    interval = 24 / runs_per_day
    overlap = max(1, min(2, interval / 4))
    checkpoint = None
    first_attempt_start = None
    retry_end = None
    with factory() as session:
        statement = select(AIRun).where(AIRun.started_at <= now).order_by(AIRun.started_at, AIRun.id)
        if exclude_run_id is not None:
            statement = statement.where(AIRun.id != exclude_run_id)
        for run in session.scalars(statement.execution_options(yield_per=100)):
            attempted = _attempt_interval(run, now)
            if not attempted:
                continue
            # Before automatic windows existed, a failed run could request a
            # speculative seven-day lookback. That legacy setting must not pin
            # the new collector to a week of historical catchup on first use.
            # Genuine automatic attempts retain their original range on retry.
            audit = run.coverage
            automatic_attempt = audit.get("windowMode") in {"bootstrap", "incremental", "catchup"} or isinstance(
                audit.get("discoveryCheckpointEligible"), bool)
            if checkpoint is None and automatic_attempt:
                first_attempt_start = min(first_attempt_start, attempted[0]) if first_attempt_start else attempted[0]
            passes = _completed_passes(audit)
            if run.status == "running" or not passes:
                continue
            # A full result page can pin an automatic scan to the same day.
            # Bisect only the unsearched span. A later outage must preserve
            # this bound until an eligible pair advances the checkpoint.
            if automatic_attempt and any(item.get("candidateLimitReached") is True for item in passes):
                boundary = checkpoint or first_attempt_start
                start, end = attempted
                same_checkpoint = "checkpointAt" not in audit or _timestamp(audit["checkpointAt"]) == checkpoint
                if same_checkpoint and start <= boundary < end:
                    shortened = min(end, boundary + max(MIN_RETRY_SPAN, (end - boundary) // 2))
                    retry_end = min(retry_end, shortened) if retry_end else shortened
                continue
            accepted = _discovery_interval(run, attempted, passes)
            if not accepted:
                continue
            start, end = accepted
            # A newer audit which starts after the checkpoint cannot prove the
            # intervening period was searched. Catch that gap up first.
            boundary = checkpoint or first_attempt_start
            if boundary is None or start <= boundary < end:
                checkpoint = end
                retry_end = None
    if checkpoint is None:
        start = min(now.replace(hour=0, minute=0, second=0, microsecond=0),
            now - timedelta(hours=interval + overlap))
        if first_attempt_start is not None:
            start = min(start, first_attempt_start)
        end = min(now, start + timedelta(hours=MAX_CATCHUP_HOURS))
        mode = "catchup" if end < now else "bootstrap"
    else:
        start = checkpoint - timedelta(hours=overlap)
        end = min(now, checkpoint + timedelta(hours=MAX_CATCHUP_HOURS))
        mode = "catchup" if end < now else "incremental"
    if retry_end is not None and retry_end < end:
        end = retry_end
        mode = "catchup"
        if checkpoint is not None:
            overlap = min(overlap, (end - checkpoint).total_seconds() / 3600)
            start = checkpoint - timedelta(hours=overlap)
    return {"window_start": start, "window_end": end, "checkpoint": checkpoint,
        "mode": mode, "overlap_hours": overlap, "scheduled_interval_hours": interval}
