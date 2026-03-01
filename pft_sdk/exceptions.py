"""Custom exceptions for the PFT SDK.

All exceptions inherit from PFTError, making it easy to catch any SDK error
with a single except clause.
"""

from __future__ import annotations


class PFTError(Exception):
    """Base exception for all PFT SDK errors."""


class PFTAuthenticationError(PFTError):
    """Raised when JWT is expired, invalid, or missing (HTTP 401).

    To fix: get a fresh JWT from https://tasknode.postfiat.org
    (DevTools -> Network -> Authorization header).
    """

    def __init__(self, detail: str = "") -> None:
        msg = "JWT expired or invalid."
        if detail:
            msg += f" Server response: {detail}"
        msg += (
            "\n\nTo fix: get a fresh JWT from https://tasknode.postfiat.org"
            " (DevTools -> Network -> copy Authorization header)."
        )
        super().__init__(msg)
        self.detail = detail


class PFTForbiddenError(PFTError):
    """Raised when the JWT lacks permission for the requested action (HTTP 403)."""

    def __init__(self, detail: str = "") -> None:
        msg = "Access forbidden. Your JWT may not have permission for this action."
        if detail:
            msg += f" Server response: {detail}"
        super().__init__(msg)
        self.detail = detail


class PFTNotFoundError(PFTError):
    """Raised when the requested resource does not exist (HTTP 404)."""

    def __init__(self, resource: str = "", detail: str = "") -> None:
        msg = f"Resource not found: {resource}" if resource else "Resource not found."
        if detail:
            msg += f" Server response: {detail}"
        super().__init__(msg)
        self.resource = resource
        self.detail = detail


class PFTAPIError(PFTError):
    """Raised for unexpected HTTP errors from the Task Node API.

    Attributes:
        status_code: The HTTP status code.
        response_text: The raw response body (truncated to 2000 chars).
    """

    def __init__(self, status_code: int, response_text: str = "") -> None:
        snippet = response_text[:2000]
        if len(response_text) > 2000:
            snippet += "...<truncated>"
        msg = f"HTTP {status_code}: {snippet}" if snippet else f"HTTP {status_code}"
        super().__init__(msg)
        self.status_code = status_code
        self.response_text = response_text


class PFTTimeoutError(PFTError):
    """Raised when a request or polling operation times out."""

    def __init__(self, operation: str = "request", timeout_seconds: float = 0) -> None:
        msg = f"Timeout after {timeout_seconds:.1f}s" if timeout_seconds else "Timeout"
        msg += f" during {operation}."
        super().__init__(msg)
        self.operation = operation
        self.timeout_seconds = timeout_seconds


class PFTValidationError(PFTError):
    """Raised when input validation fails before making an API request."""

    def __init__(self, field: str, message: str = "") -> None:
        msg = f"Validation error for '{field}'"
        if message:
            msg += f": {message}"
        super().__init__(msg)
        self.field = field
