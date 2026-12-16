from __future__ import annotations

import hashlib
import html
import json
from datetime import timedelta
from pathlib import Path
from urllib.parse import quote

import msal
import requests
from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from coletor.logs import event

from .config import settings
from .models import MicrosoftConnection, OAuthState, User, utcnow
from .security import decrypt_user_token_cache, encrypt_user_token_cache

GRAPH = "https://graph.microsoft.com/v1.0"
MSAL_RESERVED_SCOPES = {"openid", "profile", "offline_access"}


def _msal_scopes(scopes: list[str] | tuple[str, ...]) -> list[str]:
    """MSAL adds identity scopes itself and rejects them in explicit scope lists."""
    return [scope for scope in scopes if scope.casefold() not in MSAL_RESERVED_SCOPES]


def _configured():
    if not settings.microsoft_client_id or not settings.microsoft_client_secret:
        raise HTTPException(
            503, "Configure MICROSOFT_CLIENT_ID e MICROSOFT_CLIENT_SECRET no .env"
        )


def _client(cache=None):
    _configured()
    return msal.ConfidentialClientApplication(
        settings.microsoft_client_id,
        authority=f"https://login.microsoftonline.com/{settings.microsoft_authority}",
        client_credential=settings.microsoft_client_secret,
        token_cache=cache,
    )


def create_authorization_url(db: Session, user: User) -> str:
    db.query(OAuthState).filter(OAuthState.expires_at < utcnow()).delete()
    # Fail before sending the user to Microsoft if encrypted token persistence is not viable.
    encrypt_user_token_cache("configuration-check")
    app = _client()
    flow = app.initiate_auth_code_flow(
        scopes=_msal_scopes(settings.microsoft_scopes),
        redirect_uri=settings.microsoft_redirect_uri,
    )
    state = flow.get("state")
    if not state or "auth_uri" not in flow:
        raise HTTPException(502, "Não foi possível iniciar OAuth Microsoft")
    db.add(
        OAuthState(
            state=state,
            user_id=user.id,
            flow_json=json.dumps(flow),
            expires_at=utcnow().replace(microsecond=0) + timedelta(minutes=10),
        )
    )
    db.commit()
    return flow["auth_uri"]


def finish_authorization(db: Session, state: str, params: dict[str, str]):
    record = db.get(OAuthState, state)
    if record is None or record.expires_at < utcnow():
        if record:
            db.delete(record)
            db.commit()
        raise HTTPException(400, "Estado OAuth inválido ou expirado")
    flow = json.loads(record.flow_json)
    user_id = record.user_id
    db.delete(record)
    db.commit()
    cache = msal.SerializableTokenCache()
    result = _client(cache).acquire_token_by_auth_code_flow(flow, params)
    if "access_token" not in result:
        raise HTTPException(400, "Autorização Microsoft não concluída")
    profile = requests.get(
        f"{GRAPH}/me",
        headers={"Authorization": f"Bearer {result['access_token']}"},
        timeout=25,
    )
    if not profile.ok:
        raise HTTPException(502, "Graph não retornou o perfil Microsoft")
    data = profile.json()
    email = (data.get("mail") or data.get("userPrincipalName") or "").strip().lower()
    if not email:
        raise HTTPException(400, "Conta Microsoft não informou um e-mail utilizável")
    connection = db.scalar(
        select(MicrosoftConnection).where(MicrosoftConnection.user_id == user_id)
    )
    values = {
        "home_account_id": (result.get("id_token_claims") or {}).get("uid"),
        "tenant_id": (result.get("id_token_claims") or {}).get("tid"),
        "email": email,
        "encrypted_token_cache": encrypt_user_token_cache(cache.serialize()),
        "scopes": _msal_scopes(settings.microsoft_scopes),
        "updated_at": utcnow(),
    }
    if connection:
        for key, value in values.items():
            setattr(connection, key, value)
    else:
        db.add(MicrosoftConnection(user_id=user_id, connected_at=utcnow(), **values))
    db.commit()
    event("microsoft.connect.success", user_id=user_id)
    return email


def _access_token(connection: MicrosoftConnection) -> str:
    cache = msal.SerializableTokenCache()
    cache.deserialize(decrypt_user_token_cache(connection.encrypted_token_cache))
    app = _client(cache)
    accounts = app.get_accounts()
    if not accounts:
        event(
            "microsoft.session.unavailable",
            level="WARNING",
            outcome="failure",
            user_id=connection.user_id,
        )
        raise RuntimeError("Reconecte sua conta Microsoft para continuar")
    result = app.acquire_token_silent(
        _msal_scopes(connection.scopes), account=accounts[0]
    )
    if not result or "access_token" not in result:
        event(
            "microsoft.session.expired",
            level="WARNING",
            outcome="failure",
            user_id=connection.user_id,
        )
        raise RuntimeError("A sessão Microsoft expirou; reconecte a conta")
    if cache.has_state_changed:
        connection.encrypted_token_cache = encrypt_user_token_cache(cache.serialize())
    return result["access_token"]


def _graph_request(method: str, url: str, token: str, **kwargs):
    response = requests.request(
        method,
        url,
        headers={"Authorization": f"Bearer {token}", **kwargs.pop("headers", {})},
        timeout=60,
        **kwargs,
    )
    if not response.ok:
        raise RuntimeError(f"Microsoft Graph falhou ({response.status_code})")
    return response


def _folder(token: str, name: str, parent_id: str | None = None) -> dict:
    if parent_id:
        url = f"{GRAPH}/me/drive/items/{quote(parent_id, safe='')}/children"
    else:
        url = f"{GRAPH}/me/drive/root/children"
    next_url = url
    while next_url:
        page = _graph_request("GET", next_url, token).json()
        existing = next(
            (
                item
                for item in page.get("value", [])
                if item.get("name") == name and "folder" in item
            ),
            None,
        )
        if existing:
            return existing
        next_url = page.get("@odata.nextLink")
    payload = {"name": name, "folder": {}, "@microsoft.graph.conflictBehavior": "fail"}
    if parent_id:
        return _graph_request("POST", url, token, json=payload).json()
    return _graph_request("POST", url, token, json=payload).json()


def upload_file(
    db: Session,
    connection: MicrosoftConnection,
    run_id: str,
    path: Path,
    *,
    folder_name: str | None = None,
) -> dict:
    token = _access_token(connection)
    root = _folder(token, "Simetrio")
    auctions = _folder(token, "leiloes", root["id"])
    run_folder = _folder(token, folder_name or run_id, auctions["id"])
    if path.stat().st_size <= 4 * 1024 * 1024:
        url = f"{GRAPH}/me/drive/items/{quote(run_folder['id'], safe='')}:/{quote(path.name, safe='')}:/content"
        item = _graph_request(
            "PUT",
            url,
            token,
            data=path.read_bytes(),
            headers={"Content-Type": "application/octet-stream"},
        ).json()
    else:
        url = f"{GRAPH}/me/drive/items/{quote(run_folder['id'], safe='')}:/{quote(path.name, safe='')}:/createUploadSession"
        session = _graph_request(
            "POST",
            url,
            token,
            json={
                "item": {
                    "@microsoft.graph.conflictBehavior": "replace",
                    "name": path.name,
                }
            },
        ).json()
        upload_url, size = session["uploadUrl"], path.stat().st_size
        # Upload-session chunks are sequential and a multiple of 320 KiB.
        chunk_size = 10 * 320 * 1024
        item = None
        with path.open("rb") as stream:
            start = 0
            while chunk := stream.read(chunk_size):
                end = start + len(chunk) - 1
                response = requests.put(
                    upload_url,
                    data=chunk,
                    headers={
                        "Content-Length": str(len(chunk)),
                        "Content-Range": f"bytes {start}-{end}/{size}",
                    },
                    timeout=180,
                )
                if response.status_code not in (200, 201, 202):
                    raise RuntimeError(
                        f"Upload OneDrive falhou ({response.status_code})"
                    )
                if response.status_code in (200, 201):
                    item = response.json()
                start = end + 1
        if item is None:
            raise RuntimeError("OneDrive não confirmou o upload")
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    if not item.get("webUrl"):
        raise RuntimeError("Graph não retornou link privado do arquivo")
    return {
        "id": item["id"],
        "webUrl": item["webUrl"],
        "size": path.stat().st_size,
        "sha256": digest.hexdigest(),
        "folder_url": run_folder.get("webUrl", ""),
        "folder_id": run_folder["id"],
    }


def grant_folder_read(connection: MicrosoftConnection, folder_id: str, recipient: str):
    """Grant authenticated access before emailing a private folder link."""
    if recipient.casefold() == connection.email.casefold():
        return
    token = _access_token(connection)
    response = _graph_request(
        "POST",
        f"{GRAPH}/me/drive/items/{quote(folder_id, safe='')}/invite",
        token,
        json={
            "recipients": [{"email": recipient}],
            "roles": ["read"],
            "requireSignIn": True,
            "sendInvitation": False,
        },
    )
    permissions = response.json().get("value", [])
    if not permissions or any(item.get("error") for item in permissions):
        raise RuntimeError("Graph não confirmou permissão de leitura do destinatário")


def send_run_mail(
    connection: MicrosoftConnection,
    run_id: str,
    links: list[tuple[str, str]],
    *,
    recipient: str | None = None,
    folder_url: str = "",
) -> None:
    token = _access_token(connection)
    list_items = "".join(
        f'<li><a href="{html.escape(url, quote=True)}">{html.escape(name)}</a></li>'
        for name, url in links
    )
    body = {
        "message": {
            "subject": f"Simetrio — resultados da execução {run_id[:8]}",
            "body": {
                "contentType": "HTML",
                "content": (
                    "<p>Os resultados da análise estão disponíveis no OneDrive.</p>"
                    f'<p><a href="{html.escape(folder_url, quote=True)}">Abrir pasta da execução</a></p>'
                    f"<ul>{list_items}</ul>"
                ),
            },
            "toRecipients": [
                {"emailAddress": {"address": recipient or connection.email}}
            ],
        },
        "saveToSentItems": True,
    }
    _graph_request("POST", f"{GRAPH}/me/sendMail", token, json=body)
