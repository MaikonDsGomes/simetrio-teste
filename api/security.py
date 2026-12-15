from __future__ import annotations

import hashlib
import secrets
from datetime import UTC, datetime, timedelta

import bcrypt
import jwt
from cryptography.fernet import Fernet, InvalidToken

from .config import require_jwt_secret, settings


def hash_password(password: str) -> str:
    encoded = password.encode("utf-8")
    if len(encoded) > 72:
        raise ValueError("A senha deve ter no máximo 72 bytes em UTF-8 para bcrypt")
    return bcrypt.hashpw(
        encoded, bcrypt.gensalt(rounds=settings.bcrypt_rounds)
    ).decode()


def verify_password(password: str, encoded_hash: str) -> bool:
    try:
        return bcrypt.checkpw(password.encode("utf-8"), encoded_hash.encode("ascii"))
    except (ValueError, TypeError, UnicodeError):
        return False


def issue_access_token(user_id: str) -> tuple[str, datetime]:
    require_jwt_secret()
    now = datetime.now(UTC)
    expires = now + timedelta(minutes=settings.jwt_access_minutes)
    token = jwt.encode(
        {
            "sub": user_id,
            "iss": settings.jwt_issuer,
            "aud": settings.jwt_audience,
            "iat": now,
            "nbf": now,
            "exp": expires,
            "jti": secrets.token_urlsafe(16),
            "typ": "access",
        },
        settings.jwt_secret,
        algorithm="HS256",
    )
    return token, expires


def decode_access_token(token: str) -> dict:
    require_jwt_secret()
    claims = jwt.decode(
        token,
        settings.jwt_secret,
        algorithms=["HS256"],
        audience=settings.jwt_audience,
        issuer=settings.jwt_issuer,
        options={"require": ["sub", "exp", "iat", "jti", "typ"]},
    )
    if claims.get("typ") != "access":
        raise jwt.InvalidTokenError("Tipo de token inválido")
    return claims


def new_refresh_token() -> tuple[str, str, datetime]:
    token = secrets.token_urlsafe(48)
    digest = hashlib.sha256(token.encode()).hexdigest()
    expires = datetime.now(UTC).replace(tzinfo=None) + timedelta(
        days=settings.refresh_days
    )
    return token, digest, expires


def token_digest(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def encrypt_user_token_cache(value: str) -> str:
    if not settings.token_encryption_key:
        raise RuntimeError("TOKEN_ENCRYPTION_KEY precisa estar configurada")
    try:
        fernet = Fernet(settings.token_encryption_key.encode("ascii"))
    except (ValueError, UnicodeError) as exc:
        raise RuntimeError(
            "TOKEN_ENCRYPTION_KEY precisa ser uma chave Fernet válida"
        ) from exc
    return fernet.encrypt(value.encode("utf-8")).decode("ascii")


def decrypt_user_token_cache(value: str) -> str:
    if not settings.token_encryption_key:
        raise RuntimeError("TOKEN_ENCRYPTION_KEY precisa estar configurada")
    try:
        return (
            Fernet(settings.token_encryption_key.encode("ascii"))
            .decrypt(value.encode("ascii"))
            .decode("utf-8")
        )
    except (InvalidToken, ValueError, UnicodeError) as exc:
        raise RuntimeError("Cache Microsoft não pôde ser descriptografado") from exc
