"""Descoberta por edital público, sem autenticação ou chave."""

import re
from urllib.parse import urljoin, urlsplit
from bs4 import BeautifulSoup, SoupStrainer
from .base import Fonte
from ..modelos import Lote
from ..documentos import analisar_edital_texto


class PublicJud(Fonte):
    nome = "PublicJud"
    BASE = "https://www.publicjud.com.br"

    def listar(self):
        urls = []
        self.metrics = {"Consultas PublicJud": 0, "Páginas PublicJud": 0}
        if self.limite == 0:
            return []
        html, _ = self.http.get(self.BASE + "/")
        form = BeautifulSoup(html, "html.parser").select_one("#frm-consulta")
        if form is None:
            raise ValueError("Formulário público PublicJud não localizado")
        action = urljoin(self.BASE, form.get("action", "/consulta"))
        if urlsplit(action).hostname != urlsplit(self.BASE).hostname:
            raise ValueError("Formulário PublicJud aponta a outro domínio")
        fields = {x["name"]: x.get("value", "") for x in form.select("[name]")}
        for term in ("imóvel", "leilão", "praça"):
            data = dict(fields)
            data.update(
                {
                    "data[Diario][estado]": "26",
                    "data[Diario][periodo_leilao]": "1",
                    "data[Diario][termo]": term,
                }
            )
            try:
                body, _ = self.http.post_publico(action, data)
                self.metrics["Consultas PublicJud"] += 1
                seen = set()
                for _ in range(self.paginas):
                    soup = BeautifulSoup(body, "html.parser")
                    signature = tuple(
                        a["href"]
                        for a in soup.select("a[href]")
                        if re.fullmatch(r"/edital/\d+", a["href"])
                    )
                    if signature in seen:
                        break
                    seen.add(signature)
                    self.metrics["Páginas PublicJud"] += 1
                    for href in signature:
                        link = urljoin(self.BASE, href)
                        if link not in urls:
                            urls.append(link)
                        if self.limite is not None and len(urls) >= self.limite:
                            return urls[: self.limite]
                    next_link = soup.select_one(
                        'a[rel="next"], li.next:not(.disabled) a[href], span.next a[href]'
                    )
                    if not next_link:
                        break
                    following = urljoin(self.BASE, next_link["href"])
                    if urlsplit(following).hostname != urlsplit(self.BASE).hostname:
                        break
                    body, _ = self.http.get(following)
                else:
                    self.avisos.append(f"Teto de páginas PublicJud para termo {term}")
            except Exception as exc:
                if not urls:
                    raise
                self.avisos.append(f"Consulta PublicJud {term}: {exc}")
                break
        self.parada = "Consultas e paginação pública concluídas"
        return urls

    def extrair(self, url):
        html, path = self.http.get(url)
        return self.parse(html, url, path)

    @classmethod
    def parse(cls, html, url, path=""):
        soup = BeautifulSoup(html, "html.parser", parse_only=SoupStrainer("table"))
        metadata = {}
        for th in soup.select("th"):
            td = th.find_next_sibling("td")
            if td:
                metadata.setdefault(th.get_text(" ", strip=True).rstrip(":"), td)

        def field(name):
            return metadata[name].get_text(" ", strip=True) if name in metadata else ""

        content = field("Conteúdo")
        if not content:
            raise ValueError("Conteúdo público do edital não localizado")
        lot = Lote(
            fonte=cls.nome,
            url=url,
            codigo=url.rstrip("/").rsplit("/", 1)[-1],
            cidade=field("Cidade/UF"),
            vara=field("Vara"),
            status=field("Situação"),
            html_path=path,
        )
        # The main process is explicitly labelled; citations elsewhere aren't its CNJ.
        m = re.search(
            r"PROCESSO\s*(?:N[º°o.]*)?\s*:\s*(\d{7}-\d{2}\.\d{4}\.\d\.\d{2}\.\d{4})",
            content,
            re.I,
        )
        if m:
            lot.processo = m[1]
        action = re.search(r"A[ÇC][ÃA]O\s*:\s*(.+?)(?=PROCESSO)", content, re.I)
        if action:
            lot.classe = action[1].strip()
        for label, attr in (
            (r"EXEQUENTE\(S\)/AUTOR\(ES\)", "autor"),
            (r"EXECUTADO\(S\)/R[ÉE]U\(S\)", "reu"),
        ):
            found = re.search(
                label + r"\s*:\s*(.+?)(?=EXECUTADO|TERCEIRO|O\(A\) MM|\bLOTE\b)",
                content,
                re.I,
            )
            if found:
                setattr(lot, attr, found[1].strip())
        for a in metadata.get("Anexo", soup.new_tag("div")).select("a[href]"):
            link = urljoin(url, a["href"])
            if ".pdf" in urlsplit(link).path.lower():
                lot.documentos.append({"url": link, "tipo": "Edital público PublicJud"})
                lot.pdfs.append(link)
        lot.qualificacao["texto_edital_publico"] = {"texto": content, "url": url}
        lot.qualificacao["publicacao_edital"] = {
            "fonte": cls.nome,
            "url": url,
            "data": "",
            "processo": lot.processo,
            "texto": content,
            "links": [
                urljoin(url, a["href"]) for a in metadata["Conteúdo"].select("a[href]")
            ],
            "tipo": "Edital de abertura",
            "edital": True,
            "classe": lot.classe,
            "vara": lot.vara,
        }
        analisar_edital_texto(lot, content, url, fonte=cls.nome)
        if (
            not lot.natureza
            and re.search(r"Justi[çc]a Estadual|\bTJSP\b", field("Justiça"), re.I)
            and not re.search(r"leil[ãa]o extrajudicial", content, re.I)
        ):
            lot.natureza = "Judicial"
        if (
            not lot.objeto
            and len(set(re.findall(r"\bLOTE\s+(\d+)\b", content, re.I))) <= 1
        ):
            description = re.search(
                r"DESCRI[ÇC][ÃA]O DO\(S\) BEM\(NS\)\s*:\s*(.+?)(?=MATR[ÍI]CULA|CONTRIBUINTE|VALOR DE AVALIA)",
                content,
                re.I,
            )
            if description:
                lot.objeto = description[1].strip()
        lot.imovel = lot.objeto
        # A notice covering several properties remains a lead until each is identified.
        blocks = re.findall(r"\bLOTE\s+(\d+)\b", content, re.I)
        if len(set(blocks)) > 1:
            lot.divergencia_critica = True
            lot.pendencias.append(
                "Edital PublicJud com vários lotes; identificar cada imóvel antes de contar"
            )
        lot.observacoes += "\nEdital público PublicJud; datas e valores do conteúdo prevalecem sobre rótulos de resumo, sujeitos à confirmação."
        return lot
