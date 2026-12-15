from __future__ import annotations

import hashlib
import json
import time
from pathlib import Path
from urllib.parse import urlparse
from urllib.robotparser import RobotFileParser
from .evidencias import agora

import requests


class FonteBloqueada(RuntimeError):
    pass


class ClienteHTTP:
    def __init__(
        self,
        cache="cache",
        offline=False,
        intervalo=2.0,
        session=None,
        timeout=20,
        force_refresh=False,
    ):
        self.cache = Path(cache)
        self.offline = offline
        self.force_refresh = force_refresh
        self.intervalo = max(2.0, intervalo)
        self.session = session or requests.Session()
        self.session.headers.update(
            {"User-Agent": "SimetrioColetor/1.0 (contato via usuário; uso público)"}
        )
        self.last: dict[str, float] = {}
        self.robots: dict[str, RobotFileParser] = {}
        self.blocked: set[str] = set()
        self.timeout = timeout
        self.metrics = {"HTTP novas": 0, "Cache HTTP": 0}

    def _wait(self, host):
        gap = self.intervalo - (time.monotonic() - self.last.get(host, 0))
        if gap > 0:
            time.sleep(gap)
        self.last[host] = time.monotonic()

    def _request(self, url, *, robots=False):
        host = urlparse(url).netloc
        if host in self.blocked:
            raise FonteBloqueada(f"Fonte interrompida após bloqueio em {host}")
        for attempt in range(3):
            self._wait(host)
            try:
                self.metrics["HTTP novas"] += 1
                response = self.session.get(url, timeout=self.timeout)
                if response.status_code in (401, 403, 429):
                    self.blocked.add(host)
                    raise FonteBloqueada(
                        f"HTTP {response.status_code}; coleta interrompida para {host}"
                    )
                if robots and response.status_code in (404, 410):
                    return response
                response.raise_for_status()
                return response
            except FonteBloqueada:
                raise
            except requests.HTTPError as exc:
                # Missing/deleted documents will not reappear on an immediate
                # retry. Preserve the error and continue with other documents.
                if exc.response is not None and 400 <= exc.response.status_code < 500:
                    raise
                if attempt == 2:
                    raise
                time.sleep(1 + attempt)
            except requests.RequestException:
                if attempt == 2:
                    raise
                time.sleep(1 + attempt)
        raise AssertionError("unreachable")

    def _robots(self, url):
        p = urlparse(url)
        root = f"{p.scheme}://{p.netloc}"
        if root not in self.robots:
            day = agora().strftime("%Y-%m-%d")
            path = (
                self.cache
                / day
                / (hashlib.sha256(root.encode()).hexdigest()[:24] + ".robots.json")
            )
            if path.exists() and not self.force_refresh:
                record = json.loads(path.read_text(encoding="utf-8"))
            else:
                if self.offline:
                    raise FonteBloqueada(
                        f"robots.txt não está em cache para {root}; execução offline interrompida"
                    )
                response = self._request(root + "/robots.txt", robots=True)
                record = {
                    "status": response.status_code,
                    "texto": response.text,
                    "consultado_em": agora().isoformat(),
                }
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text(
                    json.dumps(record, ensure_ascii=False), encoding="utf-8"
                )
            parser = RobotFileParser()
            parser.set_url(root + "/robots.txt")
            # RFC 9309: 404/410 indicates unavailable policy, not a prohibition.
            parser.parse(
                [] if record["status"] in (404, 410) else record["texto"].splitlines()
            )
            self.robots[root] = parser
        if not self.robots[root].can_fetch(self.session.headers["User-Agent"], url):
            raise FonteBloqueada(f"robots.txt não permite a URL: {url}")

    def get(self, url, *, force_refresh=False):
        return self._get_cached(
            url, ".html", check_robots=True, force_refresh=force_refresh
        )

    def get_json_api(self, url):
        import json

        body, _ = self._get_cached(url, ".json", check_robots=False)
        return json.loads(body)

    def post_publico(self, url, dados, *, force_refresh=False):
        """Submit an observed public search form; no authentication or captcha."""
        signature = json.dumps([url, dados], sort_keys=True, ensure_ascii=False)
        path = (
            self.cache
            / agora().strftime("%Y-%m-%d")
            / (hashlib.sha256(signature.encode()).hexdigest() + ".html")
        )
        if path.exists() and not (self.force_refresh or force_refresh):
            self.metrics["Cache HTTP"] += 1
            return path.read_text(encoding="utf-8"), str(path)
        if self.offline:
            raise FileNotFoundError("Formulário público ausente no cache")
        self._robots(url)
        host = urlparse(url).netloc
        if host in self.blocked:
            raise FonteBloqueada(f"Fonte interrompida em {host}")
        self._wait(host)
        self.metrics["HTTP novas"] += 1
        response = self.session.post(url, data=dados, timeout=self.timeout)
        if response.status_code in (401, 403, 429):
            self.blocked.add(host)
            raise FonteBloqueada(
                f"HTTP {response.status_code}; formulário público interrompido"
            )
        response.raise_for_status()
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(response.text, encoding="utf-8")
        return response.text, str(path)

    def _get_cached(self, url, suffix, *, check_robots, force_refresh=False):
        day = agora().strftime("%Y-%m-%d")
        name = hashlib.sha256(url.encode()).hexdigest() + suffix
        path = self.cache / day / name
        if path.exists() and not (self.force_refresh or force_refresh):
            self.metrics["Cache HTTP"] += 1
            return path.read_text(encoding="utf-8"), str(path)
        if self.offline:
            raise FileNotFoundError(f"Sem cache offline para {url}")
        if check_robots:
            self._robots(url)
        response = self._request(url)
        if suffix == ".json":
            response.json()
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(response.text, encoding="utf-8")
        return response.text, str(path)

    def download(self, url):
        day = agora().strftime("%Y-%m-%d")
        name = hashlib.sha256(url.encode()).hexdigest() + ".pdf"
        path = self.cache / day / name
        if path.exists() and not self.force_refresh:
            self.metrics["Cache HTTP"] += 1
            return str(path)
        if self.offline:
            raise FileNotFoundError(f"Sem PDF em cache offline: {url}")
        self._robots(url)
        response = self._request(url)
        if not response.content.startswith(b"%PDF"):
            raise ValueError(f"Conteúdo não identificado como PDF: {url}")
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(response.content)
        return str(path)
