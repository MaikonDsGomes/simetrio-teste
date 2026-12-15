import hashlib

from fastapi import HTTPException, Request
from redis import Redis

from coletor.logs import event, pseudonym

from .config import settings


def enforce_auth_limit(
    request: Request, identity: str, *, limit: int = 8, window_seconds: int = 600
):
    """Shared login/register throttle; Redis failure is closed to avoid bypassing limits."""
    try:
        redis = Redis.from_url(
            settings.redis_url, socket_connect_timeout=2, socket_timeout=2
        )
        client = request.client.host if request.client else "unknown"
        digest = hashlib.sha256(identity.strip().lower().encode()).hexdigest()[:24]
        keys = [f"simetrio:auth:ip:{client}", f"simetrio:auth:id:{digest}"]
        pipe = redis.pipeline(transaction=True)
        for key in keys:
            pipe.incr(key)
            pipe.expire(key, window_seconds, nx=True)
        results = pipe.execute()
        if any(results[index] > limit for index in (0, 2)):
            event(
                "auth.rate_limited",
                level="WARNING",
                outcome="blocked",
                target_hash=pseudonym(identity),
            )
            raise HTTPException(
                429,
                "Muitas tentativas. Aguarde alguns minutos e tente novamente.",
                headers={"Retry-After": str(window_seconds)},
            )
    except HTTPException:
        raise
    except Exception as exc:
        event(
            "auth.rate_limit.unavailable",
            level="ERROR",
            outcome="failure",
            error_code="REDIS_UNAVAILABLE",
        )
        raise HTTPException(503, "Proteção de autenticação indisponível") from exc
