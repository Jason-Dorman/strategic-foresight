"""Structured JSON logging with secret redaction (spec 15, CLAUDE.md invariant 11).

Each log entry is one strict-JSON object per line: a UTC ISO 8601 ``timestamp``, ``level``,
``logger``, ``message``, every ``extra`` field, and ``exception``/``stack`` when present. An extra
named like a standard field is kept under a suffixed key (``level#2``) rather than dropped.

Redaction (rules in :mod:`foresight_engine.core.redaction`) is applied to:

* ``extra`` fields and a non-string message (a mapping, model or exception), by name and value;
* ``%``-style message arguments, *before* they are interpolated. An argument is replaced only
  when redaction altered it, so ordinary arguments keep their ``%r`` form. If interpolation
  fails for any reason (e.g. a replaced argument no longer fits ``%d``, or an argument cannot be
  printed), the arguments are withheld rather than falling back to the raw values;
* the final message text, exception tracebacks and stack traces, by value.

Logging never crashes the caller and never leaks through its own error paths: a record that
cannot be formatted becomes a minimal entry naming the error, and the handler's error report
omits the message and its arguments and never raises.
"""

import json
import logging
import sys
from collections.abc import Iterable, Mapping
from contextlib import suppress
from datetime import UTC, datetime
from typing import Any, TextIO

from foresight_engine.core.redaction import Redactor, unique_key, was_altered
from foresight_engine.core.settings import LogLevel

_STANDARD_RECORD_ATTRIBUTES = frozenset(logging.makeLogRecord({}).__dict__) | {"message", "asctime"}
_FORMAT_FAILURE = "log record could not be formatted"


def _timestamp(record: logging.LogRecord) -> str:
    return datetime.fromtimestamp(record.created, tz=UTC).isoformat()


def _prefer_redacted(raw: object, redacted: object) -> object:
    """Keep ``raw`` (and its ``%r`` form) unless redaction hid or skipped something in it."""
    return redacted if was_altered(redacted) else raw


class JsonLogFormatter(logging.Formatter):
    """Formats each record as one redacted, strict-JSON object. Never raises."""

    def __init__(self, redactor: Redactor) -> None:
        super().__init__()
        self._redactor = redactor

    def format(self, record: logging.LogRecord) -> str:
        try:
            return self._format(record)
        except Exception as error:  # logging must never fail, and never leak the raw record
            return json.dumps(
                {
                    "timestamp": _timestamp(record),
                    "level": record.levelname,
                    "logger": record.name,
                    "message": _FORMAT_FAILURE,
                    "formatting_error": type(error).__name__,
                }
            )

    def _format(self, record: logging.LogRecord) -> str:
        entry: dict[str, object] = {
            "timestamp": _timestamp(record),
            "level": record.levelname,
            "logger": record.name,
            "message": self._redactor.redact_text(self._message(record)),
        }
        if record.exc_info:
            entry["exception"] = self._redactor.redact_text(self.formatException(record.exc_info))
        if record.stack_info:
            entry["stack"] = self._redactor.redact_text(self.formatStack(record.stack_info))
        for key, value in self._redacted_extras(record).items():
            entry[unique_key(key, entry)] = value
        return json.dumps(entry, default=str, allow_nan=False)

    def _message(self, record: logging.LogRecord) -> str:
        """The interpolated message, with arguments redacted before interpolation."""
        template = (
            record.msg if isinstance(record.msg, str) else str(self._redactor.redact(record.msg))
        )
        if not record.args:
            return template
        try:
            return template % self._safe_args(record.args)
        except Exception as error:  # never fall back to the raw arguments
            return f"{template} [arguments withheld: {type(error).__name__}]"

    def _safe_args(self, args: tuple[object, ...] | Mapping[Any, object]) -> object:
        if isinstance(args, Mapping):
            return {key: self._safe_named_arg(str(key), value) for key, value in args.items()}
        return tuple(self._safe_positional_arg(value) for value in args)

    def _safe_positional_arg(self, value: object) -> object:
        return _prefer_redacted(value, self._redactor.redact(value))

    def _safe_named_arg(self, name: str, value: object) -> object:
        return _prefer_redacted(value, self._redactor.redact_named(name, value))

    def _redacted_extras(self, record: logging.LogRecord) -> dict[str, object]:
        extras = {
            key: value
            for key, value in record.__dict__.items()
            if key not in _STANDARD_RECORD_ATTRIBUTES
        }
        redacted = self._redactor.redact(extras)  # as a mapping: key names are scanned too
        return redacted if isinstance(redacted, dict) else {}


class _SafeStreamHandler(logging.StreamHandler[TextIO]):
    """A stream handler whose error report omits the message and arguments, and never raises."""

    def handleError(self, record: logging.LogRecord) -> None:  # noqa: N802 - stdlib override
        if not (logging.raiseExceptions and sys.stderr):
            return
        # Like the stdlib, reporting a logging error must never crash the caller.
        with suppress(Exception):
            sys.stderr.write(
                f"--- Logging error: a record from logger {record.name!r} could not be "
                "written; its message and arguments are withheld ---\n"
            )


def configure_logging(
    level: LogLevel, secret_values: Iterable[str], stream: TextIO | None = None
) -> None:
    """Route all logging through one redacting JSON handler. Safe to call more than once.

    Handlers installed by an earlier call are flushed and closed; their streams stay open,
    because they belong to the caller.
    """
    handler = _SafeStreamHandler(stream if stream is not None else sys.stderr)
    handler.setFormatter(JsonLogFormatter(Redactor(secret_values)))
    root = logging.getLogger()
    for previous in root.handlers:
        if isinstance(previous, _SafeStreamHandler):
            previous.flush()
            previous.close()
    root.handlers = [handler]
    root.setLevel(level.value)
