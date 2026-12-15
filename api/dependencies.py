# ruff: noqa: B008
import jwt
from fastapi import Depends, HTTPException, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from coletor.logs import bind_context, event

from .db import get_db
from .models import User
from .security import decode_access_token

bearer = HTTPBearer(auto_error=False)


def current_user(
    request: Request,
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer),
    db: Session = Depends(get_db),
) -> User:
    if credentials is None:
        event("auth.token.missing", level="WARNING", outcome="blocked")
        raise HTTPException(
            401, "Autenticação JWT obrigatória", headers={"WWW-Authenticate": "Bearer"}
        )
    try:
        claims = decode_access_token(credentials.credentials)
    except jwt.PyJWTError:
        event(
            "auth.token.invalid",
            level="WARNING",
            outcome="blocked",
            error_code="INVALID_TOKEN",
        )
        raise HTTPException(
            401, "Token inválido ou expirado", headers={"WWW-Authenticate": "Bearer"}
        )
    user = db.get(User, claims["sub"])
    if user is None or not user.is_active:
        event("auth.user.denied", level="WARNING", outcome="blocked")
        raise HTTPException(401, "Usuário inativo ou inexistente")
    request.state.user_id = user.id
    bind_context(user_id=user.id)
    return user
