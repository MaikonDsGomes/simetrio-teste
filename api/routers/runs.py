# ruff: noqa: B008
from fastapi import APIRouter, Depends, Header, HTTPException, Query, Request, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from coletor.logs import event

from ..celery_app import celery_app
from ..config import settings
from ..db import get_db
from ..dependencies import current_user
from ..models import (
    AuditEvent,
    MicrosoftConnection,
    Run,
    RunItem,
    User,
    utcnow,
)
from ..schemas import RunRequest, RunResponse

router = APIRouter(prefix="/runs", tags=["execuções"])
ACTIVE = ("queued", "collecting", "analyzing", "uploading")


def _owned_run(db: Session, user_id: str, run_id: str) -> Run:
    run = db.scalar(select(Run).where(Run.id == run_id, Run.user_id == user_id))
    if run is None:
        raise HTTPException(404, "Execução não encontrada")
    event("run.read", user_id=user_id, run_id=run.id)
    return run


@router.post("", response_model=RunResponse, status_code=status.HTTP_202_ACCEPTED)
def create_run(
    payload: RunRequest,
    request: Request,
    idempotency_key: str = Header(
        ..., alias="Idempotency-Key", min_length=8, max_length=128
    ),
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
):
    old = db.scalar(
        select(Run).where(
            Run.user_id == user.id, Run.idempotency_key == idempotency_key
        )
    )
    if old:
        event("run.idempotency.reused", user_id=user.id, run_id=old.id, outcome="skipped")
        return RunResponse(
            id=old.id,
            status=old.status,
            requested_at=old.requested_at.isoformat(),
            summary=old.summary or {},
        )
    if (
        db.scalar(
            select(MicrosoftConnection.id).where(MicrosoftConnection.user_id == user.id)
        )
        is None
    ):
        raise HTTPException(
            409, "Conecte sua conta Microsoft antes de solicitar uma execução"
        )
    # Serialize run creation for a given account and keep the per-user concurrency cap meaningful.
    db.execute(select(User.id).where(User.id == user.id).with_for_update())
    old = db.scalar(
        select(Run).where(
            Run.user_id == user.id, Run.idempotency_key == idempotency_key
        )
    )
    if old:
        return RunResponse(
            id=old.id,
            status=old.status,
            requested_at=old.requested_at.isoformat(),
            summary=old.summary or {},
        )
    active_count = (
        db.scalar(
            select(func.count(Run.id)).where(
                Run.user_id == user.id, Run.status.in_(ACTIVE)
            )
        )
        or 0
    )
    if active_count >= settings.max_active_runs_per_user:
        raise HTTPException(409, "Você já possui uma execução em andamento")
    run = Run(
        user_id=user.id,
        idempotency_key=idempotency_key,
        parameters={
            "notify_email": payload.notify_email,
            "trigger": "manual",
            "recipients": [user.email],
            "request_id": getattr(request.state, "request_id", None),
        },
    )
    db.add(run)
    db.flush()
    db.add(
        AuditEvent(
            user_id=user.id, run_id=run.id, event_type="run.requested", details={}
        )
    )
    db.commit()
    request.state.run_id = run.id
    event(
        "run.requested",
        run_id=run.id,
        user_id=user.id,
        trigger="manual",
        outcome="accepted",
    )
    try:
        celery_app.send_task("api.worker.execute_run", args=[run.id])
    except Exception:  # noqa: BLE001 - broker drivers expose several transport exceptions
        run.status = "failed"
        event(
            "run.queue.failed",
            level="ERROR",
            outcome="failure",
            run_id=run.id,
            user_id=user.id,
            error_code="BROKER_UNAVAILABLE",
        )
        run.error_message = "Fila de execução indisponível; verifique Redis e o worker."
        run.completed_at = utcnow()
        db.commit()
        raise HTTPException(503, "Fila de execução indisponível")
    return RunResponse(
        id=run.id,
        status=run.status,
        requested_at=run.requested_at.isoformat(),
        summary={},
    )


@router.get("")
def list_runs(
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
    limit: int = Query(25, ge=1, le=100),
    offset: int = Query(0, ge=0),
):
    rows = db.scalars(
        select(Run)
        .where(Run.user_id == user.id)
        .order_by(Run.requested_at.desc())
        .limit(limit)
        .offset(offset)
    ).all()
    return [
        {
            "id": r.id,
            "status": r.status,
            "requested_at": r.requested_at.isoformat(),
            "completed_at": r.completed_at.isoformat() if r.completed_at else None,
            "summary": r.summary or {},
            "email_status": r.email_status,
        }
        for r in rows
    ]


@router.get("/{run_id}")
def get_run(
    run_id: str, user: User = Depends(current_user), db: Session = Depends(get_db)
):
    run = _owned_run(db, user.id, run_id)
    return {
        "id": run.id,
        "status": run.status,
        "requested_at": run.requested_at.isoformat(),
        "started_at": run.started_at.isoformat() if run.started_at else None,
        "completed_at": run.completed_at.isoformat() if run.completed_at else None,
        "summary": run.summary or {},
        "error": run.error_message,
        "email_status": run.email_status,
        "onedrive_folder_url": run.drive_folder_url,
        "artifacts": [
            {
                "kind": a.kind,
                "file_name": a.file_name,
                "web_url": a.web_url,
                "size_bytes": a.size_bytes,
            }
            for a in run.artifacts
        ],
    }


@router.post("/{run_id}/retry-delivery", status_code=status.HTTP_202_ACCEPTED)
def retry_delivery(
    run_id: str,
    request: Request,
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
):
    run = db.scalar(
        select(Run).where(Run.id == run_id, Run.user_id == user.id).with_for_update()
    )
    if run is None:
        raise HTTPException(404, "Execução não encontrada")
    output = settings.runs_dir / run.id
    if not (output / "mapeamento.xlsx").is_file():
        raise HTTPException(
            409, "A planilha local não existe; não é possível retomar apenas a entrega"
        )
    if run.status in ACTIVE:
        raise HTTPException(409, "A execução já está em andamento")
    if run.status == "completed":
        raise HTTPException(409, "A execução já foi concluída")
    run.status, run.error_message, run.completed_at = "queued", None, None
    db.add(
        AuditEvent(
            user_id=user.id,
            run_id=run.id,
            event_type="run.delivery_retry_requested",
            details={},
        )
    )
    db.commit()
    request.state.run_id = run.id
    event(
        "run.delivery.retry_requested",
        run_id=run.id,
        user_id=user.id,
        outcome="accepted",
    )
    try:
        celery_app.send_task("api.worker.execute_run", args=[run.id])
    except Exception as exc:
        run.status, run.error_message = (
            "partial",
            "Fila indisponível; tente novamente mais tarde.",
        )
        db.commit()
        raise HTTPException(503, "Fila de execução indisponível") from exc
    return {
        "id": run.id,
        "status": run.status,
        "message": "Entrega reiniciada sem repetir a coleta.",
    }


@router.get("/{run_id}/items")
def list_items(
    run_id: str,
    classification: str | None = None,
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
    limit: int = Query(100, ge=1, le=500),
    offset: int = Query(0, ge=0),
):
    _owned_run(db, user.id, run_id)
    query = select(RunItem).where(RunItem.run_id == run_id)
    if classification:
        if classification not in ("mapeado", "revisao", "descartado"):
            raise HTTPException(
                422, "classification deve ser mapeado, revisao ou descartado"
            )
        query = query.where(RunItem.classification == classification)
    items = db.scalars(query.order_by(RunItem.title).limit(limit).offset(offset)).all()
    return [
        {
            "id": i.id,
            "classification": i.classification,
            "source": i.source,
            "lot_code": i.lot_code,
            "listing_url": i.listing_url,
            "title": i.title,
            "city": i.city,
            "object": i.object_description,
            "cnj": i.cnj,
            "case_class": i.case_class,
            "auction_status": i.auction_status,
            "last_stage_date": i.last_stage_date,
            "last_stage_minimum": i.last_stage_minimum,
            "reason": i.reason,
            "source_links": i.source_links,
        }
        for i in items
    ]
