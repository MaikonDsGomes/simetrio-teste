from __future__ import annotations

import hashlib
import json
import os
import re
import time
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

import requests


class DataJudError(RuntimeError):
    pass


def numero_sem_pontuacao(numero: str) -> str:
    return re.sub(r"\D", "", numero or "")


def _parse_date(value):
    if not value:
        return None
    try:
        parsed = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
        return (
            parsed.astimezone(timezone.utc).replace(tzinfo=None)
            if parsed.tzinfo
            else parsed
        )
    except ValueError:
        return None


@dataclass
class ResultadoDataJud:
    encontrado: bool
    fonte: dict
    consultado_em: datetime


class DataJudClient:
    """Lookup of public TJSP case metadata by CNJ number."""

    ENDPOINT = "https://api-publica.datajud.cnj.jus.br/api_publica_tjsp/_search"

    def __init__(
        self,
        *,
        cache="cache/datajud",
        offline=False,
        api_key=None,
        session=None,
        intervalo=1.2,
    ):
        self.cache = Path(cache)
        self.offline = offline
        self.api_key = (
            api_key if api_key is not None else os.getenv("DATAJUD_API_KEY", "")
        )
        if not offline and not self.api_key:
            raise DataJudError(
                "Defina DATAJUD_API_KEY com a chave pública indicada na Wiki oficial do DataJud."
            )
        self.session = session or requests.Session()
        self.intervalo = max(1.0, intervalo)
        self.last_request = 0.0

    def _cache_path(self, numero):
        digits = numero_sem_pontuacao(numero)
        digest = hashlib.sha256(digits.encode("ascii")).hexdigest()
        return self.cache / datetime.now().strftime("%Y-%m-%d") / f"{digest}.json"

    def consultar(self, numero: str) -> ResultadoDataJud:
        digits = numero_sem_pontuacao(numero)
        if len(digits) != 20:
            raise DataJudError("Número CNJ inválido; o DataJud exige 20 dígitos.")
        path = self._cache_path(numero)
        if path.exists():
            body = json.loads(path.read_text(encoding="utf-8"))
            return ResultadoDataJud(
                bool(body.get("source")),
                body.get("source") or {},
                datetime.fromisoformat(body["consultado_em"]),
            )
        if self.offline:
            raise FileNotFoundError(
                f"Consulta DataJud ausente no cache de hoje para {numero}."
            )

        payload = {"query": {"match": {"numeroProcesso": digits}}, "size": 1}
        headers = {
            "Authorization": f"APIKey {self.api_key}",
            "Content-Type": "application/json",
        }
        response = None
        for attempt in range(3):
            delay = self.intervalo - (time.monotonic() - self.last_request)
            if delay > 0:
                time.sleep(delay)
            self.last_request = time.monotonic()
            try:
                response = self.session.post(
                    self.ENDPOINT, json=payload, headers=headers, timeout=30
                )
            except requests.RequestException:
                if attempt == 2:
                    raise
                continue
            if response.status_code == 429 or response.status_code >= 500:
                if attempt < 2:
                    continue
            if response.status_code == 401:
                raise DataJudError(
                    "DataJud respondeu HTTP 401; a chave pública pode ter sido rotacionada. "
                    "Confira a chave vigente em https://datajud-wiki.cnj.jus.br/api-publica/acesso/."
                )
            response.raise_for_status()
            break

        try:
            raw = response.json()
        except (ValueError, AttributeError) as exc:
            raise DataJudError("DataJud retornou uma resposta inválida.") from exc
        hits = ((raw or {}).get("hits") or {}).get("hits") or []
        source = hits[0].get("_source") if hits else None
        consulted = datetime.now().astimezone()
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(
            json.dumps(
                {
                    "consultado_em": consulted.isoformat(),
                    "source": source,
                    "response": raw,
                },
                ensure_ascii=False,
                indent=2,
            ),
            encoding="utf-8",
        )
        return ResultadoDataJud(bool(source), source or {}, consulted)


def enriquecer_lote(lote, resultado: ResultadoDataJud):
    """Map public DataJud metadata without inferring parties or legal conclusions."""
    lote.processo_data_consulta = resultado.consultado_em
    lote.processo_url_consulta = "https://www.tjsp.jus.br/Processos"
    lote.processo_consulta_status = (
        "Parcial - DataJud" if resultado.encontrado else "Não localizado no DataJud"
    )
    if not resultado.encontrado:
        lote.observacoes = _append(
            lote.observacoes,
            "Consulta DataJud realizada; processo não localizado na base pública.",
        )
        return

    source = resultado.fonte
    classe = (source.get("classe") or {}).get("nome", "")
    orgao = (source.get("orgaoJulgador") or {}).get("nome", "")
    sistema = (source.get("sistema") or {}).get("nome", "")
    if classe:
        if lote.classe and lote.classe.casefold() != classe.casefold():
            lote.observacoes = _append(
                lote.observacoes,
                f"Divergência de classe: anúncio='{lote.classe}', DataJud='{classe}'.",
            )
        else:
            lote.classe = classe
    if orgao:
        if lote.vara and lote.vara.casefold() != orgao.casefold():
            lote.observacoes = _append(
                lote.observacoes,
                f"Divergência de órgão julgador: anúncio='{lote.vara}', DataJud='{orgao}'.",
            )
        elif not lote.vara:
            lote.vara = orgao
    lote.processo_sistema = sistema
    lote.processo_grau = str(source.get("grau") or "")
    lote.processo_data_ajuizamento = str(source.get("dataAjuizamento") or "")
    lote.processo_atualizado_em = str(source.get("dataHoraUltimaAtualizacao") or "")
    try:
        lote.processo_sigilo = (
            int(source.get("nivelSigilo"))
            if source.get("nivelSigilo") is not None
            else None
        )
    except (TypeError, ValueError):
        lote.processo_sigilo = None
    subjects = source.get("assuntos") or []
    subject_items = []
    for subject in subjects:
        subject_items.extend(subject if isinstance(subject, list) else [subject])
    lote.processo_assuntos = "; ".join(
        str(x.get("nome"))
        for x in subject_items
        if isinstance(x, dict) and x.get("nome")
    )
    movements = [
        m
        for m in source.get("movimentos", []) or []
        if isinstance(m, dict) and m.get("nome")
    ]
    if movements:
        latest = max(
            movements, key=lambda m: _parse_date(m.get("dataHora")) or datetime.min
        )
        when = latest.get("dataHora") or ""
        lote.processo_status = f"{latest['nome']} ({when})" if when else latest["nome"]

    details = [
        "Metadados processuais consultados no DataJud; a API não retornou nomes das partes nem peças dos autos."
    ]
    if lote.processo_grau:
        details.append(f"Grau DataJud: {lote.processo_grau}.")
    if lote.processo_sigilo is not None and lote.processo_sigilo > 0:
        details.append(
            f"Nível de sigilo informado pelo DataJud: {lote.processo_sigilo}; confirmar limitações de acesso no TJSP."
        )
    if lote.processo_assuntos:
        details.append(f"Assuntos DataJud: {lote.processo_assuntos}.")
    lote.observacoes = _append(lote.observacoes, " ".join(details))


def _append(current: str, value: str) -> str:
    return " ".join(x for x in (current.strip(), value.strip()) if x)
