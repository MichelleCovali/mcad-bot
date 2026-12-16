"""Split source verification without increasing the run's paid tool allowance."""
import time


BACKGROUND_WAIT_SECONDS = 20 * 60
POLL_INTERVAL_SECONDS = 4
IN_FLIGHT = {"queued", "in_progress"}


def allocate_verification(leads, budget):
    """Keep enough actions for each group and spend the same total allowance."""
    groups = [leads[index:index + 2] for index in range(0, len(leads), 2)]
    if not groups:
        return []
    actions, remainder = divmod(budget, len(leads))
    result = []
    for group in groups:
        extra = min(remainder, len(group))
        result.append((group, len(group) * actions + extra))
        remainder -= extra
    return result


def verification_results(client, payloads, *, deadline, ensure_enabled, record_started):
    """Yield the terminal state of each request without blocking on another job."""
    from .ai_monitor import AIResponseError, AIResponseRetryableError
    from .research_errors import failed_response

    start_background = getattr(client, "create_background_response", None)
    if start_background is None:
        for index, payload in enumerate(payloads):
            ensure_enabled()
            record_started(index)
            try:
                response = client.create_response(payload)
            except AIResponseError as error:
                yield index, None, error
                if error.blocks_run:
                    break
            else:
                failure = failed_response(response)
                yield index, response, failure
                if failure and failure.blocks_run:
                    break
        return

    pending = {}
    wait_until = min(deadline, time.monotonic() + BACKGROUND_WAIT_SECONDS)
    try:
        for index, payload in enumerate(payloads):
            ensure_enabled()
            if time.monotonic() >= wait_until:
                yield index, None, "There was no time left to start this verification group."
                continue
            record_started(index)
            try:
                response = start_background(payload)
            except AIResponseError as error:
                yield index, None, error
                if error.blocks_run:
                    break  # Drain already accepted groups without submitting new ones.
                continue
            if response["status"] in IN_FLIGHT:
                pending[index] = response["id"]
                record_started(index, response["id"])
            else:
                failure = failed_response(response)
                yield index, response, failure
                if failure and failure.blocks_run:
                    break

        while pending and time.monotonic() < wait_until:
            ensure_enabled()
            for index, response_id in list(pending.items()):
                if time.monotonic() >= wait_until:
                    break
                try:
                    response = client.retrieve_response(response_id)
                except AIResponseRetryableError:
                    continue
                except AIResponseError as error:
                    pending.pop(index)
                    yield index, None, error
                    continue
                if response["status"] not in IN_FLIGHT:
                    pending.pop(index)
                    yield index, response, None
            if pending:
                remaining = wait_until - time.monotonic()
                if remaining > 0:
                    time.sleep(min(POLL_INTERVAL_SECONDS, remaining))

        for index, response_id in list(pending.items()):
            pending.pop(index)
            try:
                response = client.cancel_response(response_id)
            except AIResponseError:
                response = None
            yield index, response, "Background verification reached its time limit."
    finally:
        # A pause or local error can stop collection. Best-effort cancellation
        # avoids keeping those OpenAI requests active beyond the run.
        for response_id in pending.values():
            try:
                client.cancel_response(response_id)
            except AIResponseError:
                pass
