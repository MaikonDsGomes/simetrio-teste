"""Consulta pública por CNJ; não acessa autos protegidos nem resolve captcha."""

import re
from datetime import datetime
from pathlib import Path
from urllib.parse import urlencode, urljoin, urlsplit
from bs4 import BeautifulSoup
from ..evidencias import registrar, agora
from ..filtros import cnj_valido

UNIFICADA = "https://eproc1g.tjsp.jus.br/eproc/externo_controlador.php?acao=tjsp@consulta_unificada_publica/consultar"


def url_esaj(cnj, segundo=False):
    params = {
        "cbPesquisa": "NUMPROC",
        "dadosConsulta.tipoNuProcesso": "UNIFICADO",
        "numeroDigitoAnoUnificado": cnj[:15],
        "foroNumeroUnificado": cnj[-4:],
        "dadosConsulta.valorConsultaNuUnificado": cnj,
        "dadosConsulta.valorConsulta": "",
    }
    return (
        f"https://esaj.tjsp.jus.br/{'cposg' if segundo else 'cpopg'}/search.do?"
        + urlencode(params)
    )


def parse_esaj(html, cnj, url):
    soup = BeautifulSoup(html, "html.parser")
    num = soup.select_one("#numeroProcesso")
    if not num or re.sub(r"\D", "", num.get_text()) != re.sub(r"\D", "", cnj):
        text = soup.get_text(" ", strip=True)
        estado = (
            "Não confirmado após migração"
            if re.search(r"migrad|migra[çc][ãa]o|transferido.{0,30}eproc", text, re.I)
            else "Captcha / intervenção manual"
            if re.search(r"captcha|verifique que|não sou um robô", text, re.I)
            else "Acesso restrito"
            if re.search(r"segredo de justiça|autentica|login", text, re.I)
            else "Não localizado na consulta pública"
        )
        return {
            "estado": estado,
            "url": url,
            "campos": {},
            "partes": [],
            "movimentos": [],
            "recursos": [],
        }
    selectors = {
        "classe": "#classeProcesso",
        "assunto": "#assuntoProcesso",
        "foro": "#foroProcesso",
        "vara": "#varaProcesso",
        "juiz": "#juizProcesso",
        "distribuicao": "#dataHoraDistribuicaoProcesso",
        "valor_causa": "#valorAcaoProcesso",
    }
    campos = {
        key: el.get_text(" ", strip=True)
        for key, sel in selectors.items()
        if (el := soup.select_one(sel))
    }
    partes = []
    for row in soup.select("#tableTodasPartes tr") or soup.select(
        "#tablePartesPrincipais tr"
    ):
        role = row.select_one(".tipoDeParticipacao")
        cell = row.select_one(".nomeParteEAdvogado")
        if role and cell:
            # Name is the first textual segment, before the lawyer spans/br.
            first = cell.get_text("|", strip=True).split("|")[0]
            partes.append(
                {
                    "papel": role.get_text(" ", strip=True).strip("\xa0 "),
                    "nome": first,
                    "detalhes": cell.get_text(" ", strip=True),
                }
            )
    movimentos = []
    for row in soup.select(
        "#tabelaTodasMovimentacoes tr, #tabelaUltimasMovimentacoes tr"
    ):
        cells = row.select("td")
        if len(cells) >= 2:
            date = cells[0].get_text(" ", strip=True)
            if re.fullmatch(r"\d{2}/\d{2}/\d{4}", date):
                movimentos.append(
                    {"data": date, "texto": cells[-1].get_text(" ", strip=True)}
                )
    recursos = []
    for a in soup.select("a[href]"):
        u = urljoin(url, a["href"])
        if "/cposg/" in u and urlsplit(u).hostname == "esaj.tjsp.jus.br":
            recursos.append({"url": u, "texto": a.get_text(" ", strip=True)})
    relacionados = []
    for node in soup.select("a[href]"):
        link = urljoin(url, node["href"])
        if urlsplit(link).hostname != "esaj.tjsp.jus.br" or "/cpopg/" not in link:
            continue
        number = re.search(
            r"\d{7}-\d{2}\.\d{4}\.8\.26\.\d{4}", node.get_text(" ", strip=True)
        )
        context = node.parent.get_text(" ", strip=True)[:250] if node.parent else ""
        role = re.search(r"principal|apenso|incidente|dependente", context, re.I)
        if number and role and number[0] != cnj and cnj_valido(number[0]):
            record = {"processo": number[0], "tipo": role[0], "url": link}
            if record not in relacionados:
                relacionados.append(record)
    return {
        "estado": "Parcial - capa pública e movimentos disponíveis",
        "url": url,
        "campos": campos,
        "partes": partes,
        "movimentos": movimentos,
        "recursos": recursos,
        "relacionados": relacionados,
    }


class TJSP:
    def __init__(
        self, http, *, segundo_grau=False, max_relacionados=0, limite_processos=None
    ):
        self.http = http
        self.segundo_grau = segundo_grau
        self.resultados = {}
        self.max_relacionados = max_relacionados
        self.limite_processos = limite_processos

    def consultar_unificada(self, cnj):
        body, _ = self.http.get(UNIFICADA)
        soup = BeautifulSoup(body, "html.parser")
        form = soup.select_one("form")
        if not form or not form.select_one('input[name="num_processo"]'):
            return {
                "estado": "Consulta unificada exige intervenção manual",
                "url": UNIFICADA,
                "campos": {},
                "partes": [],
                "movimentos": [],
                "recursos": [],
            }
        # A displayed challenge must be completed by the user.
        captcha = form.select_one('input[name="hdnInfraCaptcha"]')
        if (
            form.select_one('input[name*="captcha"]:not([type="hidden"]), .g-recaptcha')
            or captcha
            and captcha.get("value") not in ("0", "")
        ):
            return {
                "estado": "Captcha / intervenção manual",
                "url": UNIFICADA,
                "campos": {},
                "partes": [],
                "movimentos": [],
                "recursos": [],
            }
        action = urljoin(UNIFICADA, form.get("action") or UNIFICADA)
        if urlsplit(action).hostname != "eproc1g.tjsp.jus.br":
            raise ValueError(
                "Formulário unificado mudou de origem; conferência necessária"
            )
        data = {
            i["name"]: i.get("value", "")
            for i in form.select('input[type="hidden"][name]')
        }
        selected = form.select_one('select[name="instancia"] option[selected]')
        data.update(
            num_processo=re.sub(r"\D", "", cnj),
            instancia=selected.get("value", "SP") if selected else "SP",
            sbmNovo="Consultar",
        )
        body, path = self.http.post_publico(action, data)
        result = parse_esaj(body, cnj, action)
        result["documento"] = path
        # Parse stable semantic public eproc fields only when the result page
        # actually identifies this CNJ. Unknown layouts remain assisted review.
        text = BeautifulSoup(body, "html.parser").get_text(" ", strip=True)
        if not result["campos"] and re.sub(r"\D", "", cnj) in re.sub(r"\D", "", text):
            result["estado"] = "Resultado unificado recebido; conferir página eproc"
        result["sistema"] = "Consulta Unificada / eproc"
        return result

    def consultar(self, cnj):
        if not cnj_valido(cnj):
            raise ValueError("CNJ inválido")
        if cnj in self.resultados:
            return self.resultados[cnj]
        url = url_esaj(cnj)
        try:
            body, path = self.http.get(url)
            result = parse_esaj(body, cnj, url)
            result["documento"] = path
            if not result["campos"]:
                result = self.consultar_unificada(cnj)
        except Exception as exc:
            result = {
                "estado": "Consulta indisponível",
                "url": url,
                "erro": str(exc),
                "campos": {},
                "partes": [],
                "movimentos": [],
                "recursos": [],
            }
        archive = Path(result["documento"]) if result.get("documento") else None
        result["consultado_em"] = (
            datetime.fromtimestamp(archive.stat().st_mtime).isoformat()
            if archive and archive.is_file()
            else agora().isoformat()
        )
        # Public unified page can direct to eproc. Never submit or authenticate
        # through undocumented/private endpoints.
        result["proxima_consulta"] = UNIFICADA
        if self.segundo_grau and result["recursos"]:
            result["segundo_grau"] = []
            for rec in result["recursos"][:3]:
                try:
                    body, path = self.http.get(rec["url"])
                    result["segundo_grau"].append(
                        {
                            **rec,
                            "documento": path,
                            "estado": "Página pública recebida; conferir recurso",
                            "texto": BeautifulSoup(body, "html.parser").get_text(
                                " ", strip=True
                            )[:30000],
                        }
                    )
                except Exception as exc:
                    result["segundo_grau"].append(
                        {**rec, "estado": "Consulta indisponível", "erro": str(exc)}
                    )
        self.resultados[cnj] = result
        return result

    def enriquecer(self, lote):
        result = self.consultar(lote.processo)
        if self.max_relacionados and "vinculados" not in result:
            result["vinculados"] = []
            for related in result.get("relacionados", [])[: self.max_relacionados]:
                if (
                    self.limite_processos is not None
                    and len(self.resultados) >= self.limite_processos
                    and related["processo"] not in self.resultados
                ):
                    result["vinculados"].append(
                        {**related, "estado": "Teto de consultas atingido"}
                    )
                    continue
                linked = self.consultar(related["processo"])
                result["vinculados"].append(
                    {
                        **related,
                        "estado": linked["estado"],
                        "campos": linked.get("campos", {}),
                        "movimentos": linked.get("movimentos", []),
                        "consultado_em": linked.get("consultado_em", ""),
                    }
                )
        lote.processo_url_consulta = result["url"]
        lote.processo_consulta_status = result["estado"]
        lote.processo_sistema = result.get("sistema", "e-SAJ 1º grau")
        lote.processo_data_consulta = datetime_from(result["consultado_em"])
        lote.qualificacao["consulta_tjsp"] = result
        for campo in ("classe", "vara"):
            value = result["campos"].get(campo)
            if value:
                old = getattr(lote, campo)
                if old and old.casefold() != value.casefold():
                    lote.pendencias.append(
                        f"Divergência a conferir no TJSP: {campo}: {old} / {value}"
                    )
                setattr(lote, campo, value)
                registrar(
                    lote,
                    campo,
                    value,
                    fonte="TJSP",
                    url=result["url"],
                    documento=result.get("documento", ""),
                    tipo_ato="Capa processual",
                    consultado_em=result["consultado_em"],
                )
        autores = [
            p["nome"]
            for p in result["partes"]
            if re.fullmatch(
                r"reqte\.?|exeqte\.?|exequente|autor|requerente|credor",
                p["papel"],
                re.I,
            )
        ]
        if autores:
            lote.credor_processo = "; ".join(dict.fromkeys(autores))
            registrar(
                lote,
                "autor",
                lote.credor_processo,
                fonte="TJSP",
                url=result["url"],
                tipo_ato="Capa processual",
                documento=result.get("documento", ""),
                consultado_em=result["consultado_em"],
            )
        reus = [
            p["nome"]
            for p in result["partes"]
            if re.fullmatch(
                r"reqdo\.?|exectdo\.?|executado|réu|reu|requerido", p["papel"], re.I
            )
        ]
        if reus:
            lote.reu = "; ".join(dict.fromkeys(reus))
            registrar(
                lote,
                "reu",
                lote.reu,
                fonte="TJSP",
                url=result["url"],
                documento=result.get("documento", ""),
                tipo_ato="Capa processual",
                consultado_em=result["consultado_em"],
            )
        for field, pattern in (
            ("Terceiros interessados", r"interes"),
            ("Perito / leiloeiro", r"perito|gestor|leiloeiro"),
        ):
            names = [
                p["papel"] + ": " + p["nome"]
                for p in result["partes"]
                if re.search(pattern, p["papel"], re.I)
            ]
            if names:
                registrar(
                    lote,
                    "checklist:" + field,
                    "; ".join(dict.fromkeys(names)),
                    fonte="TJSP",
                    url=result["url"],
                    documento=result.get("documento", ""),
                    tipo_ato="Capa processual",
                    consultado_em=result["consultado_em"],
                )
        if result["movimentos"]:
            lote.processo_status = result["movimentos"][0]["texto"][:1000]
        if not result["campos"]:
            lote.pendencias.append(
                "TJSP: " + result["estado"] + "; " + result.get("erro", "")
            )
        return result


def datetime_from(value):
    from datetime import datetime

    return datetime.fromisoformat(value)
