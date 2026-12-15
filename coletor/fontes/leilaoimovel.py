"""Descoberta pública no agregador Leilão Imóvel, com identidade conservadora."""

import hashlib
import re
from datetime import datetime
from pathlib import Path
from urllib.parse import parse_qsl, urlencode, urljoin, urlsplit, urlunsplit

from bs4 import BeautifulSoup

from ..evidencias import agora, registrar
from ..filtros import cnj_valido
from ..http import FonteBloqueada
from ..modelos import Lote, Praca
from .base import Fonte
from .mega import data_br, dinheiro

CNJ = re.compile(r"\b\d{7}-\d{2}\.\d{4}\.\d\.\d{2}\.\d{4}\b")
REFERENCIA = re.compile(
    r"processo\s*(?:n[º°o.]*(?:úmero)?\s*)?[:#]?\s*([\d][\d.\-/]{7,30})", re.IGNORECASE
)
ETAPA = re.compile(r"([1-9])[ªº°]?\s*(?:pra[çc]a|leil[ãa]o)\b", re.IGNORECASE)


def pracas(node):
    """Ler somente o painel de etapas; etapa posterior incompleta é mantida."""
    text = node.get_text(" ", strip=True) if node else ""
    headers = list(ETAPA.finditer(text))
    rounds = []
    for index, match in enumerate(headers):
        block = text[
            match.end() : headers[index + 1].start()
            if index + 1 < len(headers)
            else len(text)
        ]
        values = re.findall(r"R\$\s*[\d.]+,\d{2}", block)
        date_text = re.sub(r"(\d{2}/\d{2}/\d{4})\s+(\d{2}:\d{2})", r"\1 às \2", block)
        try:
            date = data_br(date_text)
        except ValueError:
            date = None
        rounds.append(
            Praca(
                int(match[1]),
                date,
                dinheiro(values[0]) if len(values) == 1 else None,
                bool(re.search(r"\d{2}:\d{2}", block)),
            )
        )
    return rounds


class LeilaoImovel(Fonte):
    nome = "Leilão Imóvel"
    HOSTS = frozenset({"www.leilaoimovel.com.br", "leilaoimovel.com.br"})
    LISTING = "https://www.leilaoimovel.com.br/leilao-de-imoveis/sp?venda=3&estado=35&preco_min=2000000"

    def __init__(
        self, http, limite=None, *, paginas=25, url_busca=None, navegador=False
    ):
        super().__init__(http, limite, paginas=paginas)
        self.url_busca = self.preparar_busca(url_busca or self.LISTING)
        self.navegador = navegador and not http.offline
        self.browser = None
        self.cards = {}
        self.metrics = {
            "Páginas Leilão Imóvel": 0,
            "Detalhes Leilão Imóvel": 0,
            "Modo Leilão Imóvel": "Navegador" if self.navegador else "HTTP/cache",
        }

    @classmethod
    def preparar_busca(cls, url):
        parts = urlsplit(url)
        if (
            parts.scheme != "https"
            or parts.hostname not in cls.HOSTS
            or parts.username
            or parts.password
            or parts.port not in (None, 443)
            or parts.path.rstrip("/") != "/leilao-de-imoveis/sp"
        ):
            raise ValueError("Busca Leilão Imóvel deve usar o catálogo HTTPS de SP")
        query = [
            (k, v)
            for k, v in parse_qsl(parts.query)
            if k not in {"venda", "estado", "preco_min", "preco_max"}
        ]
        query += [("venda", "3"), ("estado", "35"), ("preco_min", "2000000")]
        return urlunsplit(
            (
                "https",
                "www.leilaoimovel.com.br",
                parts.path.rstrip("/"),
                urlencode(query),
                "",
            )
        )

    @classmethod
    def url_lote(cls, url):
        parts = urlsplit(url)
        if (
            parts.scheme != "https"
            or parts.hostname not in cls.HOSTS
            or parts.username
            or parts.password
            or parts.port not in (None, 443)
            or not re.fullmatch(r"/imovel/[a-z]{2}/[^/]+/[^/]+-\d+/?", parts.path)
        ):
            return ""
        return urlunsplit(
            ("https", "www.leilaoimovel.com.br", parts.path.rstrip("/"), "", "")
        )

    def _get(self, url):
        if not (self.url_lote(url) or self.preparar_busca(url)):
            raise ValueError("URL pública inválida")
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
            self.parada = "Limite de anúncios zero"
            return []
        url, urls, seen = self.url_busca, [], set()
        for _ in range(self.paginas):
            try:
                html, path = self._get(url)
            except Exception as exc:
                if not urls:
                    raise
                self.avisos.append(f"Paginação Leilão Imóvel interrompida: {exc}")
                self.parada = (
                    "Paginação indisponível; resultados anteriores preservados"
                )
                break
            soup = BeautifulSoup(html, "html.parser")
            wrapper = soup.select_one("#placesWrapper")
            if wrapper is None:
                raise FonteBloqueada(
                    "Catálogo Leilão Imóvel ausente; acesso/estrutura não reconhecido"
                )
            page = {}
            for card in wrapper.select(".place-box"):
                anchor = card.select_one('a[href*="/imovel/"]')
                link = self.url_lote(urljoin(url, anchor["href"])) if anchor else ""
                if link:
                    page[link] = {"html": str(card), "path": path}
            signature = tuple(sorted(page))
            if not page or signature in seen:
                self.parada = "Catálogo vazio ou repetido"
                break
            seen.add(signature)
            self.metrics["Páginas Leilão Imóvel"] += 1
            for link, card in page.items():
                if link not in self.cards:
                    self.cards[link] = card
                    urls.append(link)
            if self.limite is not None and len(urls) >= self.limite:
                self.parada = "Teto de anúncios Leilão Imóvel atingido"
                return urls[: self.limite]
            following = next(
                (
                    a
                    for a in soup.select("#pagination a[href]")
                    if a.get_text(strip=True) in {">", "Próxima", "»"}
                    or "next" in a.get("rel", [])
                ),
                None,
            )
            if not following:
                self.parada = "Sem próxima página publicada"
                break
            next_url = urljoin(url, following["href"])
            parts = urlsplit(next_url)
            query = dict(parse_qsl(self.url_busca.split("?", 1)[1]))
            query.update(parse_qsl(parts.query))
            url = self.preparar_busca(parts._replace(query=urlencode(query)).geturl())
        else:
            self.parada = "Teto de páginas Leilão Imóvel atingido"
        return urls

    def extrair(self, url):
        if not self.url_lote(url):
            raise ValueError("URL de lote Leilão Imóvel inválida")
        html, path = self._get(url)
        lot = self.parse(html, url, path)
        self.metrics["Detalhes Leilão Imóvel"] += 1
        return lot

    @classmethod
    def parse(cls, html, url, path=""):
        soup = BeautifulSoup(html, "html.parser")
        # O site repete id=imovel no painel móvel. Usar o bloco de detalhes.
        root = soup.select_one("section.details_property")
        if root is None or not root.select_one("h1"):
            raise FonteBloqueada(
                "Detalhe Leilão Imóvel ausente; acesso/estrutura não reconhecido"
            )
        labels = {}
        for row in root.select(".more > div"):
            label = row.find("b", recursive=False)
            if label:
                key = label.get_text(" ", strip=True).rstrip(":").strip().casefold()
                label.extract()
                # Âncoras de ação não são o valor do campo (leiloeiro etc.).
                for action in row.select('[role="button"], .tooltip-container'):
                    action.decompose()
                labels[key] = row.get_text(" ", strip=True)
        title = root.h1.get_text(" ", strip=True)
        description = labels.get("descrição", "")
        address = root.select_one(".adress p")
        city = re.search(
            r"(.+?\s*/\s*[A-Z]{2})\s*-\s*\d+$", title.rsplit(" em ", 1)[-1]
        )
        code = re.search(r"-(\d+)/?$", urlsplit(url).path)
        nature = labels.get("tipo", "")
        rounds = pracas(root.select_one(".details_price .bids"))
        offered = re.split(
            r"\bConsta\s+n[oa]\b", description, maxsplit=1, flags=re.IGNORECASE
        )[0].strip()
        lot = Lote(
            fonte=cls.nome,
            url=url,
            codigo=code[1] if code else "",
            imovel=address.get_text(" ", strip=True) if address else title,
            cidade=city[1].strip() if city else "",
            objeto=offered or title,
            categoria=nature.split("/")[0].strip(),
            natureza="Extrajudicial"
            if re.search("extrajudicial", nature, re.IGNORECASE)
            else "Judicial"
            if re.search(r"\bjudicial\b", nature, re.IGNORECASE)
            else "Venda direta"
            if re.search("venda direta", nature, re.IGNORECASE)
            else "",
            status=labels.get("status", ""),
            pracas=rounds,
            html_path=path,
            vara=labels.get("vara", ""),
            autor=labels.get("exequente", labels.get("autor", "")),
            reu=labels.get("executado", labels.get("réu", "")),
            qualificacao={
                "anuncio_padronizado": labels,
                "descricao_anuncio": description,
                "leiloeiro_original": labels.get("leiloeiro", ""),
            },
        )
        # Todos os processos são candidatos até prova do vínculo com a alienação.
        refs = list(
            dict.fromkeys(
                n.rstrip(".")
                for n in [*CNJ.findall(description), *REFERENCIA.findall(description)]
            )
        )
        lot.qualificacao["processos_citados"] = [
            {
                "numero": number,
                "cnj_valido": cnj_valido(number),
                "trecho": description[
                    max(0, description.find(number) - 180) : description.find(number)
                    + 320
                ],
            }
            for number in refs
        ]
        explicit = list(dict.fromkeys(CNJ.findall(labels.get("processo", ""))))
        if len(explicit) == 1 and cnj_valido(explicit[0]):
            lot.processo = explicit[0]
        elif not labels.get("processo") and len(refs) == 1 and cnj_valido(refs[0]):
            # Uma referência em histórico de ônus não prova processo exequendo.
            context = lot.qualificacao["processos_citados"][0]["trecho"]
            if not re.search(
                r"consta\s+n[oa]|outra[s]?\s+penhora|a[çc][ãa]o\s+relacionada",
                context,
                re.IGNORECASE,
            ):
                lot.processo = refs[0]
        if not lot.processo:
            lot.pendencias.append(
                "Processo principal não confirmado no anúncio; conferir edital e referências citadas"
            )
        lot.qualificacao["processo_anunciado"] = lot.processo
        # Só individualizar matrícula/cartório quando há uma única matrícula.
        registrations = list(
            dict.fromkeys(
                re.findall(
                    r"matr[íi]cula\s*(?:n[º°o.]*)?\s*[:\-]?\s*([\d][\d.]*)",
                    description,
                    re.IGNORECASE,
                )
            )
        )
        announced = labels.get("matrícula", "")
        if re.fullmatch(r"[\d.]+", announced):
            registrations = list(dict.fromkeys([announced, *registrations]))
        registrations = list(dict.fromkeys(n.rstrip(".") for n in registrations))
        if len(registrations) == 1:
            lot.matricula = registrations[0]
            registry = re.search(
                r"(\d+[ºªo]?\s+(?:cart[óo]rio|oficial)\s+de\s+registro\s+de\s+im[óo]veis)(?:\s+da\s+comarca\s+de|\s+de)\s+([^,;.]+?)(?:\s*/\s*SP|\s*-\s*SP)",
                description,
                re.IGNORECASE,
            )
            if registry:
                lot.cartorio = f"{registry[1]} da Comarca de {registry[2].strip()}/SP"
        elif len(registrations) > 1:
            lot.pendencias.append(
                "Anúncio com múltiplas matrículas; individualizar objeto e preço antes de consolidar"
            )
            lot.divergencia_critica = True
        for anchor in root.select(".documments a[href]"):
            href = urljoin(url, anchor["href"])
            parts = urlsplit(href)
            label = anchor.get_text(" ", strip=True)
            if (
                parts.scheme == "https"
                and not parts.username
                and not parts.password
                and re.search(
                    r"edital|matr[íi]cula|laudo|avalia[çc][ãa]o", label, re.IGNORECASE
                )
            ):
                doc = {
                    "url": href,
                    "tipo": label,
                    "requiresLogin": bool(
                        re.search(r"/login|/entrar", parts.path, re.IGNORECASE)
                    ),
                }
                if doc not in lot.documentos:
                    lot.documentos.append(doc)
                if "edital" in label.casefold() and not doc["requiresLogin"]:
                    lot.pdfs.append(href)
        captured = (
            datetime.fromtimestamp(Path(path).stat().st_mtime)
            if path and Path(path).is_file()
            else agora()
        )
        lot.coletado_em = captured
        for field, value in labels.items():
            registrar(
                lot,
                "anuncio:" + field,
                value,
                documento=path,
                trecho=f"{field}: {value}",
                consultado_em=captured.isoformat(),
            )
        for round_ in rounds:
            registrar(
                lot,
                f"anuncio:praca_{round_.numero}",
                f"{round_.data} / {round_.minimo}",
                documento=path,
                trecho=f"{round_.numero}ª Praça: {round_.data} R$ {round_.minimo}",
                consultado_em=captured.isoformat(),
            )
        if not rounds:
            lot.pendencias.append("Praças não reconhecidas no painel do anúncio")
        if len(rounds) != len({p.numero for p in rounds}):
            lot.divergencia_critica = True
            lot.pendencias.append(
                "Etapas repetidas no painel; confirmar preços e vínculo ao imóvel"
            )
        if not lot.documentos:
            lot.pendencias.append(
                "Documentos públicos não identificados; consultar leiloeiro original"
            )
        return lot
