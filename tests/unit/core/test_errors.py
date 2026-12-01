"""Domain error taxonomy mirrors the machine-readable error codes in spec section 11."""

import pytest

from foresight_engine.core.errors import (
    BudgetExceededError,
    DomainError,
    ErrorCode,
    InsufficientEvidenceError,
    InvalidContractError,
    QuestionClosedError,
    ReplayNotAllowedError,
    SourceRestrictedError,
)

_SPEC_SECTION_11_CODES = {
    "INVALID_CONTRACT",
    "QUESTION_CLOSED",
    "INSUFFICIENT_EVIDENCE",
    "SOURCE_RESTRICTED",
    "BUDGET_EXCEEDED",
    "REPLAY_NOT_ALLOWED",
}

_ERRORS_BY_CODE: dict[ErrorCode, type[DomainError]] = {
    ErrorCode.INVALID_CONTRACT: InvalidContractError,
    ErrorCode.QUESTION_CLOSED: QuestionClosedError,
    ErrorCode.INSUFFICIENT_EVIDENCE: InsufficientEvidenceError,
    ErrorCode.SOURCE_RESTRICTED: SourceRestrictedError,
    ErrorCode.BUDGET_EXCEEDED: BudgetExceededError,
    ErrorCode.REPLAY_NOT_ALLOWED: ReplayNotAllowedError,
}


def test_error_codes_match_the_spec() -> None:
    assert {code.value for code in ErrorCode} == _SPEC_SECTION_11_CODES


@pytest.mark.parametrize(("code", "error_type"), list(_ERRORS_BY_CODE.items()))
def test_each_error_carries_its_code(code: ErrorCode, error_type: type[DomainError]) -> None:
    error = error_type("explanation for the operator")

    assert error.code is code
    assert str(error) == "explanation for the operator"
    assert isinstance(error, DomainError)


def test_every_code_has_exactly_one_error_type() -> None:
    codes = [error_type.code for error_type in DomainError.__subclasses__()]

    assert sorted(codes) == sorted(ErrorCode)
