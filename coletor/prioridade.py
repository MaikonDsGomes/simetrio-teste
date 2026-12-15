"""Ordena trabalho por dados disponíveis; não altera elegibilidade."""

from .filtros import CORTE, cnj_valido, avaliar


def lacunas(lote):
    p = lote.ultima_praca
    checks = {
        "processo": cnj_valido(lote.processo),
        "classe": bool(lote.classe),
        "autor": bool(lote.credor_processo or lote.autor),
        "objeto": bool(lote.objeto),
        "cidade": bool(lote.cidade),
        "minimo": p is not None and p.minimo is not None,
        "data": bool(p and p.data),
        "identidade": bool(lote.identidade or lote.matricula and lote.cartorio),
    }
    return [field for field, present in checks.items() if not present]


def ordem(lote):
    p = lote.ultima_praca
    acima = bool(p and p.minimo is not None and p.minimo >= CORTE)
    abaixo = bool(p and p.minimo is not None and p.minimo < CORTE)
    return (
        avaliar(lote).status == "Descartado",
        abaixo,
        not acima,
        len(lacunas(lote)),
        not bool(lote.documentos or lote.pdfs),
        lote.url,
    )


def proxima_consulta(lote, motivo):
    text = motivo.casefold()
    if any(
        term in text
        for term in (
            "mínimo",
            "minimo",
            "praça",
            "objeto",
            "identidade",
            "cnj",
            "matrícula",
        )
    ):
        docs = [
            d["url"]
            for d in lote.documentos
            if "edital" in d.get("tipo", "").casefold() and not d.get("requiresLogin")
        ]
        if docs:
            return docs[0]
    return lote.processo_url_consulta or lote.url
