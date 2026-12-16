"""One collection per scheduled day, delivered to registered active users."""

from datetime import datetime
from zoneinfo import ZoneInfo

from sqlalchemy import select

from coletor.logs import bind_context, event

from .celery_app import celery_app
from .config import settings
from .db import SessionLocal
from .models import AuditEvent, MicrosoftConnection, Run, User


@celery_app.task(name="api.scheduler.daily_run")
def daily_run():
    event("schedule.started", outcome="started", trigger="scheduled")
    now = datetime.now(ZoneInfo("America/Sao_Paulo"))
    if now.weekday() >= 5:
        return {"status": "skipped", "reason": "weekend"}
    if not settings.scheduled_owner_email:
        event(
            "schedule.configuration.missing",
            level="ERROR",
            outcome="failure",
            error_code="SCHEDULE_OWNER_MISSING",
        )
        raise RuntimeError(
            "Configure SCHEDULED_OWNER_EMAIL no .env e conecte sua conta Microsoft"
        )
    if SessionLocal is None:
        raise RuntimeError("Configure DATABASE_URL")
    with SessionLocal() as db:
        owner = db.scalar(
            select(User)
            .where(
                User.email == settings.scheduled_owner_email, User.is_active.is_(True)
            )
            .with_for_update()
        )
        if owner is None:
            raise RuntimeError("Responsável pelo agendamento não está cadastrado/ativo")
        connection = db.scalar(
            select(MicrosoftConnection.id).where(
                MicrosoftConnection.user_id == owner.id
            )
        )
        if connection is None:
            raise RuntimeError(
                "Responsável pelo agendamento precisa conectar a conta Microsoft"
            )
        key = f"daily:{now.date().isoformat()}:0945"
        previous_key = f"daily:{now.date().isoformat()}:0730"
        run = db.scalar(
            select(Run).where(
                Run.user_id == owner.id, Run.idempotency_key.in_((key, previous_key))
            )
        )
        if run is not None:
            event(
                "schedule.duplicate", outcome="skipped", user_id=owner.id, run_id=run.id
            )
            return {"id": run.id, "status": run.status, "duplicate": True}
        emails = sorted(
            set(db.scalars(select(User.email).where(User.is_active.is_(True))).all())
        )
        run = Run(
            user_id=owner.id,
            idempotency_key=key,
            parameters={
                "trigger": "scheduled",
                "notify_email": True,
                "recipients": emails,
            },
        )
        db.add(run)
        db.flush()
        db.add(
            AuditEvent(
                user_id=owner.id,
                run_id=run.id,
                event_type="run.scheduled",
                details={
                    "recipient_count": len(emails),
                    "timezone": "America/Sao_Paulo",
                },
            )
        )
        db.commit()
        run_id = run.id
        bind_context(user_id=owner.id, run_id=run_id)
        event(
            "run.requested",
            outcome="accepted",
            trigger="scheduled",
            recipient_count=len(emails),
        )
    # Execute within the task; there is no gap between committing a run and publishing a second task.
    from .worker import execute_run

    execute_run(run_id)
    return {"id": run_id}
