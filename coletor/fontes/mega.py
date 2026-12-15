from __future__ import annotations

import re
from datetime import datetime
from decimal import Decimal
from urllib.parse import urljoin, urlsplit

from bs4 import BeautifulSoup

from .base import Fonte
from ..modelos import Lote, Praca


def dinheiro(texto):
    m = re.search(r"R\$\s*([\d.]+,\d{2})", texto or "")
    return Decimal(m.group(1).replace(".", "").replace(",", ".")) if m else None


def data_br(texto):
    m = re.search(
        r"(\d{2}/\d{2}/\d{4})(?:\s*(?:às|as)\s*(\d{2}:\d{2}))?", texto or "", re.I
    )
    return (
        datetime.strptime(f"{m.group(1)} {m.group(2) or '00:00'}", "%d/%m/%Y %H:%M")
        if m
        else None
    )


class Mega(Fonte):
    nome = "Mega"
    BASE = "https://www.megaleiloes.com.br"

    BUSCA = "https://www.megaleiloes.com.br/sp?valor_min=2000000&tipo%5B0%5D=1&tipo%5B1%5D=2&tipo%5B2%5D=3"

    def __init__(
        self, http, limite=None, *, paginas=100, url_busca=None, navegador=False
    ):
        super().__init__(http, limite, paginas=paginas)
        self.url_busca = self.preparar_busca(url_busca or self.BUSCA)
        self.navegador = navegador
        self.browser = None
        self.metrics = {
            "Modo Mega": "Navegador" if navegador else "HTTP direto",
            "Páginas Mega": 0,
        }

    @classmethod
    def preparar_busca(cls, url):
        from urllib.parse import parse_qsl, urlencode, urlunsplit

        parts = urlsplit(url)
        if (
            parts.scheme != "https"
            or parts.hostname not in {"www.megaleiloes.com.br", "megaleiloes.com.br"}
            or parts.username
            or parts.password
        ):
            raise ValueError("URL de busca precisa ser HTTPS no domínio Mega Leilões")
        params = [
            (k, v)
            for k, v in parse_qsl(parts.query)
            if k not in {"valor_min", "valor_max", "tov"}
        ]
        params.append(("valor_min", "2000000"))
        return urlunsplit(
            (parts.scheme, parts.netloc, parts.path, urlencode(params), "")
        )

    def _pagina(self, url):
        import hashlib
        from ..evidencias import agora

        cached = (
            self.http.cache
            / agora().strftime("%Y-%m-%d")
            / ("browser-" + hashlib.sha256(url.encode()).hexdigest() + ".html")
            if hasattr(self.http, "cache")
            else None
        )
        if cached and cached.exists() and not self.http.force_refresh:
            self.http.metrics["Cache HTTP"] += 1
            return cached.read_text(encoding="utf-8"), str(cached)
        if self.navegador:
            if self.browser is None:
                from ..navegador import NavegadorPublico

                self.browser = NavegadorPublico(self.http)
            return self.browser.get(url)
        return self.http.get(url)

    def close(self):
        if self.browser:
            self.browser.close()
            self.browser = None

    def listar(self):
        if self.limite == 0:
            return []
        urls, seen = [], set()
        next_url = self.url_busca
        for _ in range(self.paginas):
            html, _ = self._pagina(next_url)
            self.metrics["Páginas Mega"] += 1
            soup = BeautifulSoup(html, "html.parser")
            found = []
            for a in soup.select("a[href]"):
                link = urljoin(next_url, a["href"])
                parts = urlsplit(link)
                if parts.hostname in {
                    "www.megaleiloes.com.br",
                    "megaleiloes.com.br",
                } and re.search(r"/imoveis/.+-[jx]\d+$", parts.path, re.I):
                    canonical = parts._replace(query="", fragment="").geturl()
                    if canonical not in found:
                        found.append(canonical)
            signature = tuple(sorted(found))
            if not found or signature in seen:
                self.parada = "Sem novos lotes na página; catálogo vazio, repetido ou conteúdo não reconhecido"
                break
            seen.add(signature)
            urls.extend(link for link in found if link not in urls)
            if self.limite is not None and len(urls) >= self.limite:
                break
            following = soup.select_one(
                'a[rel="next"], li.next:not(.disabled) a[href], a.pagination-next[href]'
            )
            if following is None:
                self.parada = "Sem próxima página publicada pelo portal"
                break
            next_url = urljoin(next_url, following["href"])
            from urllib.parse import parse_qsl, urlencode

            inherited = parse_qsl(urlsplit(self.url_busca).query)
            current = parse_qsl(urlsplit(next_url).query)
            keys = {k for k, _ in current}
            next_url = (
                urlsplit(next_url)
                ._replace(
                    query=urlencode(
                        [(k, v) for k, v in inherited if k not in keys] + current
                    )
                )
                .geturl()
            )
            next_url = self.preparar_busca(next_url)
        else:
            self.parada = "Teto de páginas Mega atingido"
        return urls[: self.limite] if self.limite is not None else urls

    def extrair(self, url):
        html, path = self._pagina(url)
        return self.parse(html, url, path)

    @classmethod
    def parse(cls, html, url, path=""):
        from ..evidencias import registrar

        soup = BeautifulSoup(html, "html.parser")
        for el in soup.select("script, style, nav, footer"):
            el.decompose()
        text = soup.get_text("\n", strip=True)
        # Mega renders the legal description in a public tab inside the lot
        # page. It may contain the registry narrative and related case numbers
        # even when the linked PDF on the CDN returns HTTP 403.
        description_panel = soup.select_one(
            "#tab-description .content, .tab-pane#tab-description, [data-tab='description'] .content"
        )
        public_description = (
            description_panel.get_text(" ", strip=True) if description_panel else ""
        )
        lines = [line.strip().rstrip(":") for line in text.splitlines() if line.strip()]
        names = {
            "localização",
            "localizacao",
            "processo",
            "vara",
            "forum",
            "fórum",
            "controle",
            "autor",
            "réu",
            "reu",
            "leiloeiro",
            "valor de avaliação",
            "valor de avaliacao",
            "visitas",
            "habilitados",
            "lances",
            "incremento",
            "leilão",
            "código lote",
            "modalidade",
            "natureza",
            "tipo de leilão",
            "descrição",
            "descricao",
            "último lance",
        }
        labels = {}
        for i, line in enumerate(lines):
            if line.casefold() in names:
                value = []
                for following in lines[i + 1 : i + 12]:
                    if following.casefold() in names or re.match(
                        r"[1-9][ªº]\s*Praça", following, re.I
                    ):
                        break
                    value.append(following)
                labels.setdefault(line.casefold(), " ".join(value))

        def field(*keys):
            return next(
                (labels[k.casefold()] for k in keys if labels.get(k.casefold())), ""
            )

        pracas = []
        panel = soup.select_one(".summary-info")
        if panel:
            for instance in panel.select(".instance"):
                snippet = instance.get_text(" ", strip=True)
                number = re.search(r"([1-9])[ªº]\s*Pra[çc]a", snippet, re.I)
                unique = re.search(
                    r"pra[çc]a [úu]nica|leil[ãa]o [úu]nico", snippet, re.I
                )
                if not number and not unique:
                    continue
                amounts = re.findall(r"R\$\s*([\d.]+,\d{2})", snippet)
                pracas.append(
                    Praca(
                        int(number[1]) if number else 1,
                        data_br(snippet),
                        dinheiro("R$ " + amounts[0]) if len(amounts) == 1 else None,
                        bool(re.search(r"(?:às|as)\s*\d{2}:\d{2}", snippet)),
                    )
                )
            if not pracas and not re.search(
                r"[1-9][ªº]\s*Pra[çc]a", panel.get_text(" ", strip=True), re.I
            ):
                panel_text = panel.get_text(" ", strip=True)
                closing = re.search(
                    r"\bData:\s*(\d{2}/\d{2}/\d{4}\s*(?:às|as)\s*\d{2}:\d{2})\s*R\$\s*([\d.]+,\d{2})",
                    panel_text,
                    re.I,
                )
                if closing:
                    pracas = [
                        Praca(1, data_br(closing[1]), dinheiro("R$ " + closing[2]))
                    ]
        stage_text = "" if panel else text
        stages = list(
            re.finditer(r"(?m)^\s*([1-9])[ªº]\s*Pra[çc]a\s*:\s*", stage_text, re.I)
        )
        for i, match in enumerate(stages):
            block = text[
                match.end() : stages[i + 1].start()
                if i + 1 < len(stages)
                else len(text)
            ]
            # Limit to the stage panel; never use an appraisal or current bid below it.
            block = re.split(
                r"Compartilhe|Incremento|Valor de Avalia|Último Lance|LEILÃO TERMINA",
                block,
                maxsplit=1,
                flags=re.I,
            )[0]
            amounts = re.findall(r"R\$\s*([\d.]+,\d{2})", block[:600])
            minimum = dinheiro("R$ " + amounts[0]) if len(amounts) == 1 else None
            date = data_br(block[:300])
            pracas.append(
                Praca(
                    int(match[1]),
                    date,
                    minimum,
                    bool(re.search(r"(?:às|as)\s*\d{2}:\d{2}", block[:300])),
                )
            )
        code = re.search(r"-([JX]\d+)(?:[?#]|$)", url, re.I)
        title = soup.find("h1") or soup.title
        title = title.get_text(" ", strip=True) if title else ""
        process = re.search(
            r"\b\d{7}-\d{2}\.\d{4}\.\d\.\d{2}\.\d{4}\b", field("Processo")
        )
        modality = field("Modalidade", "Natureza", "Tipo de leilão")
        nature = (
            "Extrajudicial"
            if re.search(r"extrajudicial|fiduci", modality, re.I)
            else "Judicial"
            if re.search(r"\bjudicial\b", modality, re.I)
            or any(x.casefold() == "judicial" for x in lines)
            else ""
        )
        status = next(
            (
                x
                for x in lines
                if re.fullmatch(
                    r"(?:leilão |lote )?(?:cancelad[oa]|suspens[oa]|encerrad[oa])|Aberto para lances|Em breve|Agendado",
                    x,
                    re.I,
                )
            ),
            "",
        )
        address = field("Localização", "Localizacao")
        description_label = field("Descrição", "Descricao")
        city = re.search(r",\s*([^,]+),\s*SP(?:\b|$)", address)
        docs = [
            {"url": urljoin(url, a["href"]), "tipo": "Edital"}
            for a in soup.select("a[href]")
            if re.search("edital", a.get_text(" ", strip=True) + " " + a["href"], re.I)
            and urlsplit(urljoin(url, a["href"])).scheme == "https"
        ]
        lot = Lote(
            fonte=cls.nome,
            url=url,
            codigo=code[1].upper() if code else "",
            imovel=title,
            cidade=city[1].strip() + "/SP" if city else "",
            objeto=public_description or description_label or title,
            natureza=nature,
            status=status,
            processo=process[0] if process else "",
            vara=field("Vara"),
            autor=field("Autor"),
            reu=field("Réu", "Reu"),
            pracas=pracas,
            html_path=path,
            documentos=docs,
            pdfs=list(dict.fromkeys(d["url"] for d in docs)),
        )
        if (
            address
            and re.search(r"\d", address)
            and lot.cidade
            and title
            and not re.search(r"apartamento|sala comercial", title, re.I)
        ):
            lot.identidade = address + " | " + title
        lot.qualificacao["anuncio_padronizado"] = dict(labels)
        if description_label:
            lot.qualificacao["tipo_objeto_anuncio"] = description_label
        if public_description:
            lot.qualificacao["descricao_publica"] = public_description
            registrar(
                lot,
                "descricao_publica",
                public_description,
                documento=path,
                trecho=public_description,
            )
        # Numbers in the property description can refer to liens or other
        # proceedings. Keep them as references; never replace the lot's main
        # CNJ without an explicit process field on the announcement.
        referenced_cases = list(
            dict.fromkeys(
                re.findall(
                    r"\b\d{7}-\d{2}\.\d{4}\.\d\.\d{2}\.\d{4}\b",
                    public_description,
                )
            )
        )
        if lot.processo in referenced_cases:
            referenced_cases.remove(lot.processo)
        if referenced_cases:
            lot.qualificacao["processos_referenciados_na_descricao"] = referenced_cases
            registrar(
                lot,
                "processos_referenciados_na_descricao",
                "; ".join(referenced_cases),
                documento=path,
                trecho="CNJs citados na descrição do imóvel; vínculo com o leilão não presumido.",
                estado="Pendente",
            )
        url_parts = urlsplit(url).path.strip("/").split("/")
        if len(url_parts) >= 3 and url_parts[0] == "imoveis":
            lot.categoria = url_parts[1].replace("-", " ").capitalize()
        if lot.processo:
            for anchor in soup.select("a[href]"):
                href = urljoin(url, anchor["href"])
                if lot.processo in anchor.get_text(" ", strip=True) and urlsplit(
                    href
                ).hostname in {
                    "esaj.tjsp.jus.br",
                    "eproc1g.tjsp.jus.br",
                    "eproc2g.tjsp.jus.br",
                }:
                    lot.processo_url_consulta = href
                    break
        known_docs = {d["url"] for d in lot.documentos}
        for anchor in soup.select("a[href]"):
            href = urljoin(url, anchor["href"])
            label = anchor.get_text(" ", strip=True)
            if (
                href not in known_docs
                and urlsplit(href).scheme == "https"
                and ".pdf" in urlsplit(href).path.lower()
                and re.search(
                    r"matr[íi]cula|laudo|avalia[çc][ãa]o|autos|processo", label, re.I
                )
            ):
                lot.documentos.append({"url": href, "tipo": label})
                lot.pdfs.append(href)
                known_docs.add(href)
        description = public_description or description_label
        registrations = list(
            re.finditer(
                r"\bmatr[íi]cula\s*(?:n[º°.]?\s*)?([\d.]+)", description, re.I
            )
        )
        cartorio_nome = re.search(
            r"\b((?:\d+[º°]?\s+)?(?:Cart[óo]rio de Registro de Im[óo]veis|Registro de Im[óo]veis|CRI))\s+(?:da|de)\s+Comarca de",
            description,
            re.I,
        )
        cartorio_comarca = re.search(
            r"\bComarca de\s+([^,.;]+)", description, re.I
        )
        if len(registrations) == 1:
            lot.matricula = registrations[0][1].rstrip(".")
            comarca = (
                re.split(
                    r"\s+-\s+IM[ÓO]VEL\b|[,.;]",
                    cartorio_comarca[1],
                    maxsplit=1,
                    flags=re.I,
                )[0].strip()
                if cartorio_comarca
                else ""
            )
            lot.cartorio = (
                f"{cartorio_nome[1]} da Comarca de {comarca}".strip()
                if cartorio_nome and cartorio_comarca
                else cartorio_nome[1].strip()
                if cartorio_nome
                else ""
            )
            registrar(
                lot,
                "matricula",
                lot.matricula,
                documento=path,
                trecho=registrations[0][0],
            )
            if lot.cartorio:
                registrar(
                    lot,
                    "cartorio",
                    lot.cartorio,
                    documento=path,
                    trecho=lot.cartorio,
                )
        if len({p.numero for p in pracas}) != len(pracas):
            lot.divergencia_critica = True
            lot.pendencias.append(
                "Painel anuncia números de praça repetidos; confirmar vínculo dos valores ao lote"
            )
        for key, value in labels.items():
            if value:
                registrar(
                    lot,
                    "anuncio:" + key,
                    value,
                    url=url,
                    documento=path,
                    trecho=key + ": " + value,
                )
        lot.observacoes = (
            "Endereço anunciado: "
            + address
            + ". Dados anunciados não substituem a qualificação processual."
        )
        return lot
