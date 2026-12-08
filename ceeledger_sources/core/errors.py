class SourceError(Exception):
    """Base class for every connector error."""


class AuthError(SourceError):
    """Bad key, bad signature, expired key or IP not allow-listed."""


class SourcePermissionError(SourceError):
    """The key is valid but lacks the read permission this call needs."""


class RateLimitError(SourceError):
    def __init__(self, message: str = "rate limited", retry_after: float | None = None):
        super().__init__(message)
        self.retry_after = retry_after


class ApiError(SourceError):
    def __init__(self, status: int, code: str | int | None, message: str):
        super().__init__(f"HTTP {status} code={code}: {message}")
        self.status, self.code, self.message = status, code, message


class UnsupportedError(SourceError):
    """This connector does not offer that data kind (see SourceInfo.supports)."""


class ParseError(SourceError):
    """The venue returned a value we cannot read (for example an amount that is not a number).

    Raised instead of guessing: a silently dropped amount would turn into a zero in a tax
    calculation. Callers should quarantine the record and surface it for review.
    """
