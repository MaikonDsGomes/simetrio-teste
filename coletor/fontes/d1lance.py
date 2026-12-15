"""Coleta pública do catálogo de leilões judiciais da D1Lance."""

import hashlib
import re
import time
from datetime import datetime
from decimal import Decimal
from urllib.parse import urljoin, urlsplit

from bs4 import BeautifulSoup

from ..evidencias import agora, registrar
from ..filtros import CORTE
from ..modelos import Lote, Praca
from .base import Fonte


def _money(text):
    match = re.search(r"R\$\s*([\d.]+,\d{2})", text or "")
    return Decimal(match[1].replace(".", "").replace(",", ".")) if match else None


def _date(text):
    match = re.search(r"(\d{2}/\d{2}/\d{4})(?:\s*(?:às|as)?\s*(\d{2})(?:h|:)(\d{2}))?", text or "", re.I)
    return datetime.strptime(f"{match[1]} {match[2] or '00'}:{match[3] or '00'}", "%d/%m/%Y %H:%M") if match else None


def _rounds(text):
    headers = list(re.finditer(r"(?i)([1-9])[ºª°]?\s*(?:leilão|praça)", text))
    if not headers:
        unique = re.search(r"(?i)leilão único(.{0,350})", text, re.S)
        return [Praca(1, _date(unique[1]), _money(unique[1]))] if unique else []
    result = []
    for index, header in enumerate(headers):
        block = text[header.end():headers[index + 1].start() if index + 1 < len(headers) else len(text)]
        dates = list(re.finditer(r"\d{2}/\d{2}/\d{4}(?:\s*(?:às|as)?\s*\d{2}(?:h|:)\d{2})?", block, re.I))
        # The card lists the opening and closing of each auction stage. For
        # status decisions, the closing date determines whether it is still live.
        auction_date = _date(dates[-1][0]) if dates else None
        result.append(Praca(int(header[1]), auction_date, _money(block)))
    return result


class D1Lance(Fonte):
    nome = "D1Lance"
    HOSTS = {"d1lance.com.br", "www.d1lance.com.br"}
    LISTING = "https://d1lance.com.br/index.php/tj-sp"
    CRAWL_DELAY = 20

    def __init__(self, http, limite=None, *, paginas=25, url_busca=None, navegador=False):
        super().__init__(http, limite, paginas=paginas)
        self.url_busca = url_busca or self.LISTING
        self.cards = {}
        self._last_request = None
        self.navegador = navegador and not http.offline
        self.browser = None
        self.metrics = {"Páginas D1Lance": 0, "Anúncios D1Lance": 0, "Detalhes D1Lance": 0, "Pausa robots D1Lance (s)": self.CRAWL_DELAY, "Modo D1Lance": "Navegador normal" if self.navegador else "HTTP"}

    def close(self):
        if self.browser:
            self.browser.close()
            self.browser = None

    def _get(self, url):
        parts = urlsplit(url)
        if parts.hostname not in self.HOSTS or parts.scheme != "https":
            raise ValueError("URL D1Lance fora do domínio público autorizado")
        # robots.txt declares Crawl-delay: 20. Enforce that interval on uncached
        # content requests; check policy separately before waiting.
        if self.navegador:
            if self.browser is None:
                from ..navegador import NavegadorPublico

                self.browser = NavegadorPublico(self.http, self.HOSTS)
                root = f"https://{parts.netloc}"
                self.browser.get(root + "/robots.txt")
                self._last_request = time.monotonic()
        else:
            self.http._robots(url)
        cache = self.http.cache / agora().strftime("%Y-%m-%d") / (hashlib.sha256(url.encode()).hexdigest() + ".html")
        if cache.exists() and not self.http.force_refresh:
            return self.http.get(url)
        if self._last_request is None:
            self._last_request = time.monotonic()
        wait = self.CRAWL_DELAY - (time.monotonic() - self._last_request)
        if wait > 0:
            time.sleep(wait)
        result = self.browser.get(url) if self.navegador else self.http.get(url)
        self._last_request = time.monotonic()
        return result

    def listar(self):
        if self.limite == 0:
            return []
        html, path = self._get(self.url_busca)
        soup = BeautifulSoup(html, "html.parser")
        urls = []
        for card in soup.select("a.card-leilao[href]"):
            url = urljoin(self.url_busca, card["href"])
            if urlsplit(url).hostname not in self.HOSTS:
                continue
            text = " ".join(card.stripped_strings)
            status_node = card.select_one(".card-status")
            status = status_node.get_text(" ", strip=True) if status_node else ""
            if not status:
                classes = " ".join(card.get("class", []))
                status = "Encerrado" if re.search(r"encerr|arremat|suspens|cancelad", classes + " " + text, re.I) else "Aberto para lances" if "aberto" in classes.casefold() else ""
            self.cards[url] = {"text": text, "path": path, "status": status}
            urls.append(url)
        # Follow only an explicit next-page link if present; this page currently
        # embeds the catalog in one response, so do not synthesize page numbers.
        next_link = soup.select_one('a[rel="next"], a[aria-label*="Próxima"], a[aria-label*="Proxima"]')
        self.metrics["Páginas D1Lance"] = 1
        self.metrics["Anúncios D1Lance"] = len(urls)
        self.parada = "Catálogo embutido sem próximo link publicado" if not next_link else "Página inicial capturada; paginação adicional não reconhecida"
        return urls[: self.limite] if self.limite is not None else urls

    def extrair(self, url):
        card = self.cards[url]
        text = card["text"]
        code = re.search(r"\b(J\d+)\s*-\s*Lote\s*(\d+)", text, re.I)
        loc = re.search(r"([^|]+?)/([A-Z]{2})\b", text)
        city_name = loc[1].rsplit(" - ", 1)[-1].strip() if loc else ""
        city = f"{city_name}/{loc[2]}" if loc else ""
        title = ""
        if loc:
            tail = text[loc.end():].strip()
            title = re.split(r"\b(?:1[ºª°]|2[ºª°]|3[ºª°]|Leilão único)", tail, maxsplit=1, flags=re.I)[0].strip()
        else:
            title = text
        lot = Lote(
            fonte=self.nome,
            url=url,
            codigo=f"{code[1]}-{code[2]}" if code else "",
            imovel=title,
            cidade=city,
            objeto=title,
            natureza="Judicial" if re.search(r"\bJudicial\b", text, re.I) else "",
            status=card["status"],
            pracas=_rounds(text),
            html_path=card["path"],
            qualificacao={"anuncio_lista": text, "url_anuncio": url},
        )
        # Fetch case details only for currently open, high-value candidates.
        last_stage = lot.ultima_praca
        still_live = not last_stage or not last_stage.data or last_stage.data.date() >= agora().date()
        if lot.natureza == "Judicial" and lot.cidade and lot.status != "Encerrado" and still_live and last_stage and last_stage.minimo is not None and last_stage.minimo >= CORTE:
            html, path = self._get(url)
            self.metrics["Detalhes D1Lance"] += 1
            lot.html_path = path
            soup = BeautifulSoup(html, "html.parser")
            detail_text = soup.get_text("\n", strip=True)
            cnj = re.search(r"\b\d{7}-\d{2}\.\d{4}\.\d\.\d{2}\.\d{4}\b", detail_text)
            if cnj:
                lot.processo = cnj[0]
            for label, attr in (("processo", "processo"), ("vara", "vara"), ("juízo", "vara"), ("exequente", "autor"), ("autor", "autor"), ("executado", "reu"), ("réu", "reu"), ("matrícula", "matricula")):
                match = re.search(rf"(?im)^\s*{label}\s*:?\s*(.+)$", detail_text)
                if match and not getattr(lot, attr):
                    setattr(lot, attr, match[1].strip())
            for label, field in (("processo", "Processo"), ("vara", "Vara"), ("autor", "Autor"), ("reu", "Réu"), ("matricula", "Matrícula")):
                value = getattr(lot, label)
                if value:
                    registrar(lot, "anuncio:" + label, value, documento=path, trecho=f"{field}: {value}")
            if not lot.processo:
                lot.pendencias.append("CNJ não localizado na página pública do lote D1Lance")
        return lot
