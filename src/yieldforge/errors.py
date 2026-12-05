"""Typed domain and application exceptions for YieldForge."""

from __future__ import annotations

from typing import Any


class YieldForgeError(Exception):
    """Base exception for all structured YieldForge errors.

    Attributes:
        code: Stable uppercase error code per API_SPECIFICATION.md.
        message: Human-readable error summary.
        details: Optional structured metadata (no secrets or full payloads).
    """

    def __init__(
        self,
        code: str,
        message: str,
        details: dict[str, Any] | None = None,
    ) -> None:
        """Initialize a YieldForgeError.

        Args:
            code: Stable error code string.
            message: Descriptive error message.
            details: Optional dictionary of structured error details.
        """
        super().__init__(message)
        self.code = code
        self.message = message
        self.details: dict[str, Any] = details if details is not None else {}

    def __reduce__(
        self,
    ) -> tuple[type[YieldForgeError], tuple[str, str, dict[str, Any]]]:
        """Support pickling across spawn ProcessPoolExecutor workers."""
        return (self.__class__, (self.code, self.message, self.details))


class ValidationError(YieldForgeError):
    """Raised when input term sheets, curves, or parameters fail validation."""


class SolverError(YieldForgeError):
    """Raised when a root-finding solver fails to bracket or converge."""


class CurveError(YieldForgeError):
    """Raised on invalid curves or out-of-range extrapolation."""


class DemandError(YieldForgeError):
    """Raised on invalid bid-book inputs (e.g., EMPTY_BOOK)."""


class BatchTimeoutError(YieldForgeError):
    """Raised when a batch chunk or operation exceeds its configured deadline."""
