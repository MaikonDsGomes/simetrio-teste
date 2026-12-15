import time
import uuid

from coletor.logs import bind_context, event, reset_context


class RequestLoggingMiddleware:
    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        request_id = str(uuid.uuid4())
        state = scope.setdefault("state", {})
        state["request_id"] = request_id
        token = bind_context(request_id=request_id, user_id=None, run_id=None)
        start = time.monotonic()
        status = 500
        event("http.request.started", outcome="started", method=scope["method"])

        async def respond(message):
            nonlocal status
            if message["type"] == "http.response.start":
                status = message["status"]
                message["headers"] = list(message.get("headers", [])) + [
                    (b"x-request-id", request_id.encode())
                ]
            await send(message)

        try:
            await self.app(scope, receive, respond)
        finally:
            route = getattr(scope.get("route"), "path", "/unmatched")
            event(
                "http.request.finished",
                level="ERROR"
                if status >= 500
                else "WARNING"
                if status >= 400
                else "INFO",
                outcome="success" if status < 400 else "failure",
                method=scope["method"],
                route=route,
                http_status=status,
                user_id=state.get("user_id"),
                run_id=state.get("run_id"),
                duration_ms=(time.monotonic() - start) * 1000,
            )
            reset_context(token)
