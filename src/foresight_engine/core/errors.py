"""Domain error taxonomy, one exception type per machine-readable code in spec section 11.

Domain errors are expected, operator-meaningful outcomes (a closed question, an exhausted
budget), not programming faults. The API layer maps each code to an HTTP status and a
machine-readable error body (from S07); the mapping does not live here.
"""

from enum import StrEnum
from typing import ClassVar


class ErrorCode(StrEnum):
    """Machine-readable error codes (spec 11). Values are part of the public API contract."""

    INVALID_CONTRACT = "INVALID_CONTRACT"
    QUESTION_CLOSED = "QUESTION_CLOSED"
    INSUFFICIENT_EVIDENCE = "INSUFFICIENT_EVIDENCE"
    SOURCE_RESTRICTED = "SOURCE_RESTRICTED"
    BUDGET_EXCEEDED = "BUDGET_EXCEEDED"
    REPLAY_NOT_ALLOWED = "REPLAY_NOT_ALLOWED"


class DomainError(Exception):
    """Base class for domain errors. Every concrete subclass declares exactly one ``code``."""

    code: ClassVar[ErrorCode]


class InvalidContractError(DomainError):
    """A question contract is incomplete or ambiguous, or would change a frozen version."""

    code = ErrorCode.INVALID_CONTRACT


class QuestionClosedError(DomainError):
    """The operation needs an open question, but the question has closed."""

    code = ErrorCode.QUESTION_CLOSED


class InsufficientEvidenceError(DomainError):
    """No eligible evidence or baseline is available to support the requested output."""

    code = ErrorCode.INSUFFICIENT_EVIDENCE


class SourceRestrictedError(DomainError):
    """A source's license or retention policy forbids the requested use of its content."""

    code = ErrorCode.SOURCE_RESTRICTED


class BudgetExceededError(DomainError):
    """A configured spend cap would be exceeded, so the call was refused before it was made."""

    code = ErrorCode.BUDGET_EXCEEDED


class ReplayNotAllowedError(DomainError):
    """Historical replay was requested where only live, contemporaneous data is permitted."""

    code = ErrorCode.REPLAY_NOT_ALLOWED
