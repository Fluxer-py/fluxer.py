"""The exceptions fluxer.py raises for HTTP, gateway and login failures.

Every exception derives from `FluxerException`, so `except fluxer.FluxerException`
catches all of them.
"""

from __future__ import annotations

from typing import Any


class FluxerException(Exception):
    """Base class of every exception fluxer.py raises.

    Catch this to handle any library error in one place.
    """


# =============================================================================
# HTTP Errors
# =============================================================================


class HTTPException(FluxerException):
    """Raised when a request to the Fluxer API fails.

    Subclasses cover the common status codes (`BadRequest`, `Unauthorized`,
    `Forbidden`, `NotFound`, `RateLimited`); other failures, such as 409 or a
    5xx that still fails after retries, raise this class itself. A request that
    never got a response (a connection error or timeout after retries) raises it
    with `status` ``0`` and `code` ``"TRANSPORT_ERROR"``.

    Match on `code` rather than `message`: the code never changes, while the
    message is translated text meant for people.

    Attributes:
        status: The HTTP status code of the response, or ``0`` when there was no
            response.
        code: Fluxer's error code, such as ``"MISSING_PERMISSIONS"``, or
            ``"UNKNOWN"`` when the response had none.
        message: The human-readable error message, in the account's locale.
        errors: The failed field checks of a validation error
            (``INVALID_FORM_BODY``), each a dict with ``path``, ``message`` and
            usually ``code``. Empty for other errors.
        raw_data: The full JSON error body, including extra fields such as
            ``retry_after`` or ``required_scope``. Empty when the body wasn't a
            JSON object.
        request_id: The response's ``X-Request-ID`` header, or `None`. Include it
            when reporting a problem to the instance.
    """

    def __init__(
        self,
        status: int,
        code: str,
        message: str,
        errors: list[dict[str, Any]] | None = None,
        *,
        raw_data: dict[str, Any] | None = None,
        request_id: str | None = None,
    ) -> None:
        """Create the exception. The library does this for you.

        Args:
            status: The HTTP status code.
            code: Fluxer's error code.
            message: The human-readable error message.
            errors: The ``errors`` array of a validation error. Entries that are
                not dicts become ``{"message": str(entry)}``; a non-list is
                ignored.
            raw_data: The full JSON error body.
            request_id: The response's ``X-Request-ID`` header.
        """
        self.status: int = status
        self.code: str = code
        self.message: str = message
        self.errors: list[dict[str, Any]] = _normalize_errors(errors)
        self.raw_data: dict[str, Any] = dict(raw_data or {})
        self.request_id: str | None = request_id

        rendered = f"{status} {code}: {message}"
        if self.errors:
            details = []
            for error in self.errors:
                path = str(error.get("path", "root"))
                error_code = error.get("code")
                error_message = error.get("message")
                detail = f"{path}: {error_code}" if error_code else path
                if error_message:
                    detail += f" - {error_message}"
                details.append(detail)
            rendered += f" [{'; '.join(details)}]"
        if request_id:
            rendered += f" (request ID: {request_id})"

        super().__init__(rendered)


def _normalize_errors(errors: Any) -> list[dict[str, Any]]:
    """Keep the documented ``errors`` array, never failing on another shape.

    An unexpected entry becomes ``{"message": str(entry)}`` and a value that is
    not a list is dropped (it stays in ``raw_data``), so building the exception
    never hides the original failure.
    """
    if not isinstance(errors, list):
        return []
    if all(isinstance(error, dict) for error in errors):
        return errors
    return [
        error if isinstance(error, dict) else {"message": str(error)}
        for error in errors
    ]


class BadRequest(HTTPException):
    """Raised for a 400 Bad Request: the request is invalid or failed a check.

    Validation failures have `code` ``"INVALID_FORM_BODY"`` and list each failed
    field in `errors`.
    """


class Unauthorized(HTTPException):
    """Raised for a 401 Unauthorized: the token is missing, invalid or expired."""


class Forbidden(HTTPException):
    """Raised for a 403 Forbidden: you aren't allowed to make this request.

    Usually the bot is missing a permission (`code` ``"MISSING_PERMISSIONS"``)
    or can't act on the target, such as a member with a higher role.
    """


class NotFound(HTTPException):
    """Raised for a 404 Not Found: the resource doesn't exist or you can't see it."""


class RateLimited(HTTPException):
    """Raised for a 429 Too Many Requests that the client couldn't wait out.

    The HTTP client waits and retries rate-limited requests on its own; you only
    see this when the retries run out, or when a global limit revoked a user
    session.

    Attributes:
        retry_after: How many seconds to wait before retrying; can be a fraction.
        global_limit: Whether the limit is the account-wide (global) one rather
            than a per-route one.
        session_invalidated: Whether the global limit also revoked the user
            session, so the token can't be used again and a new one is needed.
            Always `False` for bot tokens.
    """

    def __init__(
        self,
        retry_after: float,
        *,
        code: str = "RATE_LIMITED",
        message: str = "Request rate limited",
        global_limit: bool = False,
        errors: list[dict[str, Any]] | None = None,
        **kwargs: Any,
    ) -> None:
        """Create the exception. The library does this for you.

        Args:
            retry_after: How many seconds to wait before retrying.
            code: Fluxer's error code. Defaults to ``"RATE_LIMITED"``.
            message: The human-readable error message.
            global_limit: Whether the limit is the global one.
            errors: The ``errors`` array of the response, if any.
            **kwargs: Only ``raw_data`` and ``request_id`` are used, as in
                `HTTPException`; anything else is ignored.
        """
        self.retry_after: float = retry_after
        self.global_limit: bool = global_limit
        self.session_invalidated: bool = False
        super().__init__(
            status=429,
            code=code,
            message=message,
            errors=errors,
            raw_data=kwargs.get("raw_data"),
            request_id=kwargs.get("request_id"),
        )


# =============================================================================
# Gateway Errors
# =============================================================================


class GatewayException(FluxerException):
    """Base class of the gateway (WebSocket) errors."""


class GatewayNotConnected(GatewayException):
    """Raised when something needs the gateway connection but it isn't open.

    For example, calling `change_presence()` before the client has connected, or
    on a shard that isn't connected.
    """


class ReconnectRequested(GatewayException):
    """Signals that the gateway asked the client to reconnect.

    The client reconnects on its own; fluxer.py doesn't currently raise this.
    """


class SessionInvalid(GatewayException):
    """Signals that the gateway invalidated the session.

    The client handles invalid sessions on its own; fluxer.py doesn't currently
    raise this.

    Attributes:
        resumable: Whether the gateway allows resuming the session instead of
            identifying again.
    """

    def __init__(self, resumable: bool = False) -> None:
        """Create the exception.

        Args:
            resumable: Whether the session can be resumed.
        """
        self.resumable: bool = resumable
        super().__init__(f"Invalid session (resumable={resumable})")


# =============================================================================
# Client Errors
# =============================================================================


class LoginFailure(FluxerException):
    """Login failure exception, kept for compatibility.

    fluxer.py doesn't currently raise it: an invalid token surfaces as
    `Unauthorized` from the first request that uses it.
    """


# Map HTTP status codes to exception classes
_STATUS_MAP: dict[int, type[HTTPException]] = {
    400: BadRequest,
    401: Unauthorized,
    403: Forbidden,
    404: NotFound,
    429: RateLimited,
}


def http_exception_from_status(
    status: int, code: str, message: str, **kwargs: Any
) -> HTTPException:
    """Create the `HTTPException` subclass that matches a status code.

    400, 401, 403, 404 and 429 map to `BadRequest`, `Unauthorized`, `Forbidden`,
    `NotFound` and `RateLimited`; any other status gives a plain `HTTPException`.

    Args:
        status: The HTTP status code.
        code: Fluxer's error code.
        message: The human-readable error message.
        **kwargs: Extra exception fields: ``errors``, ``raw_data`` and
            ``request_id``, plus ``retry_after`` (required for 429) and
            ``global_limit`` for `RateLimited`.

    Returns:
        The exception instance, ready to raise.
    """
    cls = _STATUS_MAP.get(status, HTTPException)
    if cls is RateLimited:
        return RateLimited(code=code, message=message, **kwargs)
    return cls(
        status=status,
        code=code,
        message=message,
        errors=kwargs.get("errors"),
        raw_data=kwargs.get("raw_data"),
        request_id=kwargs.get("request_id"),
    )


__all__ = (
    "FluxerException",
    "HTTPException",
    "BadRequest",
    "Unauthorized",
    "Forbidden",
    "NotFound",
    "RateLimited",
    "GatewayException",
    "GatewayNotConnected",
    "ReconnectRequested",
    "SessionInvalid",
    "LoginFailure",
    "http_exception_from_status",
)
