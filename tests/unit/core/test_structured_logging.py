"""Structured JSON logging with secret redaction (CLAUDE.md invariant 11).

Redaction rules themselves are tested in test_redaction.py; these tests cover how log records
are formatted, which parts of a record are redacted, and that logging never crashes or leaks.
"""

import io
import json
import logging
from collections.abc import Iterator
from datetime import date, datetime, timedelta
from decimal import Decimal
from typing import Any, NamedTuple

import pytest
from pydantic import SecretStr

from foresight_engine.core.redaction import REDACTED, Redactor
from foresight_engine.core.settings import LogLevel
from foresight_engine.core.structured_logging import JsonLogFormatter, configure_logging

_SECRET = "s3cr3t-value-123"  # noqa: S105 - synthetic value used to prove redaction

Capture = tuple[logging.Logger, io.StringIO]


@pytest.fixture
def capture() -> Iterator[Capture]:
    stream = io.StringIO()
    handler = logging.StreamHandler(stream)
    handler.setFormatter(JsonLogFormatter(Redactor(secret_values=[_SECRET])))
    logger = logging.getLogger("tests.structured_logging")
    logger.handlers = [handler]
    logger.propagate = False
    logger.setLevel(logging.DEBUG)
    yield logger, stream
    logger.handlers = []


def _reject_constant(name: str) -> object:
    raise AssertionError(f"log line contains non-JSON constant {name}")


def _single_entry(stream: io.StringIO) -> dict[str, Any]:
    lines = stream.getvalue().splitlines()
    assert len(lines) == 1
    entry: dict[str, Any] = json.loads(lines[0], parse_constant=_reject_constant)
    return entry


# --- Shape --------------------------------------------------------------------------------------


def test_entry_is_one_json_object_per_line(capture: Capture) -> None:
    logger, stream = capture

    logger.info("source synced", extra={"source": "fred", "count": 3})

    entry = _single_entry(stream)
    assert entry["message"] == "source synced"
    assert entry["level"] == "INFO"
    assert entry["logger"] == "tests.structured_logging"
    assert entry["source"] == "fred"
    assert entry["count"] == 3


def test_timestamp_is_utc_iso_8601(capture: Capture) -> None:
    logger, stream = capture

    logger.info("tick")

    timestamp = datetime.fromisoformat(_single_entry(stream)["timestamp"])
    assert timestamp.utcoffset() == timedelta(0)


def test_extras_named_like_standard_fields_are_kept(capture: Capture) -> None:
    logger, stream = capture

    logger.info("x", extra={"timestamp": "keep-1", "level": "keep-2"})

    entry = _single_entry(stream)
    assert entry["level"] == "INFO"
    assert (entry["timestamp#2"], entry["level#2"]) == ("keep-1", "keep-2")


def test_non_finite_float_keeps_the_line_valid_json(capture: Capture) -> None:
    logger, stream = capture

    logger.info("big", extra={"n": float("nan")})

    assert _single_entry(stream)["n"] == "nan"


# --- Message and arguments ----------------------------------------------------------------------


def test_known_secret_value_is_redacted_from_message(capture: Capture) -> None:
    logger, stream = capture

    logger.info("request failed for https://api.example/?key=%s", _SECRET)

    assert _SECRET not in stream.getvalue()
    assert REDACTED in _single_entry(stream)["message"]


@pytest.mark.parametrize(
    ("message", "args"),
    [
        pytest.param("login %s", ({"password": "hunter2"},), id="positional-mapping"),
        pytest.param("login %(password)s", {"password": "hunter2"}, id="named-mapping"),
    ],
)
def test_sensitive_names_in_message_arguments_are_redacted(
    capture: Capture, message: str, args: object
) -> None:
    logger, stream = capture

    logger.info(message, args)

    assert "hunter2" not in stream.getvalue()


@pytest.mark.parametrize(
    ("message", "args"),
    [
        pytest.param(
            "%(password)s used %(token_count)d",
            {"password": "hunter2", "token_count": 5},
            id="redacted-value-breaks-%d",
        ),
        pytest.param(
            "pw=%(password)s n=%(n)d", {"password": "hunter2", "n": Decimal(3)}, id="decimal"
        ),
    ],
)
def test_arguments_are_withheld_rather_than_leaked_when_formatting_fails(
    capture: Capture, message: str, args: dict[str, object]
) -> None:
    logger, stream = capture

    logger.info(message, args)

    assert "hunter2" not in stream.getvalue()


def test_redacted_argument_that_breaks_formatting_withholds_all_arguments(
    capture: Capture,
) -> None:
    logger, stream = capture

    logger.info("%(password)s used %(token_count)d", {"password": "hunter2", "token_count": 5})

    assert "arguments withheld" in _single_entry(stream)["message"]


def test_unchanged_arguments_keep_their_repr(capture: Capture) -> None:
    logger, stream = capture

    logger.info("pair %r at %r", b"abc", date(2026, 12, 1))

    assert _single_entry(stream)["message"] == "pair b'abc' at datetime.date(2026, 12, 1)"


def test_mapping_logged_as_the_message_is_redacted_by_name(capture: Capture) -> None:
    logger, stream = capture

    logger.info({"password": "hunter2", "user": "alice"})

    assert "hunter2" not in stream.getvalue()
    assert "alice" in _single_entry(stream)["message"]


# --- Extras, exceptions ---------------------------------------------------------------------------


def test_sensitive_extra_is_redacted(capture: Capture) -> None:
    logger, stream = capture

    logger.info("calling provider", extra={"api_key": "visible-if-not-redacted"})

    assert _single_entry(stream)["api_key"] == REDACTED
    assert "visible-if-not-redacted" not in stream.getvalue()


def test_known_secret_value_is_redacted_from_nested_extra(capture: Capture) -> None:
    logger, stream = capture

    logger.info("payload", extra={"request": {"url": f"https://x/?k={_SECRET}", "ok": [_SECRET]}})

    assert _SECRET not in stream.getvalue()


def test_secret_str_extra_is_never_revealed(capture: Capture) -> None:
    logger, stream = capture

    logger.info("config", extra={"setting": SecretStr("hidden-value")})

    assert "hidden-value" not in stream.getvalue()


def test_secret_used_as_an_extra_field_name_is_redacted(capture: Capture) -> None:
    logger, stream = capture

    logger.info("odd", extra={_SECRET: "value"})

    assert _SECRET not in stream.getvalue()


def test_known_secret_value_is_redacted_from_exception(capture: Capture) -> None:
    logger, stream = capture

    try:
        raise RuntimeError(f"provider rejected key {_SECRET}")
    except RuntimeError:
        logger.exception("model call failed")

    entry = _single_entry(stream)
    assert "RuntimeError" in entry["exception"]
    assert _SECRET not in stream.getvalue()


def test_escaped_secret_in_exception_repr_is_redacted() -> None:
    secret = "pa'ss\\wo\"rd-42"  # noqa: S105 - synthetic value with characters repr() escapes
    stream = io.StringIO()
    handler = logging.StreamHandler(stream)
    handler.setFormatter(JsonLogFormatter(Redactor(secret_values=[secret])))
    logger = logging.getLogger("tests.structured_logging.escaped")
    logger.handlers, logger.propagate = [handler], False

    try:
        raise KeyError(secret)  # str(KeyError) is the repr, with quotes and backslashes escaped
    except KeyError:
        logger.exception("lookup failed")

    exception_text = _single_entry(stream)["exception"]
    assert REDACTED in exception_text
    assert secret not in exception_text
    assert repr(secret)[1:-1] not in exception_text


# --- Logging never crashes or leaks --------------------------------------------------------------


class _Unprintable:
    def __str__(self) -> str:
        raise RuntimeError("cannot render")

    __repr__ = __str__


def _record(message: object, args: Any) -> logging.LogRecord:
    # Records are formatted directly: pytest attaches its own capture handlers to every logger,
    # and those would trip over deliberately broken arguments before ours is checked.
    return logging.LogRecord("tests.direct", logging.INFO, __file__, 1, message, args, None)


def test_unprintable_argument_becomes_a_placeholder_and_the_rest_survives() -> None:
    output = JsonLogFormatter(Redactor(secret_values=[_SECRET])).format(
        _record("x %s %s", (_SECRET, _Unprintable()))
    )

    assert json.loads(output)["message"] == f"x {REDACTED} <unrepresentable>"
    assert _SECRET not in output


class _FailingRedactor(Redactor):
    def redact_text(self, text: str) -> str:  # noqa: ARG002 - always fails, by design
        raise RuntimeError("redactor bug")


def test_formatter_never_raises_even_if_redaction_fails() -> None:
    output = JsonLogFormatter(_FailingRedactor(secret_values=[])).format(_record("hi", None))

    entry = json.loads(output)
    assert entry["message"] == "log record could not be formatted"
    assert entry["formatting_error"] == "RuntimeError"


def test_mapping_argument_with_non_string_keys_is_formatted() -> None:
    record = _record("counts: %s", ({1: "a"},))

    entry = json.loads(JsonLogFormatter(Redactor(secret_values=[])).format(record))

    assert entry["message"] == "counts: {1: 'a'}"


def test_deeply_nested_credential_in_argument_is_not_leaked() -> None:
    deep: object = {"password": "unregistered-pw"}
    for _ in range(40):
        deep = {"x": deep}

    output = JsonLogFormatter(Redactor(secret_values=[])).format(_record("deep: %s", (deep,)))

    assert "unregistered-pw" not in output


def test_non_string_message_keeps_its_arguments() -> None:
    record = _record(Exception("hello %s"), ("world",))

    entry = json.loads(JsonLogFormatter(Redactor(secret_values=[])).format(record))

    assert entry["message"] == "hello world"


class _Creds(NamedTuple):
    user: str
    password: str


def test_named_tuple_argument_is_redacted_by_field_name() -> None:
    record = _record("c %r", (_Creds("bob", "pw-value"),))

    output = JsonLogFormatter(Redactor(secret_values=[])).format(record)

    assert "pw-value" not in output


def test_extras_starting_with_underscore_are_kept(capture: Capture) -> None:
    logger, stream = capture

    logger.info("u", extra={"_trace": 1})

    assert _single_entry(stream)["_trace"] == 1


def test_cyclic_extra_does_not_crash_the_caller(capture: Capture) -> None:
    logger, stream = capture
    cycle: dict[str, object] = {}
    cycle["self"] = cycle

    logger.info("cycle", extra={"data": cycle})

    assert _single_entry(stream)["data"] == {"self": "<cycle>"}


@pytest.fixture
def restore_root_logger() -> Iterator[None]:
    root = logging.getLogger()
    handlers, level = root.handlers[:], root.level
    yield
    root.handlers, root.level = handlers, level


@pytest.mark.usefixtures("restore_root_logger")
def test_configure_logging_installs_one_redacting_json_handler() -> None:
    stream = io.StringIO()

    configure_logging(LogLevel.WARNING, secret_values=[_SECRET], stream=stream)
    configure_logging(LogLevel.WARNING, secret_values=[_SECRET], stream=stream)  # idempotent
    logging.getLogger("tests.any").info("below threshold")
    logging.getLogger("tests.any").warning("leak %s", _SECRET)

    lines = stream.getvalue().splitlines()
    assert len(lines) == 1
    assert json.loads(lines[0])["level"] == "WARNING"
    assert _SECRET not in lines[0]


class _BrokenStream(io.StringIO):
    def write(self, text: str) -> int:  # noqa: ARG002 - signature fixed by io.StringIO
        raise BrokenPipeError("closed pipe")


class _FlushCountingStream(io.StringIO):
    flushes = 0

    def flush(self) -> None:
        self.flushes += 1
        super().flush()


@pytest.mark.usefixtures("restore_root_logger")
def test_reconfiguring_flushes_the_replaced_handler() -> None:
    first = _FlushCountingStream()
    configure_logging(LogLevel.INFO, secret_values=[], stream=first)
    flushes_before = first.flushes

    configure_logging(LogLevel.INFO, secret_values=[], stream=io.StringIO())

    assert first.flushes > flushes_before


@pytest.mark.usefixtures("restore_root_logger")
def test_broken_stderr_never_crashes_the_caller(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("sys.stderr", _BrokenStream())
    configure_logging(LogLevel.INFO, secret_values=[], stream=_BrokenStream())

    logging.getLogger("tests.any").info("hi")  # must not raise


@pytest.mark.usefixtures("restore_root_logger")
def test_handler_error_report_never_prints_message_arguments(
    capsys: pytest.CaptureFixture[str],
) -> None:
    configure_logging(LogLevel.INFO, secret_values=[], stream=_BrokenStream())

    logging.getLogger("tests.any").info("token is %s", "unregistered-secret-value")

    report = capsys.readouterr().err
    assert "unregistered-secret-value" not in report
    assert "tests.any" in report
