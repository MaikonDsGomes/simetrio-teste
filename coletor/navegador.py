"""Navegação pública normal, sem login, alteração de identidade ou solução de captcha."""

import hashlib
import os
from pathlib import Path
from urllib.parse import urlsplit
from urllib.robotparser import RobotFileParser

from .evidencias import agora
from .http import FonteBloqueada


class NavegadorPublico:
    def __init__(self, http, hosts=None):
        if http.offline:
            raise ValueError("Navegador exige execução online")
        try:
            from playwright.sync_api import sync_playwright
        except ImportError:
            raise RuntimeError(
                "Instale requirements-navegador.txt e execute python -m playwright install chromium"
            ) from None
        self.http = http
        self.hosts = set(hosts or {"www.megaleiloes.com.br", "megaleiloes.com.br"})
        allowed = {
            "www.megaleiloes.com.br",
            "megaleiloes.com.br",
            "www.portalzuk.com.br",
            "portalzuk.com.br",
            "www.leje.com.br",
            "leje.com.br",
            "www.d1lance.com.br",
            "d1lance.com.br",
            "www.leilaoimovel.com.br",
            "leilaoimovel.com.br",
        }
        if not self.hosts or not self.hosts <= allowed:
            raise ValueError("Domínio não autorizado para coleta pública")
        os.environ.setdefault(
            "PLAYWRIGHT_BROWSERS_PATH",
            str(Path(__file__).parents[1] / ".tools" / "ms-playwright"),
        )
        self.playwright = sync_playwright().start()
        try:
            channel = os.getenv("MEGA_BROWSER_CHANNEL")
            if (
                not channel
                and Path(
                    "C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe"
                ).exists()
            ):
                channel = "msedge"
            self.browser = self.playwright.chromium.launch(
                headless=True,
                **(
                    {"channel": channel}
                    if channel
                    else {"executable_path": self.playwright.chromium.executable_path}
                ),
            )
        except Exception:
            self.playwright.stop()
            raise
        self.context = self.browser.new_context()
        self.page = self.context.new_page()
        self.rules = {}
        self.blocked = set()

    def _abrir(self, url):
        host = urlsplit(url).netloc
        if host in self.blocked:
            raise FonteBloqueada(f"Navegador interrompido após bloqueio em {host}")
        self.http._wait(host)
        self.http.metrics["HTTP novas"] += 1
        response = self.page.goto(url, wait_until="domcontentloaded", timeout=30000)
        final = urlsplit(self.page.url)
        if final.hostname not in self.hosts or any(
            p in final.path.lower() for p in ("/login", "/entrar", "/autentica")
        ):
            self.blocked.add(host)
            raise FonteBloqueada(
                "Redirecionamento fora do portal público ou para autenticação"
            )
        if response is None or response.status in {401, 403, 429}:
            self.blocked.add(host)
            raise FonteBloqueada(
                f"Navegador HTTP {response.status if response else 'sem resposta'}: {url}"
            )
        return response

    def get(self, url):
        parts = urlsplit(url)
        if (
            parts.scheme != "https"
            or parts.hostname not in self.hosts
            or parts.username
            or parts.password
        ):
            raise ValueError("Navegação limitada aos domínios públicos autorizados")
        root = f"{parts.scheme}://{parts.netloc}"
        if root not in self.rules:
            response = self._abrir(root + "/robots.txt")
            policy = RobotFileParser()
            if response.status in {404, 410}:
                policy.parse([])
            elif response.ok:
                if "text/html" in response.headers.get("content-type", "").lower():
                    raise FonteBloqueada(
                        "robots.txt retornou HTML; confirmar acesso público antes de coletar"
                    )
                policy.parse(self.page.locator("body").inner_text().splitlines())
            else:
                raise FonteBloqueada(
                    f"Não foi possível verificar robots.txt: HTTP {response.status}"
                )
            self.rules[root] = policy
        agent = self.page.evaluate("navigator.userAgent")
        if not self.rules[root].can_fetch(agent, url):
            raise FonteBloqueada(f"robots.txt não permite a coleta: {url}")
        response = self._abrir(url)
        if not response.ok:
            raise RuntimeError(f"Navegador HTTP {response.status}: {url}")
        self.page.wait_for_timeout(1500)
        text = self.page.locator("body").inner_text()
        if (
            any(
                marker in text.casefold()
                for marker in (
                    "verify you are human",
                    "verifique que você é humano",
                    "just a moment...",
                    "confirme que você é humano",
                )
            )
            or self.page.locator(
                'iframe[src*="captcha"], iframe[src*="challenges.cloudflare.com"]'
            ).count()
        ):
            self.blocked.add(parts.netloc)
            raise FonteBloqueada(
                "Verificação humana encontrada; coleta automática interrompida"
            )
        # Allow a short, bounded render period for the ordinary application JS.
        html = self.page.content()
        target = (
            self.http.cache
            / agora().strftime("%Y-%m-%d")
            / ("browser-" + hashlib.sha256(url.encode()).hexdigest() + ".html")
        )
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(html, encoding="utf-8")
        return html, str(target)

    def close(self):
        try:
            self.context.close()
            self.browser.close()
        finally:
            self.playwright.stop()
