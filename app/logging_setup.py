"""Logging for the API, the worker and the CLI (stdlib only).

LOG_FORMAT=json: one JSON object per line: ts (UTC), level, logger, message, and the request
fields when known (request_id, tenant_id, user_id = internal id, route, method, status,
duration_ms, run_id, workflow_id, activity). LOG_FORMAT=text (the default, for local work):
the same fields as key=value after the message. Both pass the message and any traceback
through app.redaction.redact. Nothing here logs request bodies, headers or file contents.
"""
import json
import logging
import os
import sys
from datetime import UTC, datetime
from typing import IO, Any

from app import log_context
from app.redaction import redact

FIELDS = ("request_id", "tenant_id", "user_id", "method", "route", "status", "duration_ms",
          "run_id", "workflow_id", "activity")
_MARK = "_balady_watch_handler"


class ContextFilter(logging.Filter):
    """Copy the request's fields (app.log_context) and Temporal's workflow info onto a record;
    fields passed with `extra=` win."""

    def filter(self, record: logging.LogRecord) -> bool:
        for key, value in log_context.current().items():
            if key in FIELDS and getattr(record, key, None) is None:
                setattr(record, key, value)
        workflow = getattr(record, "temporal_workflow", None)
        if isinstance(workflow, dict):
            if getattr(record, "workflow_id", None) is None:
                record.workflow_id = workflow.get("workflow_id")
            if getattr(record, "request_id", None) is None and workflow.get("run_id"):
                record.request_id = log_context.workflow_request_id(str(workflow["run_id"]))
        return True


def _fields(record: logging.LogRecord) -> dict[str, Any]:
    return {k: v for k in FIELDS if (v := getattr(record, k, None)) is not None}


class JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        out: dict[str, Any] = {
            "ts": datetime.fromtimestamp(record.created, UTC).isoformat(timespec="milliseconds")
            .replace("+00:00", "Z"),
            "level": record.levelname, "logger": record.name,
            "message": redact(record.getMessage()), **_fields(record)}
        if record.exc_info:
            out["exc"] = redact(self.formatException(record.exc_info))
        return json.dumps(out, ensure_ascii=False, default=str)


class TextFormatter(logging.Formatter):
    def __init__(self) -> None:
        super().__init__("%(asctime)s %(levelname)s %(name)s: %(message)s")

    def format(self, record: logging.LogRecord) -> str:
        line = super().format(record)
        extra = " ".join(f"{k}={v}" for k, v in _fields(record).items())
        return redact(f"{line} {extra}" if extra else line)


def configure_logging(stream: IO[str] | None = None) -> logging.Handler:
    """Install (or replace) the platform's handler on the root logger."""
    root = logging.getLogger()
    for old in [h for h in root.handlers if getattr(h, _MARK, False)]:
        root.removeHandler(old)
    handler = logging.StreamHandler(stream or sys.stderr)
    setattr(handler, _MARK, True)
    json_format = os.getenv("LOG_FORMAT", "text").strip().lower() == "json"
    handler.setFormatter(JsonFormatter() if json_format else TextFormatter())
    handler.addFilter(ContextFilter())
    root.addHandler(handler)
    root.setLevel(os.getenv("LOG_LEVEL", "INFO").strip().upper() or "INFO")
    # The request middleware writes one access line per request (with the request id and
    # without the query string); uvicorn's own access line would repeat it.
    logging.getLogger("uvicorn.access").setLevel(logging.WARNING)
    return handler
