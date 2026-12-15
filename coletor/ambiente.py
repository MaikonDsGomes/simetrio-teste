"""Credenciais locais carregadas sem registrar valores secretos."""

from pathlib import Path

from dotenv import load_dotenv

ENV_PROJETO = Path(__file__).resolve().parents[1] / ".env"


def carregar_ambiente(path=None):
    """Carrega o .env do projeto; o ambiente do processo tem precedência."""
    return load_dotenv(
        dotenv_path=Path(path) if path is not None else ENV_PROJETO,
        override=False,
        interpolate=False,
        encoding="utf-8-sig",
    )
