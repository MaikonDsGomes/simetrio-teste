# ruff: noqa: B008
from datetime import UTC, datetime

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from coletor.logs import event, pseudonym

from ..config import settings
from ..db import get_db
from ..dependencies import current_user
from ..models import AuditEvent, RefreshToken, User, utcnow
from ..rate_limit import enforce_auth_limit
from ..schemas import Credentials, RefreshRequest, TokenResponse
from ..security import (
    hash_password,
    issue_access_token,
    new_refresh_token,
    token_digest,
    verify_password,
)

router = APIRouter(prefix="/auth", tags=["autenticação"])


def tokens_for(db: Session, user: User) -> TokenResponse:
    access, expires = issue_access_token(user.id)
    refresh, digest, expires_refresh = new_refresh_token()
    db.add(RefreshToken(token_hash=digest, user_id=user.id, expires_at=expires_refresh))
    db.commit()
    return TokenResponse(
        access_token=access, expires_at=expires.isoformat(), refresh_token=refresh
    )


@router.post("/register", response_model=TokenResponse, status_code=201)
def register(payload: Credentials, request: Request, db: Session = Depends(get_db)):
    enforce_auth_limit(request, payload.email, limit=5)
    if not settings.public_registration:
        raise HTTPException(403, "Cadastro público desativado")
    if db.scalar(select(User.id).where(User.email == payload.email)):
        raise HTTPException(409, "E-mail já cadastrado")
    user = User(email=payload.email, password_hash=hash_password(payload.password))
    db.add(user)
    db.flush()
    db.add(AuditEvent(user_id=user.id, event_type="user.registered", details={}))
    db.commit()
    event("auth.register.success", user_id=user.id)
    request.state.user_id = user.id
    return tokens_for(db, user)


@router.post("/login", response_model=TokenResponse)
def login(payload: Credentials, request: Request, db: Session = Depends(get_db)):
    enforce_auth_limit(request, payload.email)
    user = db.scalar(select(User).where(User.email == payload.email))
    if (
        user is None
        or not user.is_active
        or not verify_password(payload.password, user.password_hash)
    ):
        event(
            "auth.login.denied",
            level="WARNING",
            outcome="blocked",
            target_hash=pseudonym(payload.email),
        )
        raise HTTPException(401, "E-mail ou senha inválidos")
    user.last_login_at = utcnow()
    db.add(AuditEvent(user_id=user.id, event_type="user.login", details={}))
    db.commit()
    request.state.user_id = user.id
    event("auth.login.success", user_id=user.id)
    return tokens_for(db, user)


@router.post("/refresh", response_model=TokenResponse)
def refresh(payload: RefreshRequest, request: Request, db: Session = Depends(get_db)):
    digest = token_digest(payload.refresh_token)
    record = db.scalar(
        select(RefreshToken).where(RefreshToken.token_hash == digest).with_for_update()
    )
    now = datetime.now(UTC).replace(tzinfo=None)
    if record is None or record.revoked_at is not None or record.expires_at <= now:
        event("auth.refresh.denied", level="WARNING", outcome="blocked")
        raise HTTPException(401, "Refresh token inválido ou expirado")
    record.revoked_at = now
    user = db.get(User, record.user_id)
    if user is None or not user.is_active:
        db.commit()
        raise HTTPException(401, "Usuário inativo")
    access, expires = issue_access_token(user.id)
    new_token, new_digest, new_expiry = new_refresh_token()
    record.replaced_by = new_digest
    db.add(RefreshToken(token_hash=new_digest, user_id=user.id, expires_at=new_expiry))
    db.commit()
    event("auth.refresh.success", user_id=user.id)
    request.state.user_id = user.id
    return TokenResponse(
        access_token=access, expires_at=expires.isoformat(), refresh_token=new_token
    )


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
def logout(
    payload: RefreshRequest,
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
):
    record = db.get(RefreshToken, token_digest(payload.refresh_token))
    if record and record.user_id == user.id and record.revoked_at is None:
        record.revoked_at = utcnow()
        db.commit()
    event("auth.logout", user_id=user.id)
