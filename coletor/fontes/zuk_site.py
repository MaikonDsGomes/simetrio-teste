"""Canal público direto Zuk, independente da GeckoAPI."""

import hashlib
import re
from urllib.parse import parse_qsl, urlencode, urljoin, urlsplit, urlunsplit

from bs4 import BeautifulSoup

from ..evidencias import agora, registrar
from ..modelos import Lote, Praca
from .base import Fonte
from .mega import data_br, dinheiro


class ZukSite(Fonte):
    nome = "Zuk / Site"
    HOSTS = frozenset({"www.portalzuk.com.br", "portalzuk.com.br"})
    LISTING = "https://www.portalzuk.com.br/leilao-de-imoveis/tl/todos-imoveis/leilao-judicial/u/sp?precoInicio=2000000"

    def __init__(
        self, http, limite=None, *, paginas=25, url_busca=None, navegador=True
    ):
        super().__init__(http, limite, paginas=paginas)
        self.url_busca = self.preparar_busca(url_busca or self.LISTING)
        self.navegador = navegador and not http.offline
        self.browser = None
        self.metrics = {
            "Páginas Zuk direta": 0,
            "Modo Zuk": "Navegador" if self.navegador else "HTTP/cache",
        }

    @classmethod
    def preparar_busca(cls, url):
        parts = urlsplit(url)
        if parts.hostname not in cls.HOSTS or parts.username or parts.password:
            raise ValueError("URL de busca Zuk precisa pertencer ao portal público")
        query = [
            (k, v)
            for k, v in parse_qsl(parts.query)
            if k not in {"precoInicio", "precoFim"}
        ]
        query.append(("precoInicio", "2000000"))
        return urlunsplit(("https", parts.netloc, parts.path, urlencode(query), ""))

    def _get(self, url):
        if urlsplit(url).hostname not in self.HOSTS:
            raise ValueError("Link fora do domínio Zuk")
        cached = (
            self.http.cache
            / agora().strftime("%Y-%m-%d")
            / ("browser-" + hashlib.sha256(url.encode()).hexdigest() + ".html")
        )
        if cached.exists() and not self.http.force_refresh:
            self.http.metrics["Cache HTTP"] += 1
            return cached.read_text(encoding="utf8"), str(cached)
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
        url, urls, seen = self.url_busca, [], set()
        for _ in range(self.paginas):
            html, _ = self._get(url)
            soup = BeautifulSoup(html, "html.parser")
            links = []
            for a in soup.select("a[href]"):
                link = urljoin(url, a["href"])
                p = urlsplit(link)
                if p.hostname in self.HOSTS and re.search(
                    r"^/imovel/.+/\d+-\d+/?$", p.path
                ):
                    link = urlunsplit(("https", p.netloc, p.path.rstrip("/"), "", ""))
                    if link not in links:
                        links.append(link)
            signature = tuple(sorted(links))
            if not links or signature in seen:
                self.parada = "Catálogo vazio/repetido ou estrutura não reconhecida"
                break
            seen.add(signature)
            self.metrics["Páginas Zuk direta"] += 1
            urls.extend(link for link in links if link not in urls)
            if self.limite is not None and len(urls) >= self.limite:
                return urls[: self.limite]
            following = soup.select_one(
                'a[rel="next"], li.next:not(.disabled) a[href], a.pagination-next[href]'
            )
            if not following:
                self.parada = "Sem próxima página publicada"
                break
            next_url = urljoin(url, following["href"])
            current = parse_qsl(urlsplit(next_url).query)
            keys = {k for k, _ in current}
            inherited = [
                (k, v)
                for k, v in parse_qsl(urlsplit(self.url_busca).query)
                if k not in keys
            ]
            url = self.preparar_busca(
                urlsplit(next_url)
                ._replace(query=urlencode(inherited + current))
                .geturl()
            )
        else:
            self.parada = "Teto de páginas Zuk direta atingido"
        return urls

    def extrair(self, url):
        html, path = self._get(url)
        return self.parse(html, url, path)

    @classmethod
    def parse(cls, html, url, path=""):
        soup = BeautifulSoup(html, "html.parser")
        for node in soup.select(
            "script,style,nav,footer,.related-properties,.related-lots"
        ):
            node.decompose()
        root = soup.select_one("main") or soup
        title = root.find("h1") or soup.title
        title = title.get_text(" ", strip=True) if title else ""
        labels = {}
        for row in root.select("tr"):
            cells = row.find_all(["th", "td"], recursive=False)
            if len(cells) == 2:
                labels.setdefault(
                    cells[0].get_text(" ", strip=True).rstrip(":").casefold(),
                    cells[1].get_text(" ", strip=True),
                )
        for dt in root.select("dt"):
            dd = dt.find_next_sibling("dd")
            if dd:
                labels.setdefault(
                    dt.get_text(" ", strip=True).rstrip(":").casefold(),
                    dd.get_text(" ", strip=True),
                )
        known = {
            "processo",
            "número do processo",
            "vara",
            "autor",
            "exequente",
            "réu",
            "executado",
            "matrícula",
            "cartório",
            "endereço",
            "localização",
            "cidade",
            "categoria",
            "status",
            "natureza",
            "tipo de leilão",
            "descrição",
            "ocupação",
            "débitos",
            "avaliação",
        }
        lines = [
            s.strip() for s in root.get_text("\n", strip=True).splitlines() if s.strip()
        ]
        for i, line in enumerate(lines):
            key = line.rstrip(":").casefold()
            if key in known:
                values = []
                for value in lines[i + 1 : i + 12]:
                    if value.rstrip(":").casefold() in known or re.match(
                        r"[1-9][ªº]?\s*(?:praça|leilão)", value, re.IGNORECASE
                    ):
                        break
                    values.append(value)
                labels.setdefault(key, " ".join(values))

        def field(*keys):
            return next((labels[k] for k in keys if labels.get(k)), "")

        process = re.search(
            r"\b\d{7}-\d{2}\.\d{4}\.\d\.\d{2}\.\d{4}\b",
            field("processo", "número do processo"),
        )
        stage_text = (
            root.select_one(
                "[data-auction-rounds],.auction-rounds,.auction-details,.leilao-pracas"
            )
            or root
        ).get_text("\n", strip=True)
        matches = list(
            re.finditer(
                r"(?im)^\s*([1-9])[ªº°]?\s*(?:pra[çc]a|leil[ãa]o)\s*[:\-]?", stage_text
            )
        )
        rounds = []
        for i, m in enumerate(matches):
            block = stage_text[
                m.end() : matches[i + 1].start()
                if i + 1 < len(matches)
                else len(stage_text)
            ]
            block = re.split(
                r"Avalia[çc][ãa]o|Incremento|Lance atual|Descri[çc][ãa]o",
                block,
                maxsplit=1,
                flags=re.IGNORECASE,
            )[0][:650]
            values = re.findall(r"R\$\s*[\d.]+,\d{2}", block)
            rounds.append(
                Praca(
                    int(m[1]),
                    data_br(block),
                    dinheiro(values[0]) if len(values) == 1 else None,
                    bool(re.search(r"(?:às|as)\s*\d{2}:\d{2}", block)),
                )
            )
        if not rounds:
            unique = re.search(
                r"(?i)\b(?:praça única|leilão único)\s*[:\-]?(.{0,500})",
                stage_text,
                re.DOTALL,
            )
            if unique:
                values = re.findall(r"R\$\s*[\d.]+,\d{2}", unique[1])
                rounds = [
                    Praca(
                        1,
                        data_br(unique[1]),
                        dinheiro(values[0]) if len(values) == 1 else None,
                    )
                ]
        nature = field("natureza", "tipo de leilão")
        nature = (
            "Extrajudicial"
            if re.search("extrajudicial|fiduci", nature, re.IGNORECASE)
            else "Judicial"
            if re.search(r"\bjudicial\b", nature, re.IGNORECASE)
            else ""
        )
        code = re.search(r"(\d+-\d+)/?$", urlsplit(url).path)
        city = field("cidade")
        if not city:
            location = re.search(
                r"/imovel/(sp)/([^/]+)/", urlsplit(url).path, re.IGNORECASE
            )
            if location:
                city = location[2].replace("-", " ").title() + "/SP"
        docs = []
        for a in root.select("a[href]"):
            href = urljoin(url, a["href"])
            label = a.get_text(" ", strip=True)
            if urlsplit(href).scheme == "https" and re.search(
                r"edital|matr[íi]cula|laudo|avalia[çc][ãa]o", label, re.IGNORECASE
            ):
                docs.append(
                    {
                        "url": href,
                        "tipo": label,
                        "requiresLogin": bool(
                            re.search(r"login|entrar", href, re.IGNORECASE)
                        ),
                    }
                )
        lot = Lote(
            fonte=cls.nome,
            url=url,
            codigo=code[1] if code else "",
            imovel=title,
            cidade=city,
            objeto=field("descrição") or title,
            natureza=nature,
            status=field("status"),
            processo=process[0] if process else "",
            vara=field("vara"),
            autor=field("exequente", "autor"),
            reu=field("executado", "réu"),
            matricula=field("matrícula"),
            cartorio=field("cartório"),
            categoria=field("categoria"),
            pracas=rounds,
            documentos=docs,
            pdfs=[d["url"] for d in docs if not d["requiresLogin"]],
            html_path=path,
        )
        lot.qualificacao["anuncio_padronizado"] = labels
        if len(rounds) != len({p.numero for p in rounds}):
            lot.divergencia_critica = True
            lot.pendencias.append(
                "Etapas repetidas no anúncio Zuk; confirmar vínculo ao lote"
            )
        for label, value in labels.items():
            if value:
                registrar(
                    lot,
                    "anuncio:" + label,
                    value,
                    documento=path,
                    trecho=label + ": " + value,
                )
        return lot
