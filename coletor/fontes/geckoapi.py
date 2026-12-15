from __future__ import annotations

import hashlib
import json
import os
import time
from datetime import datetime
from pathlib import Path

import requests


class GeckoAPIError(RuntimeError):
    pass


class GeckoAPIStopped(GeckoAPIError):
    """The provider must not be called again for this run."""


class GeckoAPIClient:
    ENDPOINT = "https://api.geckoapi.com.br/v1/extract"
    HOST = "api.geckoapi.com.br"

    def __init__(
        self,
        *,
        cache="cache/geckoapi",
        offline=False,
        api_key=None,
        session=None,
        max_calls=0,
        force_refresh=False,
    ):
        self.cache = Path(cache)
        self.offline = offline
        self.api_key = (
            api_key if api_key is not None else os.getenv("GECKO_API_KEY", "")
        )
        self.session = session or requests.Session()
        self.last_request = 0.0
        self.calls = 0
        self.max_calls = max_calls
        self.force_refresh = force_refresh
        self.metrics = {"PLP novas": 0, "PDP novas": 0, "Cache API": 0}

    def _cache_path(self, payload):
        digest = hashlib.sha256(
            json.dumps(payload, sort_keys=True, ensure_ascii=False).encode("utf-8")
        ).hexdigest()
        return self.cache / datetime.now().strftime("%Y-%m-%d") / f"{digest}.json"

    def extract(self, payload):
        path = self._cache_path(payload)
        if path.exists() and not self.force_refresh:
            self.metrics["Cache API"] += 1
            return json.loads(path.read_text(encoding="utf-8"))
        if self.offline:
            raise FileNotFoundError(
                f"Resposta GeckoAPI ausente no cache de hoje: {payload.get('type')} página {payload.get('page', '-')}"
            )

        if not self.api_key and self.max_calls:
            raise GeckoAPIError(
                "Defina GECKO_API_KEY; canais públicos continuam disponíveis."
            )
        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
        }
        for attempt in range(3):
            delay = 2.0 - (time.monotonic() - self.last_request)
            if delay > 0:
                time.sleep(delay)
            self.last_request = time.monotonic()
            if self.calls >= self.max_calls:
                raise GeckoAPIStopped(
                    "Teto de chamadas novas atingido; candidato preservado na fila."
                )
            self.calls += 1
            self.metrics[
                "PLP novas" if payload.get("type") == "plp" else "PDP novas"
            ] += 1
            try:
                response = self.session.post(
                    self.ENDPOINT, json=payload, headers=headers, timeout=45
                )
            except requests.RequestException:
                if attempt == 2:
                    raise
                continue

            if response.status_code in (400, 401, 402, 403, 429):
                # Avoid retry loops on credit, access, or rate-limit conditions.
                self.api_key = ""
                raise GeckoAPIStopped(
                    f"GeckoAPI respondeu HTTP {response.status_code}; parei as chamadas nesta execução."
                )
            if response.status_code >= 500:
                if attempt < 2:
                    continue
                response.raise_for_status()
            response.raise_for_status()
            try:
                result = response.json()
            except ValueError as exc:
                raise GeckoAPIError(
                    "A GeckoAPI retornou uma resposta que não é JSON válido."
                ) from exc
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(
                json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8"
            )
            return result
        raise GeckoAPIError("Não foi possível completar a chamada GeckoAPI.")
