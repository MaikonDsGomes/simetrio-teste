from celery import Celery
from celery.schedules import crontab
from celery.signals import setup_logging, task_postrun, task_prerun

from coletor.logs import bind_context, configure_logging, reset_context

from .config import settings

celery_app = Celery(
    "simetrio_api", broker=settings.redis_url, backend=settings.redis_url
)
celery_app.conf.update(
    task_serializer="json",
    result_serializer="json",
    accept_content=["json"],
    task_track_started=True,
    task_acks_late=True,
    worker_prefetch_multiplier=1,
    timezone="America/Sao_Paulo",
    enable_utc=True,
    broker_transport_options={"visibility_timeout": settings.max_run_seconds + 1200},
    beat_schedule={
        "leiloes-dias-uteis-0730": {
            "task": "api.scheduler.daily_run",
            "schedule": crontab(hour=7, minute=30, day_of_week="1-5"),
            "options": {"expires": 3600},
        }
    },
    task_time_limit=settings.max_run_seconds + 600,
    task_soft_time_limit=settings.max_run_seconds,
)
celery_app.conf.imports = ("api.worker", "api.scheduler")


@setup_logging.connect
def setup_safe_logging(**kwargs):
    import sys

    configure_logging("scheduler" if "beat" in sys.argv else "worker")


@task_prerun.connect
def clear_task_context(task=None, **kwargs):
    if task is not None:
        task.request.safe_log_token = bind_context(
            request_id=None, run_id=None, user_id=None
        )


@task_postrun.connect
def restore_task_context(task=None, **kwargs):
    token = getattr(task.request, "safe_log_token", None) if task else None
    if token is not None:
        reset_context(token)
