"""Coleta pública do catálogo LEJE (Leilão Judicial Eletrônico)."""

import hashlib
import re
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
    match = re.search(r"(\d{2}/\d{2}/\d{4})(?:\s*(?:às|as)\s*(\d{2}:\d{2}))?", text or "", re.I)
    if match:
        return datetime.strptime(f"{match[1]} {match[2] or '00:00'}", "%d/%m/%Y %H:%M")
    months = {"JAN": 1, "FEV": 2, "MAR": 3, "ABR": 4, "MAI": 5, "JUN": 6, "JUL": 7, "AGO": 8, "SET": 9, "OUT": 10, "NOV": 11, "DEZ": 12}
    match = re.search(r"\b(\d{1,2})/([A-Z]{3})/(\d{2,4})(?:\s*-\s*(\d{2}:\d{2}))?", (text or "").upper())
    if not match or match[2] not in months:
        return None
    year = int(match[3])
    year += 2000 if year < 100 else 0
    return datetime.strptime(f"{int(match[1]):02d}/{months[match[2]]:02d}/{year} {match[4] or '00:00'}", "%d/%m/%Y %H:%M")


def _rounds(text):
    headers = list(re.finditer(r"(?i)([1-9])[ºª°]?\s*(?:praça|leilão)", text))
    if not headers:
        unique = re.search(r"(?i)leilão único(.{0,500})", text, re.S)
        if unique:
            value = _money(unique[1])
            return [Praca(1, _date(unique[1]), value)]
        return []
    result = []
    for index, header in enumerate(headers):
        block = text[header.end():headers[index + 1].start() if index + 1 < len(headers) else len(text)]
        value = _money(block)
        result.append(Praca(int(header[1]), _date(block), value))
    return result


class Leje(Fonte):
    nome = "LEJE"
    HOSTS = {"www.leje.com.br", "leje.com.br"}
    LISTING = "https://www.leje.com.br/catalogo"

    def __init__(self, http, limite=None, *, paginas=25, url_busca=None, navegador=False):
        super().__init__(http, limite, paginas=paginas)
        self.url_busca = url_busca or self.LISTING
        self.cards = {}
        self.navegador = navegador and not http.offline
        self.browser = None
        self.metrics = {"Páginas LEJE": 0, "Anúncios LEJE": 0, "Detalhes LEJE": 0, "Modo LEJE": "Navegador normal" if self.navegador else "HTTP"}

    def _get(self, url):
        if not self.navegador:
            return self.http.get(url)
        if self.browser is None:
            from ..navegador import NavegadorPublico

            self.browser = NavegadorPublico(self.http, self.HOSTS)
        return self.browser.get(url)

    def close(self):
        if self.browser:
            self.browser.close()
            self.browser = None

    def listar(self):
        if self.limite == 0:
            return []
        html, path = self._get(self.url_busca)
        self.metrics["Páginas LEJE"] = 1
        soup = BeautifulSoup(html, "html.parser")
        urls = []
        for anchor in soup.select('a[href*="acao=evento"][href*="cod="]'):
            url = urljoin(self.url_busca, anchor["href"])
            parts = urlsplit(url)
            if parts.hostname not in self.HOSTS:
                continue
            canonical = f"https://{parts.netloc}{parts.path}?{parts.query}"
            if canonical in self.cards:
                continue
            text = " ".join(anchor.stripped_strings)
            self.cards[canonical] = {"text": text, "path": path}
            urls.append(canonical)
        self.metrics["Anúncios LEJE"] = len(urls)
        self.parada = "Catálogo público consultado; sem paginação reconhecida" if urls else "Nenhum link de evento reconhecido"
        return urls[: self.limite] if self.limite is not None else urls

    def extrair(self, url):
        card = self.cards[url]
        text = card["text"]
        code = re.search(r"\bID\s*(\d+)\b", text, re.I)
        city_match = re.search(r"([^\s]+(?:\s+[^\s]+){0,4})/SP\b", text)
        city = city_match[1].strip() if city_match else ""
        nature = "Extrajudicial" if re.search(r"extrajudicial|fiduci", text, re.I) else "Judicial" if re.search(r"\bjudicial\b|\bvara\b|\b\d+[ªº] VC\b|foro regional|falências", text, re.I) else ""
        title = text
        if city_match:
            title = text[city_match.end():]
        title = re.sub(r"\b\d+[ºª°]?\s*(?:leilão|praça).*", "", title, flags=re.I).strip()
        lot = Lote(
            fonte=self.nome,
            url=url,
            codigo=code[1] if code else "",
            imovel=title,
            cidade=city,
            objeto=title,
            natureza=nature,
            status="Encerrado" if re.search(r"encerrado|arrematado|cancelado|suspenso", text, re.I) else "Aberto para lances" if "aberto para lances" in text.casefold() else "",
            pracas=_rounds(text),
            html_path=card["path"],
            qualificacao={"anuncio_lista": text, "url_anuncio": url},
        )
        if lot.ultima_praca and lot.ultima_praca.minimo is not None and lot.ultima_praca.minimo >= CORTE and lot.natureza == "Judicial" and lot.status != "Encerrado":
            html, path = self._get(url)
            self.metrics["Detalhes LEJE"] += 1
            lot.html_path = path
            soup = BeautifulSoup(html, "html.parser")
            text_detail = soup.get_text("\n", strip=True)
            cnj = re.search(r"\b\d{7}-\d{2}\.\d{4}\.\d\.\d{2}\.\d{4}\b", text_detail)
            if cnj:
                lot.processo = cnj[0]
            for label, field in (("exequente", "autor"), ("autor", "autor"), ("executado", "reu"), ("réu", "reu"), ("vara", "vara"), ("juízo", "vara"), ("matrícula", "matricula")):
                match = re.search(rf"(?im)^\s*{label}\s*:?\s*(.+)$", text_detail)
                if match and not getattr(lot, field):
                    setattr(lot, field, match[1].strip())
            for anchor in soup.select("a[href]"):
                href = urljoin(url, anchor["href"])
                label = anchor.get_text(" ", strip=True)
                if re.search(r"edital|matr[ií]cula|avalia[çc][ãa]o|laudo", label, re.I) and href.startswith("https://"):
                    lot.documentos.append({"url": href, "tipo": label})
                    if "edital" in label.casefold():
                        lot.pdfs.append(href)
            # Prefer detail information where it is explicit; keep list values otherwise.
            detail_rounds = _rounds(text_detail)
            if detail_rounds and len(detail_rounds) >= len(lot.pracas):
                lot.pracas = detail_rounds
            for field, label in (("processo", "Processo"), ("vara", "Vara"), ("autor", "Autor"), ("reu", "Réu"), ("matricula", "Matrícula")):
                value = getattr(lot, field)
                if value:
                    registrar(lot, "anuncio:" + field, value, documento=path, trecho=f"{label}: {value}")
        if not lot.processo and lot.ultima_praca and lot.ultima_praca.minimo and lot.ultima_praca.minimo >= CORTE:
            lot.pendencias.append("Processo não identificado na listagem/detalhe público do LEJE")
        return lot
