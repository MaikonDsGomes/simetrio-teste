"""Consulta pública por CNJ; não acessa autos protegidos nem resolve captcha."""

import re
import json
import time
from datetime import datetime
from pathlib import Path
from urllib.parse import urlencode, urljoin, urlsplit
from bs4 import BeautifulSoup
from ..evidencias import registrar, agora
from ..filtros import cnj_valido
from ..logs import event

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


def _pagina_com_captcha(text):
    return bool(
        re.search(
            r"captcha|recaptcha|hcaptcha|verifique que|não sou um robô|nao sou um robo|"
            r"verify you are human|just a moment\.\.\.|confirme que você é humano",
            text,
            re.I,
        )
    )


def parse_esaj(html, cnj, url):
    soup = BeautifulSoup(html, "html.parser")
    text = soup.get_text(" ", strip=True)
    if _pagina_com_captcha(text) or soup.select_one(
        'iframe[src*="captcha"], iframe[src*="challenges.cloudflare.com"], '
        '.g-recaptcha, input[name*="captcha"]'
    ):
        return {
            "estado": "Captcha / intervenção manual",
            "url": url,
            "campos": {},
            "partes": [],
            "movimentos": [],
            "recursos": [],
        }
    num = soup.select_one("#numeroProcesso")
    if not num or re.sub(r"\D", "", num.get_text()) != re.sub(r"\D", "", cnj):
        estado = (
            "Não confirmado após migração"
            if re.search(r"migrad|migra[çc][ãa]o|transferido.{0,30}eproc", text, re.I)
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
        self,
        http,
        *,
        segundo_grau=False,
        max_relacionados=0,
        limite_processos=None,
        checkpoint_path=None,
        intervalo_captcha=60,
        max_retentativas_captcha=2,
    ):
        self.http = http
        self.segundo_grau = segundo_grau
        self.resultados = {}
        self.max_relacionados = max_relacionados
        self.limite_processos = limite_processos
        self.checkpoint_path = Path(checkpoint_path) if checkpoint_path else None
        self.intervalo_captcha = intervalo_captcha
        self.max_retentativas_captcha = max_retentativas_captcha
        self.lotes_por_cnj = {}
        self.captchas = {}
        self.resumo_retentativas = {
            "captchas_detectados": 0,
            "resolvidos": 0,
            "retornos_sem_captcha": 0,
            "falhas_apos_captcha": 0,
            "pendentes": 0,
            "tentativas_adicionais": 0,
            "esperas": 0,
        }

    @staticmethod
    def _eh_captcha(result):
        return "captcha" in str(result.get("estado", "")).casefold()

    @staticmethod
    def _snapshot_lote(lote):
        etapa = getattr(lote, "ultima_praca", None)
        return {
            "fonte": getattr(lote, "canal_coleta", "") or lote.fonte,
            "lote": lote.codigo,
            "url": lote.url,
            "imovel": lote.imovel,
            "cidade": lote.cidade,
            "cnj": lote.processo,
            "status_leilao": lote.status,
            "ultima_praca_data": str(etapa.data) if etapa and etapa.data else "",
            "ultima_praca_minimo": str(etapa.minimo)
            if etapa and etapa.minimo is not None
            else "",
        }

    def _salvar_checkpoint(self, estado="aguardando_retentativa"):
        if not self.checkpoint_path:
            return
        self.checkpoint_path.parent.mkdir(parents=True, exist_ok=True)
        dados = {
            "versao": 1,
            "fonte_processual": "TJSP/e-SAJ e consulta pública unificada",
            "estado": estado,
            "intervalo_segundos": self.intervalo_captcha,
            "maximo_retentativas": self.max_retentativas_captcha,
            "consultas": list(self.captchas.values()),
            "resumo": dict(self.resumo_retentativas),
            "atualizado_em": agora().isoformat(),
        }
        temporario = self.checkpoint_path.with_suffix(
            self.checkpoint_path.suffix + ".tmp"
        )
        temporario.write_text(
            json.dumps(dados, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        temporario.replace(self.checkpoint_path)

    def _registrar_captcha(self, lote, result):
        cnj = lote.processo
        entry = self.captchas.get(cnj)
        if entry is None:
            entry = {
                "cnj": cnj,
                "estado": "aguardando_retentativa",
                "consultas_totais": 1,
                "retentativas": 0,
                "tentativas": [
                    {
                        "numero": 1,
                        "tipo": "inicial",
                        "estado": result.get("estado", ""),
                        "consultado_em": result.get(
                            "consultado_em", agora().isoformat()
                        ),
                        "url": result.get("url", ""),
                    }
                ],
                "leiloes": [],
            }
            self.captchas[cnj] = entry
            self.resumo_retentativas["captchas_detectados"] += 1
            event("tjsp.captcha.detected", level="WARNING", outcome="blocked")
        snapshot = self._snapshot_lote(lote)
        if snapshot not in entry["leiloes"]:
            entry["leiloes"].append(snapshot)
        self._salvar_checkpoint()

    def repetir_captchas(self):
        """Retry only CNJs explicitly classified as CAPTCHA, in two bounded batches."""
        pendentes = [
            cnj
            for cnj, entry in self.captchas.items()
            if entry["estado"] == "aguardando_retentativa"
        ]
        if not pendentes:
            return dict(self.resumo_retentativas)
        if getattr(self.http, "offline", False):
            for cnj in pendentes:
                entry = self.captchas[cnj]
                entry["estado"] = "captcha_persistente_intervencao_manual"
                for lote in self.lotes_por_cnj.get(cnj, []):
                    nota = (
                        "TJSP: CAPTCHA registrado em modo offline; sem nova consulta, "
                        "requer conferência manual."
                    )
                    if nota not in lote.pendencias:
                        lote.pendencias.append(nota)
            self.resumo_retentativas["pendentes"] = len(pendentes)
            self._salvar_checkpoint("parcial")
            return dict(self.resumo_retentativas)
        for numero_tentativa in range(1, self.max_retentativas_captcha + 1):
            if not pendentes:
                break
            for cnj in pendentes:
                self.captchas[cnj]["estado"] = "aguardando_retentativa"
                self.captchas[cnj]["proxima_tentativa"] = numero_tentativa + 1
            self._salvar_checkpoint("aguardando_retentativa")
            event(
                "tjsp.captcha.retry_wait", outcome="started", attempt=numero_tentativa
            )
            time.sleep(self.intervalo_captcha)
            self.resumo_retentativas["esperas"] += 1
            ainda_pendentes = []
            for cnj in pendentes:
                entry = self.captchas[cnj]
                self.resultados.pop(cnj, None)
                result = self.consultar(cnj, force_refresh=True)
                event(
                    "tjsp.captcha.retry_finished",
                    attempt=numero_tentativa,
                    outcome="blocked"
                    if self._eh_captcha(result)
                    else "success"
                    if result.get("campos")
                    else "failure",
                )
                entry["consultas_totais"] += 1
                entry["retentativas"] = numero_tentativa
                entry["tentativas"].append(
                    {
                        "numero": entry["consultas_totais"],
                        "tipo": "repeticao_automatica",
                        "estado": result.get("estado", ""),
                        "consultado_em": result.get(
                            "consultado_em", agora().isoformat()
                        ),
                        "url": result.get("url", ""),
                    }
                )
                result["retentativas_captcha"] = numero_tentativa
                result["consultas_totais_captcha"] = entry["consultas_totais"]
                if self._eh_captcha(result):
                    entry["estado"] = "captcha_persistente"
                    ainda_pendentes.append(cnj)
                else:
                    if result.get("campos"):
                        entry["estado"] = "resolvido"
                    elif (
                        result.get("erro")
                        or result.get("estado") == "Consulta indisponível"
                    ):
                        entry["estado"] = "falha_apos_captcha"
                    else:
                        entry["estado"] = "retorno_sem_captcha"
                    entry.pop("proxima_tentativa", None)
                for lote in self.lotes_por_cnj.get(cnj, []):
                    if not self._eh_captcha(result):
                        lote.pendencias = [
                            item
                            for item in lote.pendencias
                            if "captcha" not in item.casefold()
                            or not item.startswith("TJSP:")
                        ]
                    self.enriquecer(lote)
                    lote.qualificacao["consulta_tjsp"]["retentativas_captcha"] = (
                        numero_tentativa
                    )
                    lote.qualificacao["consulta_tjsp"]["consultas_totais_captcha"] = (
                        entry["consultas_totais"]
                    )
                    if not self._eh_captcha(result):
                        nota = (
                            "TJSP: CAPTCHA inicial não reapareceu após "
                            f"{numero_tentativa} repetição(ões); "
                            + (
                                "capa pública atualizada."
                                if result.get("campos")
                                else "resposta sem CAPTCHA, mas sem dados processuais confirmados."
                            )
                        )
                        if nota not in lote.observacoes:
                            lote.observacoes = f"{lote.observacoes} {nota}".strip()
                if (
                    self._eh_captcha(result)
                    and numero_tentativa >= self.max_retentativas_captcha
                ):
                    entry["estado"] = "captcha_persistente_intervencao_manual"
                    entry.pop("proxima_tentativa", None)
                    for lote in self.lotes_por_cnj.get(cnj, []):
                        nota = (
                            "TJSP: CAPTCHA persistiu após "
                            f"{self.max_retentativas_captcha} repetições automáticas "
                            f"({self.max_retentativas_captcha + 1} consultas no total); "
                            "conferir manualmente."
                        )
                        if nota not in lote.pendencias:
                            lote.pendencias.append(nota)
                self._salvar_checkpoint()
            pendentes = ainda_pendentes
            if numero_tentativa >= self.max_retentativas_captcha:
                break
        self.resumo_retentativas["tentativas_adicionais"] = sum(
            entry["retentativas"] for entry in self.captchas.values()
        )
        self.resumo_retentativas["resolvidos"] = sum(
            entry["estado"] == "resolvido" for entry in self.captchas.values()
        )
        self.resumo_retentativas["retornos_sem_captcha"] = sum(
            entry["estado"] == "retorno_sem_captcha" for entry in self.captchas.values()
        )
        self.resumo_retentativas["falhas_apos_captcha"] = sum(
            entry["estado"] == "falha_apos_captcha" for entry in self.captchas.values()
        )
        self.resumo_retentativas["pendentes"] = sum(
            entry["estado"] == "captcha_persistente_intervencao_manual"
            for entry in self.captchas.values()
        )
        self._salvar_checkpoint(
            "concluido" if self.resumo_retentativas["pendentes"] == 0 else "parcial"
        )
        return dict(self.resumo_retentativas)

    def consultar_unificada(self, cnj, *, force_refresh=False):
        body, _ = self.http.get(UNIFICADA, force_refresh=force_refresh)
        soup = BeautifulSoup(body, "html.parser")
        if _pagina_com_captcha(soup.get_text(" ", strip=True)):
            return {
                "estado": "Captcha / intervenção manual",
                "url": UNIFICADA,
                "campos": {},
                "partes": [],
                "movimentos": [],
                "recursos": [],
            }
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
            or soup.select_one(
                'iframe[src*="captcha"], iframe[src*="challenges.cloudflare.com"]'
            )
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
        body, path = self.http.post_publico(action, data, force_refresh=force_refresh)
        result = parse_esaj(body, cnj, action)
        result["documento"] = path
        # Parse stable semantic public eproc fields only when the result page
        # actually identifies this CNJ. Unknown layouts remain assisted review.
        text = BeautifulSoup(body, "html.parser").get_text(" ", strip=True)
        if not result["campos"] and re.sub(r"\D", "", cnj) in re.sub(r"\D", "", text):
            result["estado"] = "Resultado unificado recebido; conferir página eproc"
        result["sistema"] = "Consulta Unificada / eproc"
        return result

    def consultar(self, cnj, *, force_refresh=False):
        if not cnj_valido(cnj):
            raise ValueError("CNJ inválido")
        if cnj in self.resultados:
            return self.resultados[cnj]
        url = url_esaj(cnj)
        try:
            body, path = self.http.get(url, force_refresh=force_refresh)
            result = parse_esaj(body, cnj, url)
            result["documento"] = path
            if not result["campos"]:
                captcha_esaj = self._eh_captcha(result)
                fallback = self.consultar_unificada(cnj, force_refresh=force_refresh)
                if captcha_esaj and not fallback.get("campos"):
                    fallback["estado_fallback"] = fallback.get("estado", "")
                    fallback["url_captcha"] = url
                    fallback["estado"] = "Captcha / intervenção manual"
                result = fallback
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
        if lote.processo:
            vinculados = self.lotes_por_cnj.setdefault(lote.processo, [])
            if not any(item is lote for item in vinculados):
                vinculados.append(lote)
        result = self.consultar(lote.processo)
        if self._eh_captcha(result):
            self._registrar_captcha(lote, result)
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
            nota = "TJSP: " + result["estado"] + "; " + result.get("erro", "")
            if nota not in lote.pendencias:
                lote.pendencias.append(nota)
        return result


def datetime_from(value):
    from datetime import datetime

    return datetime.fromisoformat(value)
