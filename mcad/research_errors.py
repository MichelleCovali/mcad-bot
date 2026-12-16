"""Translate provider failures into safe, actionable monitor diagnostics."""
import json


_BLOCKS = {
    "credit_balance_exhausted": "OpenAI credits are exhausted. Refill the API balance for the configured project.",
    "insufficient_quota": "OpenAI quota is exhausted. Check the API balance and spending limits.",
    "api_key_spend_limit_exceeded": "The OpenAI API key reached its spending limit. Check the key's budget.",
    "project_spend_limit_exceeded": "The OpenAI project reached its spending limit. Check the project budget.",
    "organization_spend_limit_exceeded": "The OpenAI organization reached its spending limit. Check its budget.",
    "organization_usage_limit_exceeded": "The OpenAI organization reached its usage limit. Check its API limits.",
    "invalid_api_key": "OpenAI rejected the API key. Check the key configured on the server.",
    "permission_denied": "OpenAI denied access. Check project, model and API key permissions.",
    "model_not_found": "OpenAI could not find the requested model. Check its name and project access.",
}
_MESSAGES = {
    **_BLOCKS,
    "rate_limit_exceeded": "OpenAI temporarily limited the request rate. Try again later.",
    "timeout": "The OpenAI request timed out.",
    "service_unavailable": "OpenAI is temporarily unavailable. Try again later.",
    "request_rejected": "OpenAI rejected the request. Check the configured model and request settings.",
}


class AIResponseError(ValueError):
    """Only locally defined messages can reach the run history."""

    provider_code = None

    @classmethod
    def provider(cls, code):
        error = cls(_MESSAGES[code])
        error.provider_code = code
        return error

    @property
    def blocks_run(self):
        return self.provider_code in _BLOCKS

    def record(self, coverage):
        if self.provider_code and coverage.get("providerError") not in _BLOCKS:
            coverage.update(providerError=self.provider_code, providerMessage=_MESSAGES[self.provider_code])


def _known_code(error):
    if isinstance(error, dict):
        for field in ("code", "type"):
            code = error.get(field)
            if isinstance(code, str) and code in _MESSAGES:
                return code
    return None


def rejected_request(response):
    """Read only a bounded error envelope. Never copy provider text or headers."""
    status = response.status_code
    code = None
    if status in {400, 401, 403, 404, 429}:
        try:
            raw = bytearray()
            for chunk in response.iter_content(8192):
                if len(raw) + len(chunk) > 8192:
                    break
                raw.extend(chunk)
            else:
                data = json.loads(raw)
                if isinstance(data, dict):
                    code = _known_code(data.get("error"))
        except (ValueError, RecursionError):
            pass
    fallback = {401: "invalid_api_key", 403: "permission_denied", 408: "timeout",
                429: "rate_limit_exceeded"}.get(status)
    if not fallback:
        fallback = "service_unavailable" if status >= 500 else "request_rejected"
    return AIResponseError.provider(code or fallback)


def failed_response(response):
    """A background job may fail inside a successful HTTP response."""
    if isinstance(response, dict) and response.get("status") == "failed":
        code = _known_code(response.get("error"))
        if code:
            return AIResponseError.provider(code)
    return None
