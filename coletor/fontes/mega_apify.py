from __future__ import annotations

import os
import json
import re
import time
from datetime import datetime
from decimal import Decimal
from pathlib import Path
from urllib.parse import quote, urlsplit
from zoneinfo import ZoneInfo

import requests

from .base import Fonte
from ..evidencias import agora
from ..filtros import CORTE
from ..modelos import Lote, Praca


class MegaApifyError(RuntimeError):
    pass


def _first(item, *keys):
    for key in keys:
        value = item.get(key)
        if value not in (None, ""):
            return value
    return None


def _money(value):
    if value is None or value == "":
        return None
    if isinstance(value, str):
        match = re.search(r"(?:R\$\s*)?([\d.]+,\d{2})", value)
        if match:
            value = match.group(1).replace(".", "").replace(",", ".")
    try:
        result = Decimal(str(value))
    except Exception:
        return None
    return result if result.is_finite() and result >= 0 else None


def _date(value):
    if not value:
        return None
    text = str(value).strip()
    for pattern in ("%d/%m/%Y às %H:%M", "%d/%m/%Y as %H:%M", "%d/%m/%Y"):
        try:
            return datetime.strptime(text, pattern)
        except ValueError:
            pass
    try:
        parsed = datetime.fromisoformat(text.replace("Z", "+00:00"))
        if parsed.tzinfo:
            parsed = parsed.astimezone(ZoneInfo("America/Sao_Paulo")).replace(
                tzinfo=None
            )
        return parsed
    except ValueError:
        return None


def _round_count(item):
    raw = _first(item, "quantidadePracas", "numeroPracas")
    if raw is not None:
        match = re.search(r"\d+", str(raw))
        if match:
            return max(1, int(match.group()))
    if _first(item, "valorTerceiraPraca", "dataTerceiraPraca") is not None:
        return 3
    if _first(item, "valorSegundaPraca", "dataSegundaPraca") is not None:
        return 2
    if _first(item, "valorPrimeiraPraca", "dataPrimeiraPraca") is not None:
        return 1
    return 1


class MegaApify(Fonte):
    """Mega Leilões Actor through Apify; calls are explicitly opt-in and capped."""

    nome = "Mega / Apify"
    ACTOR_ID = "joaosanti86~mega-leiloes-brasil-monitor"
    API = "https://api.apify.com/v2"

    def __init__(
        self,
        http,
        limite=None,
        *,
        api_token=None,
        max_resultados=200,
        teto_usd=1.0,
        preco_minimo=CORTE,
        dataset_path=None,
        actor_id=None,
        input_path=None,
        paginas=100,
        session=None,
    ):
        super().__init__(http, limite)
        self.dataset_path = Path(dataset_path) if dataset_path else None
        self.actor_id = (actor_id or self.ACTOR_ID).replace("/", "~")
        if not re.fullmatch(r"[A-Za-z0-9_-]+(?:~[A-Za-z0-9_-]+)?", self.actor_id):
            raise ValueError("Identificador de Actor inválido")
        self.input_path = Path(input_path) if input_path else None
        token = api_token if api_token is not None else os.getenv("APIFY_API_TOKEN", "")
        if not token and not self.dataset_path:
            raise MegaApifyError(
                "APIFY_API_TOKEN não está configurado. Defina o token no ambiente "
                "PowerShell antes de executar o Actor."
            )
        if max_resultados < 1:
            raise ValueError("max_resultados precisa ser positivo")
        if teto_usd <= 0:
            raise ValueError("teto_usd precisa ser maior que zero")
        self.max_resultados = min(max_resultados, limite) if limite else max_resultados
        self.teto_usd = float(teto_usd)
        self.preco_minimo = Decimal(str(preco_minimo))
        if not self.preco_minimo.is_finite() or self.preco_minimo < 0:
            raise ValueError("preco_minimo precisa ser um valor não negativo")
        self.session = session or requests.Session()
        if token:
            self.session.headers.update(
                {
                    "Authorization": f"Bearer {token}",
                    "Accept": "application/json",
                    "Content-Type": "application/json",
                }
            )
        self.items: dict[str, dict] = {}
        self.capturas = {}
        self.run_id = ""
        self.run_url = ""
        self.metrics = {
            "Chamadas Apify": 0,
            "Itens Apify": 0,
            "Execução Apify": "",
            "URL execução Apify": "",
        }

    def _json_request(self, method, url, *, timeout, **kwargs):
        try:
            response = self.session.request(method, url, timeout=timeout, **kwargs)
        except requests.RequestException as exc:
            raise MegaApifyError(
                f"Falha de rede ao consultar a API Apify ({type(exc).__name__})."
            ) from None
        if not response.ok:
            detail = re.sub(r"\s+", " ", response.text or "")[:400]
            raise MegaApifyError(
                f"API Apify respondeu HTTP {response.status_code}"
                + (f": {detail}" if detail else ".")
            )
        try:
            return response.json()
        except ValueError:
            raise MegaApifyError("A API Apify retornou JSON inválido.") from None

    def listar(self):
        if self.limite is not None and self.limite <= 0:
            return []
        if self.dataset_path:
            payload = json.loads(self.dataset_path.read_text(encoding="utf-8"))
            if isinstance(payload, dict):
                self.run_id = str(payload.get("run_id") or "")
                data = payload.get("items")
            else:
                data = payload
            if not isinstance(data, list):
                raise MegaApifyError(
                    "Arquivo do dataset Apify precisa conter uma lista de itens."
                )
            if data and isinstance(data[0], dict) and "canal_coleta" in data[0]:
                self.capturas = {
                    l["url"]: l for l in data if l.get("canal_coleta") == self.nome
                }
                self.metrics["Itens Apify"] = len(self.capturas)
                return list(self.capturas)[: self.max_resultados]
            return self._index_items(data)

        input_data = {
            "categoria": "imoveis",
            "ufs": ["SP"],
            "tipoLeilao": "judicial",
            "ordenacao": "menor_preco",
            "precoMinimo": float(self.preco_minimo),
            "somenteSemLances": False,
            "somenteAbertos": True,
            "maxResultados": self.max_resultados,
            "apenasNovas": False,
        }
        if self.input_path:
            supplied = json.loads(self.input_path.read_text(encoding="utf-8"))
            if not isinstance(supplied, dict):
                raise ValueError("Input Apify precisa ser objeto JSON")
            input_data.update(supplied)
            # Preserve selection parameters for the current actor. An alternate
            # actor's schema is explicit and its output remains subject to filters.
            if self.actor_id == self.ACTOR_ID:
                input_data.update(
                    precoMinimo=float(self.preco_minimo),
                    maxResultados=self.max_resultados,
                    apenasNovas=False,
                    ufs=["SP"],
                    categoria="imoveis",
                    tipoLeilao="judicial",
                )
        params = {
            "waitForFinish": 60,
            "timeout": 3600,
            "memory": 512,
            "maxTotalChargeUsd": self.teto_usd,
        }
        run_response = self._json_request(
            "POST",
            f"{self.API}/actors/{self.actor_id}/runs",
            timeout=(15, 75),
            params=params,
            json=input_data,
        )
        run = run_response.get("data", {})
        self.run_id = str(run.get("id") or "")
        if not self.run_id:
            raise MegaApifyError(
                "A API Apify não retornou o identificador da execução."
            )
        self.run_url = str(run.get("consoleUrl") or "")
        if not self.run_url:
            self.run_url = f"https://console.apify.com/view/runs/{self.run_id}"
        self.metrics["Chamadas Apify"] += 1
        self.metrics["Execução Apify"] = self.run_id
        self.metrics["URL execução Apify"] = self.run_url
        status = str(run.get("status") or "")
        deadline = time.monotonic() + 3600
        while status not in {"SUCCEEDED", "FAILED", "ABORTED", "TIMED-OUT"}:
            if time.monotonic() >= deadline:
                raise MegaApifyError(
                    "Tempo máximo de espera da execução Apify excedido."
                )
            time.sleep(3)
            result = self._json_request(
                "GET",
                f"{self.API}/actor-runs/{quote(self.run_id, safe='')}",
                timeout=(15, 30),
            )
            run = result.get("data", {})
            status = str(run.get("status") or "")
        if status != "SUCCEEDED":
            message = str(run.get("statusMessage") or status)[:300]
            raise MegaApifyError(f"Execução do Actor terminou como {message}.")
        self.metrics["Actor Apify"] = self.actor_id
        self.metrics["Custo Apify USD"] = run.get("usageTotalUsd")
        dataset_id = str(run.get("defaultDatasetId") or "")
        if not dataset_id:
            raise MegaApifyError("Execução concluída sem dataset padrão.")
        data = self._json_request(
            "GET",
            f"{self.API}/datasets/{quote(dataset_id, safe='')}/items",
            timeout=(15, 60),
            params={
                "format": "json",
                "clean": "true",
                "limit": self.max_resultados,
                "offset": 0,
            },
        )
        if not isinstance(data, list):
            raise MegaApifyError("Dataset do Actor veio em formato inesperado.")
        archive = self.http.cache / "apify" / f"{self.run_id}.json"
        archive.parent.mkdir(parents=True, exist_ok=True)
        archive.write_text(
            json.dumps(
                {"run_id": self.run_id, "items": data}, ensure_ascii=False, indent=2
            ),
            encoding="utf-8",
        )
        self.metrics["Dataset local"] = str(archive)
        if len(data) < self.max_resultados:
            self.avisos.append(
                f"Actor retornou {len(data)} itens para limite solicitado de {self.max_resultados}; "
                "limite local não atingido. Conferir cobertura e paginação do fornecedor."
            )
        return self._index_items(data)

    def _index_items(self, data):
        for item in data:
            if not isinstance(item, dict):
                continue
            url = _first(item, "linkOferta", "url", "urlOferta")
            if isinstance(url, str) and url.startswith("https://"):
                self.items[url] = item
        self.metrics["Itens Apify"] = len(self.items)
        if not self.items:
            self.avisos.append(
                "A execução terminou sem itens com link de oferta HTTPS."
            )
        return list(self.items)[: self.max_resultados]

    def extrair(self, url):
        if url in self.capturas:
            fields = self.capturas[url].copy()
            fields["coletado_em"] = datetime.fromisoformat(fields["coletado_em"])
            if fields.get("processo_data_consulta"):
                fields["processo_data_consulta"] = datetime.fromisoformat(
                    fields["processo_data_consulta"]
                )
            fields["pracas"] = [
                Praca(
                    p["numero"],
                    _date(p["data"]),
                    _money(p["minimo"]),
                    p.get("horario_confirmado", True),
                )
                for p in fields["pracas"]
            ]
            lot = Lote(**fields)
        else:
            lot = self._extrair_item(url)
        if not lot.objeto and re.search(
            r"direitos|parte ideal|fração ideal|nua propriedade", lot.imovel, re.I
        ):
            lot.objeto = lot.imovel
        if not lot.processo and urlsplit(url).hostname in {
            "megaleiloes.com.br",
            "www.megaleiloes.com.br",
        }:
            from .mega import Mega

            try:
                detalhe = Mega(self.http).extrair(url)
            except (OSError, RuntimeError, requests.RequestException) as exc:
                lot.pendencias.append(f"Detalhe público Mega indisponível: {exc}")
            else:
                if detalhe.codigo.casefold() == lot.codigo.casefold():
                    lot.processo = detalhe.processo
                    for campo in (
                        "objeto",
                        "cidade",
                        "natureza",
                        "classe",
                        "matricula",
                        "cartorio",
                        "reu",
                    ):
                        if not getattr(lot, campo) and getattr(detalhe, campo):
                            setattr(lot, campo, getattr(detalhe, campo))
                    lot.vara = lot.vara or detalhe.vara
                    lot.autor = lot.autor or detalhe.autor
                    lot.pdfs = list(dict.fromkeys(lot.pdfs + detalhe.pdfs))
                    documentos = {d["url"]: d for d in lot.documentos}
                    for doc in detalhe.documentos:
                        documentos.setdefault(doc["url"], doc)
                    lot.documentos = list(documentos.values())
                else:
                    lot.pendencias.append(
                        "Detalhe Mega não confirmou o código do lote; dados não transferidos"
                    )
        return lot

    def _extrair_item(self, url):
        item = self.items[url]
        stages = _round_count(item)
        rounds = []
        stage_keys = (
            (1, "PrimeiraPraca"),
            (2, "SegundaPraca"),
            (3, "TerceiraPraca"),
        )
        for number, suffix in stage_keys:
            if number > stages:
                continue
            price = _money(
                _first(
                    item, f"valor{suffix}", f"lanceMinimo{number}", f"minimo{number}"
                )
            )
            date = _date(_first(item, f"data{suffix}", f"data{number}Praca"))
            if number == 1 and stages == 1 and price is None:
                # Current bid is not proof of the minimum; retain the stage as unknown.
                price = _money(_first(item, "valorMinimo", "lanceMinimo"))
            rounds.append(Praca(number, date, price))
        if not rounds:
            rounds = [Praca(1, None, None)]

        nature_value = str(_first(item, "tipoLeilao", "natureza") or "")
        if re.search(r"extrajudicial|fiduci", nature_value, re.I):
            nature = "Extrajudicial"
        elif re.search(r"judicial", nature_value, re.I):
            nature = "Judicial"
        else:
            nature = ""

        pdfs = []
        documents = []
        for key, label in (
            ("editalUrl", "Edital a confirmar"),
            ("urlEdital", "Edital a confirmar"),
            ("laudoUrl", "Laudo de avaliação"),
            ("urlLaudo", "Laudo de avaliação"),
        ):
            value = item.get(key)
            if (
                isinstance(value, str)
                and value.startswith("https://")
                and value not in pdfs
            ):
                pdfs.append(value)
                documents.append({"url": value, "tipo": label})
        for value in (
            item.get("documentos", [])
            or item.get("anexos", [])
            or item.get("anexosPdf", [])
            or item.get("pdfs", [])
        ):
            if isinstance(value, str):
                doc_url, label = value, "Edital a confirmar"
            elif isinstance(value, dict):
                doc_url = _first(value, "url", "href", "link")
                label = str(
                    _first(value, "tipo", "nome", "label") or "Edital a confirmar"
                )
            else:
                continue
            if (
                isinstance(doc_url, str)
                and doc_url.startswith("https://")
                and doc_url not in pdfs
            ):
                pdfs.append(doc_url)
                documents.append({"url": doc_url, "tipo": label})

        code = str(_first(item, "codigoLote", "idLote", "codigo") or "")
        description = str(_first(item, "descricao", "description") or "")
        process = str(_first(item, "numeroProcesso", "processo", "cnj") or "")
        if not process:
            match = re.search(r"\b\d{7}-\d{2}\.\d{4}\.\d\.\d{2}\.\d{4}\b", description)
            process = match.group(0) if match else ""
        registration = str(_first(item, "matricula", "numeroMatricula") or "")
        if not registration:
            match = re.search(
                r"matr[ií]cula(?:\s+n[º°.]?)?\s*[:#-]?\s*([\d.]+)",
                description,
                re.I,
            )
            registration = match.group(1) if match else ""
        registry = str(_first(item, "cartorio", "cri") or "")
        if not registry:
            match = re.search(
                r"(?:cart[oó]rio|CRI)\s*:?\s*([^\n;]+)", description, re.I
            )
            registry = match.group(1).strip() if match else ""
        descriptions = []
        for label, keys in (
            ("Leilão", ("nomeLeilao", "leilao")),
            ("Banco", ("banco", "instituicao")),
            ("Desconto anunciado", ("descontoPercentual",)),
            ("Lances registrados", ("totalLances",)),
            ("Descrição", ("descricao", "description")),
            ("Processo indicado", ("numeroProcesso", "processo", "cnj")),
            ("Matrícula indicada", ("matricula", "numeroMatricula")),
            ("Cartório indicado", ("cartorio", "cri")),
        ):
            value = _first(item, *keys)
            if value is not None:
                descriptions.append(f"{label}: {value}")

        return Lote(
            fonte=self.nome,
            url=url,
            codigo=code,
            imovel=str(_first(item, "titulo", "title") or ""),
            objeto=str(_first(item, "objeto") or ""),
            cidade=str(_first(item, "cidade", "municipio") or ""),
            categoria=str(_first(item, "categoriaUrl", "categoria") or ""),
            natureza=nature,
            status=str(_first(item, "status", "situacao") or ""),
            processo=process,
            classe=str(_first(item, "classe", "classeProcessual") or ""),
            vara=str(_first(item, "vara", "juizo") or ""),
            autor=str(_first(item, "autor", "exequente") or ""),
            reu=str(_first(item, "reu", "executado") or ""),
            matricula=registration,
            cartorio=registry,
            pracas=rounds,
            pdfs=pdfs,
            canal_coleta=self.nome,
            observacoes="; ".join(descriptions),
            documentos=documents,
            qualificacao={"apify_run_id": self.run_id},
            coletado_em=agora(),
        )
