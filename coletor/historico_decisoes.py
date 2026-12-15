"""Leitura e trilha de auditoria para exclusões anteriores revogadas."""

from __future__ import annotations

import json
import re
import unicodedata
from pathlib import Path
from decimal import Decimal, InvalidOperation

from openpyxl import load_workbook

from .evidencias import agora
from .filtros import CORTE


def _normalizar(texto):
    texto = unicodedata.normalize("NFKD", str(texto or ""))
    texto = "".join(c for c in texto if not unicodedata.combining(c))
    return re.sub(r"[^a-z0-9]+", " ", texto.casefold()).strip()


def _chaves(fonte="", codigo="", url=""):
    keys = []
    if url:
        keys.append("url:" + str(url).strip().rstrip("/").casefold())
    if codigo:
        source = _normalizar(fonte)
        code = _normalizar(codigo)
        if source and code:
            keys.append(f"lote:{source}:{code}")
    return keys


def motivo_exclusao_segunda_praca(motivo):
    """Aceita somente exclusões explicitamente baseadas na falta da 2ª praça."""
    parts = [
        part.strip() for part in re.split(r"[;\n]+", str(motivo or "")) if part.strip()
    ]
    if len(parts) != 1:
        return False
    text = _normalizar(parts[0])
    phrases = (
        "apenas primeira praca",
        "somente primeira praca",
        "primeira praca insuficiente",
        "exigencia de segunda praca",
        "exige segunda praca",
        "segunda praca obrigatoria",
        "segunda praca necessaria",
        "sem segunda praca",
        "nao possui segunda praca",
        "nao ha segunda praca",
    )
    return any(phrase in text for phrase in phrases)


def carregar(saida, anterior=None):
    """Carrega exclusões da planilha anterior e o sidecar de revogações."""
    output = Path(saida)
    previous = Path(anterior) if anterior else output
    sidecar = output.with_suffix(".historico_decisoes.json")
    revogacoes = []
    sidecars = [sidecar]
    previous_sidecar = previous.with_suffix(".historico_decisoes.json")
    if previous_sidecar != sidecar:
        sidecars.append(previous_sidecar)
    known_events = set()
    for current_sidecar in sidecars:
        if current_sidecar.exists():
            data = json.loads(current_sidecar.read_text(encoding="utf-8"))
            for event in data.get("revogacoes", []):
                key = (
                    event.get("url"),
                    event.get("motivo_anterior", event.get("decisao_anterior")),
                )
                if key not in known_events:
                    revogacoes.append(event)
                    known_events.add(key)
    exclusoes = {}
    if previous.exists():
        workbook = load_workbook(previous, read_only=True, data_only=True)
        try:
            if "Descartados" in workbook.sheetnames:
                sheet = workbook["Descartados"]
                headers = [str(cell.value or "").strip() for cell in sheet[1]]
                required = ("Fonte", "Lote", "Link do lote", "Motivo do descarte")
                if all(name in headers for name in required):
                    indexes = {name: headers.index(name) for name in required}
                    for row in sheet.iter_rows(min_row=2, values_only=True):
                        record = {name: row[index] for name, index in indexes.items()}
                        if not motivo_exclusao_segunda_praca(
                            record["Motivo do descarte"]
                        ):
                            continue
                        for key in _chaves(
                            record["Fonte"], record["Lote"], record["Link do lote"]
                        ):
                            exclusoes[key] = record
        finally:
            workbook.close()
    return exclusoes, revogacoes, sidecar


def _evidencia(lote, campo, valor=None):
    urls_bem = {
        str(url).strip().rstrip("/").casefold()
        for url in (lote.url, *lote.qualificacao.get("urls_associadas", []))
        if url
    }
    return next(
        (
            e
            for e in reversed(lote.evidencias)
            if e.get("campo") == campo
            and e.get("estado") == "Identificado"
            and e.get("url")
            and e.get("valor") not in (None, "")
            and (
                str(e.get("bem", e.get("url"))).strip().rstrip("/").casefold()
                in urls_bem
            )
            and (
                valor is None
                or str(e.get("valor")) == str(valor)
                or _mesmo_valor(campo, e.get("valor"), valor)
            )
        ),
        None,
    )


def _mesmo_valor(campo, encontrado, esperado):
    if campo != "minimo_ultima":
        return False
    try:
        return Decimal(str(encontrado)) == Decimal(str(esperado))
    except (InvalidOperation, TypeError, ValueError):
        return False


def _nota(lote, evento):
    return evento["texto"]


def aplicar(lote, decisao, exclusoes, revogacoes):
    """Registra uma revogação apenas quando a praça única e suas provas estão confirmadas."""
    keys = _chaves(lote.fonte, lote.codigo, lote.url)
    keys.extend(
        key
        for url in lote.qualificacao.get("urls_associadas", [])
        for key in _chaves(url=url)
    )
    evento = next(
        (event for event in revogacoes if set(event.get("chaves", [])) & set(keys)),
        None,
    )
    anterior = next((exclusoes[key] for key in keys if key in exclusoes), None)
    if evento is None and anterior is None:
        return None

    praca = lote.ultima_praca
    evidence = _evidencia(lote, "minimo_ultima", praca.minimo if praca else None)
    date_evidence = _evidencia(
        lote, "data_ultima", praca.data.isoformat() if praca and praca.data else None
    )
    city_evidence = _evidencia(lote, "cidade", lote.cidade)
    nature_evidence = _evidencia(lote, "natureza", lote.natureza)
    object_evidence = _evidencia(lote, "objeto", lote.objeto) if lote.objeto else None
    status_evidence = _evidencia(lote, "status", lote.status)
    has_sp = bool(re.search(r"/sp/", lote.url, re.I))
    status = _normalizar(lote.status)
    valid = bool(
        lote.praca_unica
        and praca
        and praca.numero == 1
        and praca.minimo is not None
        and praca.minimo >= CORTE
        and praca.data
        and praca.data > agora()
        and evidence
        and date_evidence
        and city_evidence
        and nature_evidence
        and (object_evidence or _evidencia(lote, "identidade", lote.identidade))
        and status_evidence
        and lote.natureza
        and "judicial" in _normalizar(lote.natureza)
        and lote.cidade
        and has_sp
        and (lote.objeto or lote.imovel)
        and status
        and not re.search(r"cancelad|encerrad|finalizad|arrematad|suspens", status)
        and decisao.status != "Descartado"
    )
    if evento is None:
        if not valid or not anterior:
            return None
        old_reason = str(anterior["Motivo do descarte"])
        amount = (
            f"{praca.minimo:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
        )
        note = (
            "Exclusão revogada: praça única considerada como última praça; "
            f"lance mínimo de R$ {amount}; evidência {evidence['url']}."
        )
        event = {
            "chaves": keys,
            "fonte": lote.fonte,
            "lote": lote.codigo,
            "url": lote.url,
            "processo": lote.processo,
            "status_anterior": "Descartado",
            "motivo_anterior": old_reason,
            "decisao_atual": decisao.status,
            "texto": note,
            "evidencia": evidence["url"],
            "lance_minimo": str(praca.minimo),
            "registrado_em": agora().isoformat(),
        }
        revogacoes.append(event)
    else:
        event["decisao_atual"] = decisao.status
        event["ultima_reavaliacao"] = agora().isoformat()

    note = _nota(lote, event)
    registro = (
        f"{note} Decisão anterior: Descartado ({event.get('motivo_anterior', '')}). "
        f"Nova decisão: {event['decisao_atual']}."
    )
    if registro not in lote.observacoes:
        lote.observacoes = "\n".join(filter(None, (lote.observacoes, registro)))
    if registro not in decisao.motivos:
        decisao.motivos.append(registro)
    lote.qualificacao["decisao_historica"] = {
        "status_anterior": event.get("status_anterior", "Descartado"),
        "motivo_anterior": event.get("motivo_anterior", ""),
        "atual": event["decisao_atual"],
        "revogacao": note,
    }
    return event


def salvar(sidecar, revogacoes):
    if not revogacoes:
        return
    Path(sidecar).write_text(
        json.dumps({"revogacoes": revogacoes}, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
