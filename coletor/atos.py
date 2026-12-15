"""Associação explícita de atos ao bem; CNJ isolado não altera o calendário."""

import re
from .dedupe import normalizar
from .evidencias import registrar


def associado(lote, texto, *, apenas_matricula=False):
    compact = re.sub(r"\s+", " ", texto)
    if lote.matricula:
        digits = re.sub(r"\D", "", lote.matricula)
        for match in re.finditer(
            r"matr[íi]cula\s*(?:n[º°.]?\s*)?([\d.]+)", compact, re.I
        ):
            if re.sub(r"\D", "", match[1]) == digits:
                # Registry numbers are local to each office, so the case number
                # and matrícula alone do not establish property identity.
                office = normalizar(lote.cartorio)
                return bool(office and office in normalizar(compact))
    return not apenas_matricula and bool(
        lote.codigo
        and re.search(
            r"(?:lote|c[óo]digo)\s*(?:n[º°.]?\s*)?" + re.escape(lote.codigo) + r"\b",
            compact,
            re.I,
        )
    )


def registrar_ato(lote, *, texto, url, data, tipo, vinculado=None):
    linked = associado(lote, texto) if vinculado is None else vinculado
    act = {
        "texto": texto[:30000],
        "url": url,
        "data": data,
        "tipo": tipo,
        "associado_ao_bem": linked,
    }
    if act in lote.atos:
        return
    lote.atos.append(act)
    if not linked:
        return
    if tipo.startswith("Suspensão") or re.search(
        r"(?:fica|declaro|determino|foi determinado|decidiu-se).{0,45}(?:suspens[oa]|cancelad[oa])|suspend[oa]\s+(?:o\s+)?leil[ãa]o",
        texto,
        re.I,
    ):
        campo = "status"
        registrar(
            lote,
            campo,
            "Ato com possível suspensão/cancelamento",
            url=url,
            fonte="DJEN",
            tipo_ato=tipo,
            data_ato=data,
            trecho=texto,
            estado="Conflitante",
        )
        lote.divergencia_critica = True
        lote.qualificacao.setdefault("campos_conflitantes", []).append(campo)
    elif re.search(r"retifica[çc][ãa]o", tipo, re.I):
        lote.pendencias.append(
            "Retificação associada ao bem: confirmar calendário e mínimos"
        )
        lote.divergencia_critica = True
        lote.qualificacao.setdefault("campos_conflitantes", []).extend(
            ["data_ultima", "minimo_ultima"]
        )
