"""Create local-only API and MySQL secrets without printing their values."""

from __future__ import annotations

import secrets
from pathlib import Path

from cryptography.fernet import Fernet

ROOT = Path(__file__).resolve().parents[1]
ENV_FILE = ROOT / ".env"


def main() -> int:
    if not ENV_FILE.exists():
        raise SystemExit("Arquivo .env ausente. Copie .env.example para .env primeiro.")

    lines = ENV_FILE.read_text(encoding="utf-8-sig").splitlines()
    values: dict[str, str] = {}
    positions: dict[str, int] = {}
    for index, line in enumerate(lines):
        stripped = line.strip()
        if not stripped or stripped.startswith("#") or "=" not in line:
            continue
        name, value = line.split("=", 1)
        values[name.strip()] = value.strip().strip("\"'")
        positions[name.strip()] = index

    generated: list[str] = []

    def set_if_missing(name: str, value: str) -> None:
        current = values.get(name, "")
        if current and "CHANGE_ME" not in current:
            return
        values[name] = value
        if name in positions:
            lines[positions[name]] = f"{name}={value}"
        else:
            positions[name] = len(lines)
            lines.append(f"{name}={value}")
        generated.append(name)

    set_if_missing("MYSQL_PASSWORD", secrets.token_urlsafe(36))
    set_if_missing("MYSQL_ROOT_PASSWORD", secrets.token_urlsafe(36))
    set_if_missing("JWT_SECRET_KEY", secrets.token_hex(48))
    set_if_missing("LOG_PSEUDONYM_KEY", secrets.token_hex(48))
    set_if_missing("TOKEN_ENCRYPTION_KEY", Fernet.generate_key().decode("ascii"))
    mysql_user = values.get("MYSQL_USER") or "simetrio"
    mysql_database = values.get("MYSQL_DATABASE") or "simetrio"
    set_if_missing(
        "DATABASE_URL",
        "mysql+pymysql://"
        + mysql_user
        + ":"
        + values["MYSQL_PASSWORD"]
        + "@127.0.0.1:3306/"
        + mysql_database
        + "?charset=utf8mb4",
    )

    ENV_FILE.write_text("\n".join(lines).rstrip() + "\n", encoding="utf-8")
    if generated:
        print(
            "Segredos locais inicializados (valores ocultos): " + ", ".join(generated)
        )
    else:
        print("Segredos já estavam configurados; nenhum valor foi alterado.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
