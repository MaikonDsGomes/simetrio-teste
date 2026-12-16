"""Run local API tools against the isolated Docker MySQL on port 3307.

Keeps .env unchanged and never prints credentials.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

from sqlalchemy.engine import make_url

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from coletor.ambiente import carregar_ambiente


def main() -> int:
    if len(sys.argv) != 2 or sys.argv[1] not in {"api", "migrate", "worker", "beat"}:
        raise SystemExit("Uso: python scripts/run_api_local.py api|migrate|worker|beat")

    carregar_ambiente()
    raw_url = os.environ.get("DATABASE_URL", "")
    if not raw_url:
        raise SystemExit("DATABASE_URL precisa estar configurada no .env")
    url = make_url(raw_url)
    if url.drivername != "mysql+pymysql" or url.host not in {"127.0.0.1", "localhost"}:
        raise SystemExit("Este iniciador aceita apenas MySQL local com PyMySQL")
    os.environ["DATABASE_URL"] = url.set(host="127.0.0.1", port=3307).render_as_string(
        hide_password=False
    )

    mode = sys.argv[1]
    if mode == "api":
        import uvicorn

        uvicorn.run("api.app:app", host="127.0.0.1", port=8000)
    elif mode == "migrate":
        from alembic.config import CommandLine

        CommandLine().main(argv=["-c", "alembic.ini", "upgrade", "head"])
    elif mode == "worker":
        from api.celery_app import celery_app

        celery_app.worker_main(["worker", "--pool=solo", "--loglevel=INFO"])
    else:
        from api.celery_app import celery_app

        celery_app.start(["beat", "--loglevel=INFO", "--schedule", "output/scheduler/celerybeat-schedule"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
