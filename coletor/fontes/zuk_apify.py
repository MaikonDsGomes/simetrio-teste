"""Zuk actor owned by the project user, executed through the Apify API."""

from __future__ import annotations

import hashlib
import json
import os
import re
import time
from datetime import datetime
from decimal import Decimal
from pathlib import Path
from urllib.parse import quote

import requests

from ..evidencias import agora
from ..filtros import CORTE
from ..modelos import Lote, Praca
from .base import Fonte


def _first(item, *keys):
    return next((item[k] for k in keys if item.get(k) not in (None, "")), None)


def _money(value):
    if value in (None, ""):
        return None
    if isinstance(value, str):
        match = re.search(r"(?:R\$\s*)?([\d.]+,\d{2})", value)
        if match:
            value = match[1].replace(".", "").replace(",", ".")
    try:
        result = Decimal(str(value))
        return result if result.is_finite() and result >= 0 else None
    except Exception:
        return None


def _date(value):
    if not value:
        return None
    for fmt in ("%d/%m/%Y às %H:%M", "%d/%m/%Y as %H:%M", "%d/%m/%Y"):
        try:
            return datetime.strptime(str(value), fmt)
        except ValueError:
            pass
    try:
        parsed = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
        return parsed.replace(tzinfo=None) if parsed.tzinfo is None else parsed.astimezone().replace(tzinfo=None)
    except ValueError:
        return None


class ZukApify(Fonte):
    nome = "Zuk / Apify"
    API = "https://api.apify.com/v2"
    ACTOR_ID = "joaosanti86~portal-zuk-imoveis-leilao-brasil"
    SEARCH_URL = "https://www.portalzuk.com.br/leilao-de-imoveis/tl/todos-imoveis/leilao-judicial/u/sp?precoInicio=2000000"

    def __init__(self, http, limite=None, *, api_token=None, max_resultados=800, teto_usd=2.0, dataset_path=None, session=None):
        super().__init__(http, limite)
        self.dataset_path = Path(dataset_path) if dataset_path else None
        token = api_token if api_token is not None else os.getenv("APIFY_API_TOKEN", "")
        if not token and not self.dataset_path:
            raise RuntimeError("APIFY_API_TOKEN não está configurado")
        if max_resultados < 1 or teto_usd <= 0:
            raise ValueError("Limite de resultados e teto de custo precisam ser positivos")
        self.max_resultados = min(max_resultados, limite) if limite else max_resultados
        self.teto_usd = float(teto_usd)
        self.session = session or requests.Session()
        if token:
            self.session.headers.update({"Authorization": f"Bearer {token}", "Accept": "application/json", "Content-Type": "application/json"})
        self.items = {}
        self.run_id = ""
        self.metrics = {"Actor Zuk Apify": self.ACTOR_ID, "Chamadas Zuk Apify": 0, "Itens Zuk Apify": 0, "Custo Zuk Apify USD": None, "Execução Zuk Apify": ""}

    def _request(self, method, url, **kwargs):
        try:
            response = self.session.request(method, url, timeout=kwargs.pop("timeout", (15, 60)), **kwargs)
        except requests.RequestException as exc:
            raise RuntimeError(f"Falha de rede na API Apify ({type(exc).__name__})") from None
        if not response.ok:
            msg = re.sub(r"\s+", " ", response.text or "")[:350]
            raise RuntimeError(f"Apify HTTP {response.status_code}: {msg}")
        try:
            return response.json()
        except ValueError:
            raise RuntimeError("Apify retornou JSON inválido") from None

    def listar(self):
        if self.limite == 0:
            return []
        if self.dataset_path:
            payload = json.loads(self.dataset_path.read_text(encoding="utf-8"))
            data = payload.get("items") if isinstance(payload, dict) else payload
            if isinstance(payload, dict):
                self.run_id = str(payload.get("run_id") or "")
        else:
            params = {"waitForFinish": 60, "timeout": 3600, "memory": 1024, "maxTotalChargeUsd": self.teto_usd}
            input_data = {"urlPortalZuk": self.SEARCH_URL, "tipoImovel": "todos", "ordenacao": "lancamento", "precoMinimo": float(CORTE), "ocultarEncerrados": True, "maxResultados": self.max_resultados, "apenasNovas": False}
            result = self._request("POST", f"{self.API}/acts/{self.ACTOR_ID}/runs", params=params, json=input_data, timeout=(15, 75))
            run = result.get("data") or {}
            self.run_id = str(run.get("id") or "")
            if not self.run_id:
                raise RuntimeError("Apify não retornou o identificador do run do Actor Zuk")
            self.metrics["Execução Zuk Apify"] = str(run.get("consoleUrl") or f"https://console.apify.com/view/runs/{self.run_id}")
            status = str(run.get("status") or "")
            deadline = time.monotonic() + 3600
            while status not in {"SUCCEEDED", "FAILED", "ABORTED", "TIMED-OUT"}:
                if time.monotonic() >= deadline:
                    raise RuntimeError("Tempo máximo aguardando o Actor Zuk excedido")
                time.sleep(3)
                run = (self._request("GET", f"{self.API}/actor-runs/{quote(self.run_id, safe='')}").get("data") or {})
                status = str(run.get("status") or "")
            # Preserve the real run accounting even when the actor fails. The
            # run itself is billable independently of whether it produced a
            # dataset, so record it before raising a failure to the pipeline.
            self.metrics["Chamadas Zuk Apify"] = 1
            self.metrics["Custo Zuk Apify USD"] = run.get("usageTotalUsd")
            if status != "SUCCEEDED":
                raise RuntimeError(f"Actor Zuk terminou como {run.get('statusMessage') or status}")
            dataset = str(run.get("defaultDatasetId") or "")
            if not dataset:
                raise RuntimeError("Actor Zuk terminou sem dataset")
            data = self._request("GET", f"{self.API}/datasets/{quote(dataset, safe='')}/items", params={"format": "json", "clean": "true", "limit": self.max_resultados})
            archive = self.http.cache / "apify" / f"zuk-{self.run_id}.json"
            archive.parent.mkdir(parents=True, exist_ok=True)
            archive.write_text(json.dumps({"run_id": self.run_id, "items": data}, ensure_ascii=False, indent=2), encoding="utf-8")
            self.metrics["Dataset local"] = str(archive)
        if not isinstance(data, list):
            raise RuntimeError("Dataset do Actor Zuk não contém uma lista")
        for item in data:
            if not isinstance(item, dict):
                continue
            url = _first(item, "linkOferta", "url", "urlImovel", "link", "urlOferta")
            if isinstance(url, str) and url.startswith("https://") and "portalzuk.com.br" in url:
                self.items[url] = item
        self.metrics["Itens Zuk Apify"] = len(self.items)
        if not self.items:
            self.avisos.append("Actor Zuk não retornou itens com URL pública reconhecida")
        return list(self.items)[:self.max_resultados]

    def extrair(self, url):
        item = self.items[url]
        title = str(_first(item, "titulo", "title", "imovel", "nome") or "")
        address = _first(item, "endereco", "address", "localizacao")
        city = str(_first(item, "cidade", "municipio", "city") or "")
        uf = str(_first(item, "uf", "estado") or "SP")
        rounds = []
        explicit = item.get("pracas") or item.get("leiloes") or item.get("auctionRounds") or []
        if isinstance(explicit, list):
            for ix, stage in enumerate(explicit, 1):
                if not isinstance(stage, dict):
                    continue
                label = str(_first(stage, "numero", "label", "praca", "etapa") or ix)
                n = re.search(r"\d+", label)
                rounds.append(Praca(int(n.group()) if n else ix, _date(_first(stage, "data", "date", "dataLeilao")), _money(_first(stage, "minimo", "valor", "price", "lanceMinimo"))))
        if not rounds:
            for number, keys in ((1, ("valorPrimeiraPraca", "valor1Praca", "valor1Leilao", "lanceMinimo1")), (2, ("valorSegundaPraca", "valor2Praca", "valor2Leilao", "lanceMinimo2")), (3, ("valorTerceiraPraca", "valor3Praca", "valor3Leilao", "lanceMinimo3"))):
                value = _money(_first(item, *keys))
                date = _date(_first(item, f"data{number}Praca", f"data{number}Leilao", f"data{['Primeira','Segunda','Terceira'][number-1]}Praca"))
                if value is not None or date is not None or (number == 1 and _first(item, "lanceMinimo") is not None):
                    rounds.append(Praca(number, date, value if value is not None else (_money(_first(item, "lanceMinimo")) if number == 1 else None)))
        judicial = _first(item, "judicial", "tipoLeilao", "natureza", "modalidade")
        nature = "Judicial" if judicial is True or "judicial" in str(judicial or "").casefold() else "Extrajudicial" if judicial is False or re.search(r"extrajudicial|fiduci", str(judicial or ""), re.I) else ""
        detail = item.get("detalhes") if isinstance(item.get("detalhes"), dict) else {}
        cnj = str(_first(item, "processo", "numeroProcesso", "cnj", "lawsuitNumber") or _first(detail, "processo", "numeroProcesso", "cnj") or "")
        if not cnj:
            match = re.search(r"\b\d{7}-\d{2}\.\d{4}\.\d\.\d{2}\.\d{4}\b", str(detail.get("descricao") or detail.get("description") or ""))
            cnj = match[0] if match else ""
        docs = detail.get("documentos") or detail.get("documents") or item.get("documentos") or []
        documents = []
        for doc in docs if isinstance(docs, list) else []:
            if isinstance(doc, str):
                documents.append({"url": doc, "tipo": "Documento anunciado"})
            elif isinstance(doc, dict) and _first(doc, "url", "link"):
                documents.append({"url": _first(doc, "url", "link"), "tipo": str(_first(doc, "tipo", "nome", "label") or "Documento anunciado")})
        lot = Lote(fonte=self.nome, url=url, codigo=str(_first(item, "codigoLote", "codigo", "idLote", "id") or ""), imovel=title, cidade=city if uf.upper() == "SP" else (city + "/" + uf if city else uf), categoria=str(_first(item, "tipoImovel", "categoria", "tipo") or ""), objeto=str(_first(detail, "objeto", "descricao", "description") or title), natureza=nature, status=str(_first(item, "status", "situacao", "statusLeilao") or ""), processo=cnj, vara=str(_first(item, "vara") or _first(detail, "vara") or ""), autor=str(_first(item, "autor", "exequente") or _first(detail, "autor", "exequente") or ""), reu=str(_first(item, "reu", "executado") or _first(detail, "reu", "executado") or ""), matricula=str(_first(item, "matricula") or _first(detail, "matricula") or ""), pracas=rounds, pdfs=[d["url"] for d in documents if re.search(r"edital|pdf", d["tipo"], re.I)], documentos=documents, observacoes="; ".join(f"{k}: {v}" for k, v in detail.items() if isinstance(v, str) and v.strip()), qualificacao={"apify_run_id": self.run_id, "dados_actor": item})
        if address:
            lot.observacoes = (lot.observacoes + "; " if lot.observacoes else "") + f"Endereço informado no anúncio: {address}"
        return lot
