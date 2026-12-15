from __future__ import annotations

import json
import os
import subprocess
import sys
from datetime import UTC
from pathlib import Path
from zoneinfo import ZoneInfo

from celery.utils.log import get_task_logger
from openpyxl import load_workbook
from sqlalchemy import delete, select

from coletor.logs import bind_context, event, pseudonym

from .celery_app import celery_app
from .config import PROJECT_ROOT, settings
from .db import SessionLocal
from .microsoft import grant_folder_read, send_run_mail, upload_file
from .models import AuditEvent, MicrosoftConnection, Run, RunArtifact, RunItem, utcnow

logger = get_task_logger(__name__)
FILES = {
    "excel": "mapeamento.xlsx",
    "pdf_mapeados": "analise_preliminar_mapeados.pdf",
    "pdf_revisao": "triagem_preliminar_revisao.pdf",
}


def drive_folder_name(run: Run) -> str:
    stamp = run.requested_at.replace(tzinfo=UTC).astimezone(
        ZoneInfo("America/Sao_Paulo")
    )
    return f"{stamp:%Y-%m-%d-%H-%M-%S}-{run.id}"


def _value(row: dict, *names: str) -> str:
    for name in names:
        value = row.get(name)
        if value is not None and str(value).strip():
            return str(value).strip()
    return ""


def _import_workbook(db, run: Run, workbook: Path):
    db.execute(delete(RunItem).where(RunItem.run_id == run.id))
    book = load_workbook(workbook, read_only=True, data_only=True)
    counts = {"mapeado": 0, "revisao": 0, "descartado": 0}
    sheets = {
        "Mapeamento": "mapeado",
        "Revisar": "revisao",
        "Descartados": "descartado",
    }
    for sheet_name, classification in sheets.items():
        if sheet_name not in book.sheetnames:
            continue
        sheet = book[sheet_name]
        rows = sheet.iter_rows(values_only=True)
        headers = [str(v).strip() if v is not None else "" for v in next(rows, ())]
        for values in rows:
            row = dict(zip(headers, values))
            if not any(v is not None and str(v).strip() for v in values):
                continue
            source_links = []
            lot_url = _value(row, "Link do lote")
            platform_urls = _value(row, "Outras plataformas (links e divergências)")
            if lot_url:
                source_links.append(lot_url)
            if platform_urls:
                source_links.append(platform_urls)
            item = RunItem(
                run_id=run.id,
                classification=classification,
                source=_value(row, "Fonte"),
                lot_code=_value(row, "Lote"),
                listing_url=_value(row, "Link do lote"),
                title=_value(row, "Imóvel"),
                city=_value(row, "Cidade"),
                object_description=_value(row, "Objeto do leilão"),
                cnj=_value(row, "Processo (CNJ)"),
                case_class=_value(row, "Classe processual"),
                auction_status=_value(row, "Status do leilão na coleta"),
                last_stage_date=_value(row, "Última praça — data anunciada"),
                last_stage_minimum=_value(row, "Lance mínimo da última praça (R$)"),
                reason=_value(
                    row,
                    "Motivo da revisão",
                    "Motivo do descarte",
                    "Observações e pendências",
                ),
                source_links=source_links,
            )
            db.add(item)
            counts[classification] += 1
    book.close()
    db.flush()
    return counts


@celery_app.task(name="api.worker.execute_run", bind=True, acks_late=True)
def execute_run(self, run_id: str):
    if SessionLocal is None:
        raise RuntimeError("DATABASE_URL não configurada")
    with SessionLocal() as db:
        run = db.get(Run, run_id)
        if run is None or run.status in ("completed", "partial"):
            return
        bind_context(
            run_id=run.id,
            user_id=run.user_id,
            request_id=run.parameters.get("request_id"),
        )
        event(
            "run.started",
            outcome="started",
            trigger=run.parameters.get("trigger", "manual"),
        )
        connection = db.scalar(
            select(MicrosoftConnection).where(
                MicrosoftConnection.user_id == run.user_id
            )
        )
        if connection is None:
            run.status, run.error_message, run.completed_at = (
                "failed",
                "Conta Microsoft desconectada.",
                utcnow(),
            )
            db.commit()
            return
        output_dir = (settings.runs_dir / run.id).resolve()
        output_dir.mkdir(parents=True, exist_ok=True)
        workbook = output_dir / FILES["excel"]
        manifest_path = output_dir / "pipeline_manifesto.json"
        try:
            run.status = "collecting"
            run.started_at = run.started_at or utcnow()
            db.add(
                AuditEvent(
                    user_id=run.user_id,
                    run_id=run.id,
                    event_type="run.started",
                    details={},
                )
            )
            db.commit()

            # Redelivery after collection resumes delivery/import without spending on a second collection.
            if not workbook.exists():
                source_config = settings.pipeline_config.resolve()
                config = json.loads(source_config.read_text(encoding="utf-8"))
                config["diretorio_saida"] = str(settings.runs_dir.resolve())
                job_config = output_dir.parent / f".{run.id}.pipeline.json"
                job_config.write_text(
                    json.dumps(config, ensure_ascii=False), encoding="utf-8"
                )
                command = [
                    sys.executable,
                    "-m",
                    "coletor.pipeline",
                    "--config",
                    str(job_config),
                    "--saida",
                    str(output_dir),
                ]
                try:
                    proc = subprocess.run(
                        command,
                        cwd=PROJECT_ROOT,
                        stdout=subprocess.DEVNULL,
                        stderr=subprocess.DEVNULL,
                        timeout=settings.max_run_seconds,
                        check=False,
                        env={
                            **os.environ,
                            "SIMETRIO_RUN_ID": run.id,
                            "SIMETRIO_USER_ID": run.user_id,
                            "SIMETRIO_REQUEST_ID": run.parameters.get("request_id")
                            or "",
                        },
                    )
                finally:
                    job_config.unlink(missing_ok=True)
                # pipeline returns 2 for partial source/AI results; output remains valid and reviewable.
                if proc.returncode not in (0, 2) or not workbook.is_file():
                    raise RuntimeError(
                        f"Pipeline indisponível ou falhou (código {proc.returncode})."
                    )

            run.status = "analyzing"
            counts = _import_workbook(db, run, workbook)
            if manifest_path.exists():
                manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
            else:
                manifest = {}
            delivery_status = (run.summary or {}).get("deliveries", {})
            run.summary = {
                "itens": counts,
                "pipeline": manifest.get("estado", "saída gerada"),
                "trigger": run.parameters.get("trigger", "manual"),
                "deliveries": delivery_status,
            }
            run.status = "uploading"
            db.commit()

            available = [
                (kind, output_dir / filename)
                for kind, filename in FILES.items()
                if (output_dir / filename).is_file()
            ]
            failures = []
            links = []
            for kind, path in available:
                try:
                    info = upload_file(
                        db, connection, run.id, path, folder_name=drive_folder_name(run)
                    )
                    run.parameters = {
                        **run.parameters,
                        "drive_folder_id": info["folder_id"],
                    }
                    run.drive_folder_url = (
                        info.get("folder_url") or run.drive_folder_url
                    )
                    artifact = db.scalar(
                        select(RunArtifact).where(
                            RunArtifact.run_id == run.id, RunArtifact.kind == kind
                        )
                    )
                    if artifact is None:
                        artifact = RunArtifact(
                            run_id=run.id,
                            kind=kind,
                            file_name=path.name,
                            drive_item_id=info["id"],
                            web_url=info["webUrl"],
                            size_bytes=info["size"],
                            sha256=info["sha256"],
                        )
                        db.add(artifact)
                    else:
                        artifact.drive_item_id, artifact.web_url = (
                            info["id"],
                            info["webUrl"],
                        )
                        artifact.size_bytes, artifact.sha256, artifact.uploaded_at = (
                            info["size"],
                            info["sha256"],
                            utcnow(),
                        )
                    links.append((path.name, info["webUrl"]))
                    db.commit()
                    event("delivery.upload.success", artifact=kind)
                except Exception:
                    event(
                        "delivery.upload.failed",
                        level="ERROR",
                        outcome="failure",
                        artifact=kind,
                        error_code="UPLOAD_FAILED",
                    )
                    db.rollback()
                    logger.exception(
                        "Falha ao transferir artefato %s para execução %s", kind, run.id
                    )
                    failures.append(
                        f"upload {kind}: falha de comunicação com OneDrive."
                    )
            expected_count = len(FILES)
            if len(links) != expected_count:
                failures.append(
                    "Um ou mais PDFs esperados não foram gerados pela execução."
                )
            notify_email = run.parameters.get("notify_email", True)
            run.email_status = "pending" if notify_email else "not_requested"
            if notify_email and links:
                recipients = run.parameters.get("recipients") or [run.user.email]
                for recipient in sorted(set(recipients)):
                    if delivery_status.get(recipient) == "accepted":
                        continue
                    try:
                        grant_folder_read(
                            connection, run.parameters["drive_folder_id"], recipient
                        )
                        event(
                            "delivery.share.success", target_hash=pseudonym(recipient)
                        )
                        send_run_mail(
                            connection,
                            run.id,
                            links,
                            recipient=recipient,
                            folder_url=run.drive_folder_url or "",
                        )
                        delivery_status[recipient] = "accepted"
                        event(
                            "delivery.email.accepted",
                            outcome="accepted",
                            target_hash=pseudonym(recipient),
                        )
                    except Exception:
                        event(
                            "delivery.email.failed",
                            level="ERROR",
                            outcome="failure",
                            target_hash=pseudonym(recipient),
                            error_code="DELIVERY_FAILED",
                        )
                        delivery_status[recipient] = "failed"
                        logger.exception(
                            "Falha de compartilhamento/e-mail da execução %s", run.id
                        )
                    run.summary = {**run.summary, "deliveries": dict(delivery_status)}
                    db.commit()
                run.email_status = (
                    "sent"
                    if all(delivery_status.get(r) == "accepted" for r in recipients)
                    else "failed"
                )
                if run.email_status == "failed":
                    failures.append(
                        "Falha de compartilhamento ou envio para um ou mais destinatários; consulte deliveries."
                    )
            elif notify_email:
                run.email_status = "failed"
            run.status = (
                "partial" if failures or len(links) != expected_count else "completed"
            )
            run.error_message = "; ".join(failures)[:4000] if failures else None
            run.completed_at = utcnow()
            db.add(
                AuditEvent(
                    user_id=run.user_id,
                    run_id=run.id,
                    event_type="run.finished",
                    details={
                        "status": run.status,
                        "items": counts,
                        "uploaded": len(links),
                    },
                )
            )
            db.commit()
            event(
                "run.finished",
                outcome="partial" if run.status == "partial" else "success",
                count=sum(counts.values()),
            )
        except Exception as exc:
            event(
                "run.failed",
                level="ERROR",
                outcome="failure",
                error_code="RUN_FAILED",
                error_type=type(exc).__name__,
            )
            db.rollback()
            run = db.get(Run, run_id)
            if run:
                run.status, run.error_message, run.completed_at = (
                    "failed",
                    "Falha interna durante a execução. Consulte os logs locais do worker.",
                    utcnow(),
                )
                db.add(
                    AuditEvent(
                        user_id=run.user_id,
                        run_id=run.id,
                        event_type="run.failed",
                        details={"error_type": type(exc).__name__},
                    )
                )
                db.commit()
            logger.exception("Falha na execução %s", run_id)
            raise
