"""Structured operational logging. External messages and exceptions are never serialized."""

from __future__ import annotations

import hashlib
import hmac
import json
import logging
import os
import re
import sys
import threading
import uuid
from contextvars import ContextVar
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

from .ambiente import carregar_ambiente

carregar_ambiente()
_context = ContextVar("log_context", default=None)
_configured = False
_origin = "pipeline"
_token = uuid.uuid4().hex[:10]
_lock = threading.RLock()
_last_cleanup = None
_META = {
    "method",
    "route",
    "source",
    "trigger",
    "attempt",
    "count",
    "recipient_count",
    "input_tokens",
    "output_tokens",
    "reserved_usd",
    "http_status",
    "model",
    "retry",
    "classification",
    "error_type",
    "step",
    "artifact",
    "target_hash",
}


def bind_context(**values):
    return _context.set({**(_context.get() or {}), **values})


def reset_context(token):
    _context.reset(token)


def pseudonym(value: str) -> str | None:
    secret = os.getenv("LOG_PSEUDONYM_KEY", "")
    if len(secret) < 32:
        return None
    return hmac.new(
        secret.encode(), value.strip().casefold().encode(), hashlib.sha256
    ).hexdigest()


def _identifier(value):
    try:
        return str(uuid.UUID(str(value)))
    except (ValueError, TypeError, AttributeError):
        return None


def _safe_metadata(values):
    result = {}
    secrets = [
        value
        for key, value in os.environ.items()
        if any(
            part in key.upper()
            for part in ("KEY", "SECRET", "TOKEN", "PASSWORD", "DATABASE_URL")
        )
        and len(value) >= 6
    ]
    for key, value in values.items():
        if key not in _META:
            continue
        if isinstance(value, (int, float, bool)):
            result[key] = value
        elif isinstance(value, str):
            if any(secret in value for secret in secrets):
                continue
            if key == "route":
                # Only router templates, never raw paths/query strings.
                if re.fullmatch(r"/[A-Za-z0-9_/{}/-]{0,160}", value):
                    result[key] = value
            elif key == "target_hash":
                if re.fullmatch(r"[a-f0-9]{64}", value):
                    result[key] = value
            elif re.fullmatch(r"[A-Za-z0-9_. -]{1,90}", value):
                result[key] = value
    return result


class SafeDailyHandler(logging.Handler):
    def emit(self, record):
        global _last_cleanup
        try:
            tz = ZoneInfo(os.getenv("LOG_TIMEZONE", "America/Sao_Paulo"))
            now = datetime.now(tz)
            root = Path(
                os.getenv("LOG_DIR", str(Path(__file__).resolve().parents[1] / "logs"))
            )
            root.mkdir(parents=True, exist_ok=True, mode=0o700)
            context = {**(_context.get() or {}), **getattr(record, "safe_context", {})}
            data = {
                "timestamp": now.isoformat(),
                "level": record.levelname,
                "event": getattr(record, "safe_event", "library.message"),
                "origin": _origin,
                "request_id": _identifier(context.get("request_id")),
                "run_id": _identifier(context.get("run_id")),
                "user_id": _identifier(context.get("user_id")),
                "action": getattr(record, "safe_event", "library.message"),
                "outcome": getattr(record, "safe_outcome", "observed"),
                "error_code": getattr(record, "safe_error", None),
                "metadata": _safe_metadata(getattr(record, "safe_metadata", {})),
            }
            duration = getattr(record, "safe_duration", None)
            if isinstance(duration, (int, float)):
                data["duration_ms"] = round(duration, 2)
            encoded = json.dumps(data, ensure_ascii=False, allow_nan=False) + "\n"
            with _lock:
                if _last_cleanup != now.date():
                    retention = max(1, int(os.getenv("LOG_RETENTION_DAYS", "30")))
                    cutoff = now.date() - timedelta(days=retention)
                    for folder in root.iterdir():
                        if folder.is_symlink() or not folder.is_dir():
                            continue
                        try:
                            day = datetime.strptime(folder.name, "%Y-%m-%d").date()
                        except ValueError:
                            continue
                        if day < cutoff:
                            for file in folder.glob("*.jsonl*"):
                                if file.is_file() and not file.is_symlink():
                                    file.unlink(missing_ok=True)
                    _last_cleanup = now.date()
                folder = root / now.strftime("%Y-%m-%d")
                folder.mkdir(exist_ok=True, mode=0o700)
                base = folder / f"{_origin}-{os.getpid()}-{_token}.jsonl"
                limit = max(1, int(os.getenv("LOG_MAX_FILE_MB", "20"))) * 1024 * 1024
                if (
                    base.exists()
                    and base.stat().st_size + len(encoded.encode()) > limit
                ):
                    base.rename(base.with_name(base.name + "." + uuid.uuid4().hex))
                fd = os.open(base, os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o600)
                with os.fdopen(fd, "a", encoding="utf-8") as stream:
                    stream.write(encoded)
        except Exception:  # noqa: BLE001 - logging must not interrupt the application
            # Never print the exception: filesystem errors can contain sensitive paths.
            sys.stderr.write('{"level":"ERROR","event":"logging.write_failed"}\n')


def configure_logging(origin="pipeline"):
    global _configured, _origin
    _origin = (
        origin if origin in {"api", "worker", "scheduler", "pipeline"} else "pipeline"
    )
    level = getattr(logging, os.getenv("LOG_LEVEL", "INFO").upper(), logging.INFO)
    handler = SafeDailyHandler()
    root = logging.getLogger()
    root.handlers = [handler]
    root.setLevel(level)
    # Prevent framework/SDK handlers from writing raw URLs, tracebacks or message bodies.
    for obj in logging.Logger.manager.loggerDict.values():
        if isinstance(obj, logging.Logger):
            obj.handlers.clear()
            obj.propagate = True
    _configured = True
    bind_context(
        request_id=os.getenv("SIMETRIO_REQUEST_ID"),
        run_id=os.getenv("SIMETRIO_RUN_ID"),
        user_id=os.getenv("SIMETRIO_USER_ID"),
    )


def event(
    name,
    *,
    level="INFO",
    outcome="success",
    error_code=None,
    duration_ms=None,
    **values,
):
    if not _configured:
        configure_logging(_origin)
    # Event/error names are controlled identifiers, never exception messages.
    if not re.fullmatch(r"[a-z][a-z0-9_.]{0,90}", name):
        name = "logging.invalid_event"
    code = (
        error_code
        if isinstance(error_code, str) and re.fullmatch(r"[A-Z0-9_]{1,80}", error_code)
        else None
    )
    context = {
        key: values.pop(key)
        for key in ("user_id", "run_id", "request_id")
        if key in values
    }
    logging.getLogger("simetrio.events").log(
        getattr(logging, level, logging.INFO),
        "event",
        extra={
            "safe_event": name,
            "safe_outcome": outcome
            if outcome
            in {
                "success",
                "failure",
                "blocked",
                "partial",
                "accepted",
                "started",
                "skipped",
            }
            else "observed",
            "safe_error": code,
            "safe_duration": duration_ms,
            "safe_context": context,
            "safe_metadata": values,
        },
    )
