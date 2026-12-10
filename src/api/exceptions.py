"""Safe, user-facing API exceptions without credential or private URL leakage."""


class JournalApiError(RuntimeError):
    """Base error for all Journal Desktop API and connector failures."""


class AuthenticationError(JournalApiError):
    """Raised when login fails or the access token is rejected (401)."""


class RateLimitOrBlockedError(JournalApiError):
    """Raised when the API blocks or rate-limits a request (403/429)."""


class ValidationResponseError(JournalApiError):
    """Raised when the API response does not match the expected schema or JSON."""


class AttachmentSecurityError(JournalApiError):
    """Raised when an attachment URL, redirect, or size violates security policy."""
