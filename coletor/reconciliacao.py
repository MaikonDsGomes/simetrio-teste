"""Resolve a classe original quando há evidência oficial da fase executiva."""

import re
from .dedupe import normalizar
from .evidencias import _atual


def reconciliar(lote, referencia):
    oficiais = [
        e
        for e in lote.evidencias
        if e.get("campo") == "classe"
        and e.get("estado") == "Identificado"
        and e.get("fonte") in {"DJEN", "TJSP", "DJEN (publicação)"}
        and e.get("url")
        and _atual(e, referencia)
    ]
    # Never resolve a tax execution or two different execution classes here.
    if any("fiscal" in normalizar(e["valor"]) for e in oficiais):
        return
    execucao = [
        e
        for e in oficiais
        if re.match(
            r"cumprimento(?: provisorio| definitivo)? de sentenca|execucao\b",
            normalizar(e["valor"]),
        )
        and e.get("data_ato")
    ]
    if not execucao:
        return
    atual = max(execucao, key=lambda e: e["data_ato"])
    genericas = {
        "procedimento comum civel",
        "procedimento ordinario",
        "procedimento sumario",
    }
    if normalizar(lote.classe) not in genericas:
        return
    # A dated notice of the execution phase supersedes older generic metadata.
    if any(
        normalizar(e["valor"]) in genericas
        and e.get("data_ato", "") > atual["data_ato"]
        for e in oficiais
    ):
        return
    lote.qualificacao["classe_original"] = lote.classe
    lote.classe = atual["valor"]
    for evidence in lote.evidencias:
        if (
            evidence.get("campo") == "classe"
            and normalizar(evidence.get("valor", "")) in genericas
        ):
            evidence["estado"] = "Superado por fase processual documentada"
    lote.observacoes += (
        f"\nClasse original {lote.qualificacao['classe_original']}; fase executiva "
        f"documentada em {atual['data_ato']}: {atual['valor']}. Fonte: {atual['url']}."
    )
