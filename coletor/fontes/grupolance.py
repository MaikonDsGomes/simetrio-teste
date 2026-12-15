import re
from datetime import datetime
from decimal import Decimal
from urllib.parse import urljoin, urlsplit, parse_qs
from bs4 import BeautifulSoup
from .base import Fonte
from ..modelos import Lote, Praca


class GrupoLance(Fonte):
    nome = "Grupo Lance"
    BASE = "https://www.grupolance.com.br"

    def __init__(self, http, limite=None, *, paginas=6):
        super().__init__(http, limite)
        self.paginas = paginas
        self.avisos = []
        self.parada = ""

    def listar(self):
        urls = []
        next_url = f"{self.BASE}/?imoveis=1&per-page=100&sort=maior_preco"
        seen_pages = set()
        self.metrics = {"Páginas catálogo": 0, "Lotes únicos catálogo": 0}
        if self.limite == 0:
            return urls
        for page in range(1, self.paginas + 1):
            try:
                html, _ = self.http.get(next_url)
            except Exception as exc:
                if not urls:
                    raise
                self.avisos.append(f"Página {page}: {exc}")
                break
            soup = BeautifulSoup(html, "html.parser")
            self.metrics["Páginas catálogo"] += 1
            found = []
            for a in soup.select("a[href]"):
                url = urljoin(self.BASE, a["href"])
                if urlsplit(url).hostname != "www.grupolance.com.br":
                    continue
                if re.search(r"/sp/[^/]+/imoveis/[^/]+/[^/?]+-\d+$", url):
                    if url not in urls:
                        urls.append(url)
                        found.append(url)
            if not found:
                self.parada = f"Fim do catálogo ou página sem lotes na página {page}"
                break
            seen_pages.add(next_url)
            following = []
            for a in soup.select("a[href]"):
                link = urljoin(self.BASE, a["href"])
                query = parse_qs(urlsplit(link).query)
                # Follow the real estate pager published by the portal.
                if urlsplit(link).hostname != "www.grupolance.com.br" or set(query) - {
                    "imoveis",
                    "per-page",
                    "sort",
                }:
                    continue
                number = query.get("imoveis", [""])[0]
                if number.isdigit() and int(number) > page and link not in seen_pages:
                    following.append((int(number), link))
            if following:
                next_url = min(following)[1]
            else:
                self.parada = "Última página publicada pelo catálogo de imóveis"
                break
            if self.limite is not None and len(urls) >= self.limite:
                break
        else:
            self.parada = "Teto de páginas atingido"
        self.metrics["Lotes únicos catálogo"] = len(urls)
        return urls[: self.limite] if self.limite is not None else urls

    def extrair(self, url):
        html, path = self.http.get(url)
        return self.parse(html, url, path)

    @classmethod
    def parse(cls, html, url, path=""):
        soup = BeautifulSoup(html, "html.parser")
        for el in soup(["script", "style", "nav", "footer"]):
            el.decompose()
        text = soup.get_text(" ", strip=True)
        code = url.rsplit("-", 1)[-1]
        # Related lot cards precede the actual lot panel; never use their prices.
        marker = re.search(
            r"(?:Judicial|Extrajudicial)\s+" + re.escape(code) + r"\s+LOTE", text, re.I
        )
        own = text[marker.start() :] if marker else ""
        own = own.split("Acesse sua Conta")[0]

        def field(label, stop):
            m = re.search(label + r"\s+(.+?)(?=" + stop + r"|$)", own, re.I)
            return m.group(1).strip() if m else ""

        title = (
            soup.title.get_text(" ", strip=True).split(" | ")[0] if soup.title else ""
        )
        cnj = re.search(r"\d{7}-\d{2}\.\d{4}\.8\.26\.\d{4}", own)
        rounds = []
        # A single announced closing/minimum is captured as an incomplete
        # stage: the edital must establish whether it is the final round.
        close = re.search(
            r"Encerramento do leilão\s+(\d{2}/\d{2}/\d{4}) às (\d{2}:\d{2})\s+R\$\s*([\d.]+,\d{2})\s*\(Valor inicial\)",
            own,
        )
        if close:
            rounds = [
                Praca(
                    1,
                    datetime.strptime(close[1] + " " + close[2], "%d/%m/%Y %H:%M"),
                    Decimal(close[3].replace(".", "").replace(",", ".")),
                )
            ]
        docs = [
            {
                "url": urljoin(url, a["href"]),
                "tipo": "Edital"
                if re.search(
                    r"edital", a.get_text(" ", strip=True) + " " + a["href"], re.I
                )
                else a.get_text(" ", strip=True),
            }
            for a in soup.select("a[href]")
            if urlsplit(urljoin(url, a["href"])).scheme == "https"
            and re.search(
                r"edital|matr[íi]cula|avalia[çc][ãa]o|processo",
                a.get_text(" ", strip=True) + " " + a["href"],
                re.I,
            )
        ]
        pdfs = list(dict.fromkeys(d["url"] for d in docs))
        city = re.search(r",\s*([^,/]+)\s*/SP", title)
        return Lote(
            fonte=cls.nome,
            url=url,
            codigo=code,
            imovel=title,
            cidade=(city[1] + "/SP") if city else "",
            processo=cnj[0] if cnj else "",
            natureza="Extrajudicial"
            if own.startswith("Extrajudicial")
            else "Judicial"
            if own
            else "",
            autor=field(r"Autor", r"Réu|Vara|Comarca"),
            reu=field(r"Réu", r"Vara|Comarca"),
            vara=field(r"Vara", r"Comarca"),
            pracas=[],
            pdfs=pdfs,
            html_path=path,
            observacoes=f"Etapa anunciada (última praça ainda não confirmada): {rounds}. Captura pública Grupo Lance; conferir edital para última praça, objeto e classe. Evidência: "
            + url,
            documentos=docs,
            qualificacao={
                "etapa_anunciada": [
                    {"numero": p.numero, "data": str(p.data), "minimo": str(p.minimo)}
                    for p in rounds
                ]
            },
            divergencia_critica=False,
        )
