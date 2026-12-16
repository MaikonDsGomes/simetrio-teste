"""Diagnose local Microsoft authorization setup without printing secrets or URLs."""

from pathlib import Path
import sys
import traceback

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from api.config import settings  # noqa: E402
from api.microsoft import _client, _msal_scopes  # noqa: E402


try:
    _client().initiate_auth_code_flow(
        scopes=_msal_scopes(settings.microsoft_scopes),
        redirect_uri=settings.microsoft_redirect_uri,
    )
    print("authorization_flow=ok")
except Exception as exc:
    print(f"error_type={type(exc).__name__}")
    print(f"reserved_scope_error={'reserved' in str(exc).casefold()}")
    print(
        "trace="
        + " | ".join(
            f"{entry.name}:{entry.lineno}"
            for entry in traceback.extract_tb(exc.__traceback__)[-5:]
        )
    )
    raise SystemExit(1)
