from datetime import datetime
from types import SimpleNamespace
from unittest.mock import Mock

from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker

from api import microsoft, scheduler, worker
from api.celery_app import celery_app
from api.db import Base
from api.models import MicrosoftConnection, Run, User
from api.worker import drive_folder_name


def test_folder_names_use_sao_paulo_time_and_unique_run_id():
    first = SimpleNamespace(requested_at=datetime(2026, 12, 15, 10, 30), id="run-one")
    second = SimpleNamespace(requested_at=first.requested_at, id="run-two")
    assert drive_folder_name(first) == "2026-12-15-07-30-00-run-one"
    assert drive_folder_name(first) != drive_folder_name(second)
    assert drive_folder_name(first) == drive_folder_name(first)


def test_schedule_weekdays_at_0945_sao_paulo():
    entry = celery_app.conf.beat_schedule["leiloes-dias-uteis-0945"]
    assert entry["schedule"].hour == {9}
    assert entry["schedule"].minute == {45}
    assert entry["schedule"].day_of_week == {1, 2, 3, 4, 5}
    assert celery_app.conf.timezone == "America/Sao_Paulo"


def test_msal_scopes_exclude_reserved_identity_scopes():
    assert microsoft._msal_scopes(
        ("openid", "profile", "offline_access", "User.Read", "Files.ReadWrite", "Mail.Send")
    ) == ["User.Read", "Files.ReadWrite", "Mail.Send"]


def test_mail_targets_registered_recipient_and_includes_folder(monkeypatch):
    request = Mock()
    monkeypatch.setattr(microsoft, "_access_token", lambda _: "mock-token")
    monkeypatch.setattr(microsoft, "_graph_request", request)
    connection = SimpleNamespace(email="sender@example.com")
    microsoft.send_run_mail(
        connection,
        "run-id",
        [("mapeamento.xlsx", "https://drive/file")],
        recipient="registered@example.com",
        folder_url="https://drive/folder",
    )
    payload = request.call_args.kwargs["json"]["message"]
    assert payload["toRecipients"] == [
        {"emailAddress": {"address": "registered@example.com"}}
    ]
    assert "https://drive/folder" in payload["body"]["content"]


def test_folder_permission_is_authenticated_and_read_only(monkeypatch):
    request = Mock(
        return_value=SimpleNamespace(json=lambda: {"value": [{"id": "permission"}]})
    )
    monkeypatch.setattr(microsoft, "_access_token", lambda _: "mock-token")
    monkeypatch.setattr(microsoft, "_graph_request", request)
    microsoft.grant_folder_read(
        SimpleNamespace(email="sender@example.com"),
        "folder-id",
        "recipient@example.com",
    )
    payload = request.call_args.kwargs["json"]
    assert payload["roles"] == ["read"]
    assert payload["requireSignIn"] is True
    assert payload["sendInvitation"] is False


def test_daily_run_collects_once_for_all_active_users(monkeypatch):
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    session = sessionmaker(engine, expire_on_commit=False)
    with session() as db:
        owner = User(email="owner@example.com", password_hash="mock")
        db.add_all(
            [
                owner,
                User(email="recipient@example.com", password_hash="mock"),
                User(
                    email="inactive@example.com", password_hash="mock", is_active=False
                ),
            ]
        )
        db.flush()
        db.add(
            MicrosoftConnection(
                user_id=owner.id,
                email=owner.email,
                encrypted_token_cache="mock",
                scopes=[],
            )
        )
        db.commit()

    class Tuesday(datetime):
        @classmethod
        def now(cls, tz=None):
            return datetime(2026, 12, 15, 7, 30, tzinfo=tz)

    execute = Mock()
    monkeypatch.setattr(scheduler, "datetime", Tuesday)
    monkeypatch.setattr(
        scheduler,
        "settings",
        SimpleNamespace(scheduled_owner_email="owner@example.com"),
    )
    monkeypatch.setattr(scheduler, "SessionLocal", session)
    monkeypatch.setattr(worker, "execute_run", execute)
    first = scheduler.daily_run()
    second = scheduler.daily_run()
    assert second["id"] == first["id"]
    assert second["duplicate"] is True
    execute.assert_called_once_with(first["id"])
    with session() as db:
        run = db.scalar(select(Run))
        assert run.parameters["trigger"] == "scheduled"
        assert run.parameters["recipients"] == [
            "owner@example.com",
            "recipient@example.com",
        ]
    engine.dispose()
