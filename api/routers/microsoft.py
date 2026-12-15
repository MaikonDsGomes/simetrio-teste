# ruff: noqa: B008
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from coletor.logs import event

from ..db import get_db
from ..dependencies import current_user
from ..microsoft import create_authorization_url, finish_authorization
from ..models import MicrosoftConnection, OAuthState, User

router = APIRouter(prefix="/microsoft", tags=["Microsoft Graph"])


@router.get("/connect")
def connect(user: User = Depends(current_user), db: Session = Depends(get_db)):
    event("microsoft.connect.started", outcome="started", user_id=user.id)
    return {"authorization_url": create_authorization_url(db, user)}


@router.get("/callback")
def callback(
    state: str = Query(...),
    code: str | None = None,
    error: str | None = None,
    db: Session = Depends(get_db),
):
    if error:
        event("microsoft.connect.denied", level="WARNING", outcome="blocked")
        db.query(OAuthState).filter(OAuthState.state == state).delete()
        db.commit()
        raise HTTPException(400, "Autorização Microsoft cancelada ou negada")
    if not code:
        raise HTTPException(400, "Código OAuth ausente")
    try:
        email = finish_authorization(db, state, {"code": code, "state": state})
    except HTTPException:
        event("microsoft.connect.failed", level="WARNING", outcome="failure")
        raise
    except Exception as exc:
        event(
            "microsoft.connect.failed",
            level="ERROR",
            outcome="failure",
            error_code="OAUTH_FAILED",
        )
        raise HTTPException(
            400, "Não foi possível concluir a conexão Microsoft"
        ) from exc
    return {
        "connected": True,
        "email": email,
        "message": "Conta Microsoft conectada. Você pode fechar esta janela.",
    }


@router.get("/status")
def status(user: User = Depends(current_user), db: Session = Depends(get_db)):
    connection = db.query(MicrosoftConnection).filter_by(user_id=user.id).one_or_none()
    if not connection:
        return {"connected": False}
    return {
        "connected": True,
        "email": connection.email,
        "connected_at": connection.connected_at.isoformat(),
    }


@router.delete("/disconnect", status_code=204)
def disconnect(user: User = Depends(current_user), db: Session = Depends(get_db)):
    db.query(MicrosoftConnection).filter_by(user_id=user.id).delete()
    db.query(OAuthState).filter_by(user_id=user.id).delete()
    db.commit()
    event("microsoft.disconnect", user_id=user.id)
