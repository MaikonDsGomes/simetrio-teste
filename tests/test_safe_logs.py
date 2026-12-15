import json
import logging
import os
import subprocess
import sys
from datetime import datetime, timedelta
from types import SimpleNamespace
from uuid import uuid4

import pytest

from api.logging_middleware import RequestLoggingMiddleware
from coletor import logs


@pytest.fixture
def log_root(tmp_path, monkeypatch):
    monkeypatch.setenv("LOG_DIR", str(tmp_path))
    monkeypatch.setenv("LOG_PSEUDONYM_KEY", "test-pseudonym-key-" + "x" * 40)
    monkeypatch.setenv("LOG_LEVEL", "INFO")
    monkeypatch.setattr(logs, "_last_cleanup", None)
    handler = logs.SafeDailyHandler()
    logger = logging.getLogger("simetrio.events")
    previous = list(logger.handlers), logger.propagate, logger.level
    logger.handlers = [handler]
    logger.propagate = False
    logger.setLevel(logging.INFO)
    monkeypatch.setattr(logs, "_configured", True)
    token = logs.bind_context(user_id=None, run_id=None, request_id=None)
    yield tmp_path
    logs.reset_context(token)
    logger.handlers, logger.propagate, logger.level = previous


def read_rows(root):
    return [
        json.loads(line)
        for file in root.rglob("*.jsonl*")
        for line in file.read_text(encoding="utf-8").splitlines()
    ]


def test_allowlist_hides_credentials_urls_personal_data_and_exceptions(
    log_root, monkeypatch
):
    secret = "super-secret-token-for-test"
    monkeypatch.setenv("GEMINI_API_KEY", secret)
    user_id = str(uuid4())
    logs.event(
        "auth.login.success",
        user_id=user_id,
        password=secret,
        authorization="Bearer " + secret,
        email="person@example.com",
        source=secret,
        route="/callback?code=" + secret,
        target_hash=logs.pseudonym("person@example.com"),
    )
    handler = logs.SafeDailyHandler()
    try:
        raise RuntimeError("mysql://user:password@host?token=" + secret)
    except RuntimeError:
        import sys

        record = logging.LogRecord(
            "httpx", logging.ERROR, "", 0, "secret %s", (secret,), sys.exc_info()
        )
        handler.emit(record)
    raw = "\n".join(p.read_text(encoding="utf-8") for p in log_root.rglob("*.jsonl*"))
    assert secret not in raw
    assert "person@example.com" not in raw
    assert "mysql://" not in raw
    assert read_rows(log_root)[0]["user_id"] == user_id


def test_middleware_keeps_identity_and_template_without_raw_url(log_root):
    user_id = str(uuid4())
    messages = []

    async def app(scope, receive, send):
        scope["state"]["user_id"] = user_id
        scope["route"] = SimpleNamespace(path="/items/{item_id}")
        await send({"type": "http.response.start", "status": 200, "headers": []})
        await send({"type": "http.response.body", "body": b"ok"})

    async def send(message):
        messages.append(message)

    async def receive():
        return {"type": "http.request", "body": b""}

    scope = {
        "type": "http",
        "method": "GET",
        "path": "/items/private-value",
        "query_string": b"token=dangerous-secret",
    }
    coroutine = RequestLoggingMiddleware(app)(scope, receive, send)
    with pytest.raises(StopIteration):
        coroutine.send(None)
    final = [r for r in read_rows(log_root) if r["event"] == "http.request.finished"][
        -1
    ]
    assert final["user_id"] == user_id
    assert final["request_id"] == dict(messages[0]["headers"])[b"x-request-id"].decode()
    assert final["metadata"]["route"] == "/items/{item_id}"
    assert "dangerous-secret" not in json.dumps(final)


def test_rotation_and_retention(log_root, monkeypatch):
    monkeypatch.setenv("LOG_MAX_FILE_MB", "1")
    old = log_root / "2000-01-01"
    old.mkdir()
    (old / "api-old.jsonl").write_text("{}\n")
    (old / "keep.txt").write_text("keep")
    logs.event("service.starting")
    current = next(log_root.rglob("*.jsonl"))
    with current.open("a") as stream:
        stream.write(" " * (1024 * 1024))
    logs.event("service.ready")
    assert not (old / "api-old.jsonl").exists()
    assert (old / "keep.txt").exists()
    assert len(list(current.parent.glob("*.jsonl*"))) == 2


def test_log_write_failure_does_not_raise(log_root, monkeypatch, capsys):
    file = log_root / "not-a-directory"
    file.write_text("occupied")
    monkeypatch.setenv("LOG_DIR", str(file))
    logs.event("run.started", outcome="started")
    output = capsys.readouterr().err
    assert "logging.write_failed" in output
    assert str(file) not in output


def test_day_rollover_and_hmac_stability(log_root, monkeypatch):
    first = datetime(2026, 12, 15, 23, 59)

    class Clock(datetime):
        current = first

        @classmethod
        def now(cls, tz=None):
            return cls.current.replace(tzinfo=tz)

    monkeypatch.setattr(logs, "datetime", Clock)
    logs.event("service.starting")
    Clock.current = first + timedelta(minutes=2)
    logs.event("service.ready")
    assert (log_root / "2026-12-15").is_dir()
    assert (log_root / "2026-12-16").is_dir()
    assert logs.pseudonym("person@example.com") == logs.pseudonym("PERSON@example.com")
    assert logs.pseudonym("person@example.com") != logs.pseudonym("other@example.com")


def test_separate_processes_write_valid_independent_files(log_root):
    code = "from coletor.logs import configure_logging,event; configure_logging('worker'); [event('run.started',count=i) for i in range(5)]"
    processes = [
        subprocess.Popen(
            [sys.executable, "-c", code],
            env={**os.environ, "LOG_DIR": str(log_root)},
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        for _ in range(2)
    ]
    for process in processes:
        assert process.wait(timeout=20) == 0
    assert len(list(log_root.rglob("worker-*.jsonl"))) == 2
    assert len(read_rows(log_root)) == 10
