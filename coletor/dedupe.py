from __future__ import annotations

import re
import unicodedata
from collections import defaultdict
from urllib.parse import urlsplit

from .modelos import Lote


def normalizar(texto: str) -> str:
    texto = (
        unicodedata.normalize("NFKD", texto or "")
        .encode("ascii", "ignore")
        .decode()
        .lower()
    )
    return re.sub(r"[^a-z0-9]+", " ", texto).strip()


def normalizar_cartorio(texto):
    value = normalizar(texto)
    value = re.sub(r"(\d+)o\b", r"\1", value)
    value = re.sub(
        r"\b(?:registro de imoveis|cartorio de registro de imoveis)\b", "cri", value
    )
    value = re.sub(
        r"\b(?:cartorio|oficial|cri|ri|registro|imoveis|de|do|da)\b", " ", value
    )
    return re.sub(r"\s+", " ", value).strip()


def chave_principal(l: Lote) -> tuple[str, str] | None:
    if l.matricula and l.cartorio:
        return re.sub(r"(?<=\d)[. ](?=\d)", "", l.matricula), normalizar_cartorio(
            l.cartorio
        )
    if l.identidade:
        return "identidade documentada", normalizar(l.identidade)
    return None


def deduplicar(lotes: list[Lote]) -> tuple[list[list[Lote]], list[Lote]]:
    """Fundir apenas identidade segura; agrupamentos incertos seguem sem fusão."""
    grupos: dict[tuple, list[Lote]] = defaultdict(list)
    incertos: list[Lote] = []
    por_link = defaultdict(list)
    for l in lotes:
        url = urlsplit(l.url)
        link = (url.netloc.lower().removeprefix("www."), url.path.rstrip("/"))
        por_link[link].append(l)
    for link, registros in por_link.items():
        if len(registros) > 1:
            chaves = {key for lote in registros if (key := chave_principal(lote))}
            if len(chaves) > 1:
                for lote in registros:
                    key = chave_principal(lote)
                    if key:
                        grupos[("matricula", *key)].append(lote)
                    else:
                        incertos.append(lote)
            elif chaves:
                grupos[("matricula", *next(iter(chaves)))] += registros
            else:
                grupos[("link", *link)] += registros
            continue
        l = registros[0]
        key = chave_principal(l)
        if key:
            grupos[("matricula", *key)].append(l)
        else:
            # CNJ sozinho não identifica imóvel: endereço/unidade também é exigido.
            endereco = normalizar(l.imovel or l.objeto)
            if l.processo and endereco:
                grupos[("apoio", normalizar(l.processo), endereco)].append(l)
            else:
                incertos.append(l)
    saida = []
    for chave, grupo in grupos.items():
        # Divergência não é apagada; só une quando a chave exata é estável.
        if chave[0] in {"link", "matricula"}:
            saida.append(grupo)
        elif len(grupo) > 1:
            incertos.extend(grupo)
        else:
            saida.append(grupo)
    return saida, incertos


def consolidar(grupo: list[Lote]) -> Lote:
    """Return one row while retaining platform links and material divergences."""
    from copy import deepcopy

    grupo = sorted(
        grupo,
        key=lambda lote: (
            bool(lote.processo),
            bool(lote.objeto),
            bool(lote.autor),
            bool(lote.classe),
            bool(lote.matricula and lote.cartorio),
            lote.coletado_em,
        ),
        reverse=True,
    )
    primary = deepcopy(grupo[0])
    primary.divergencia_critica = any(l.divergencia_critica for l in grupo)
    if len(grupo) == 1:
        return primary
    primary.qualificacao["urls_associadas"] = list(dict.fromkeys(l.url for l in grupo))
    primary.evidencias = list(
        {e["id"]: e for l in grupo for e in l.evidencias}.values()
    )
    primary.atos = list({str(a): a for l in grupo for a in l.atos}.values())
    primary.documentos = list({str(d): d for l in grupo for d in l.documentos}.values())
    primary.pendencias = list(dict.fromkeys(p for l in grupo for p in l.pendencias))
    links = list(
        dict.fromkeys(f"{l.fonte}: {l.url}" for l in grupo[1:] if l.url != primary.url)
    )
    diffs = []
    # Compare each announced stage independently. Missing fields complement
    # another source; only two explicit different values form a conflict.
    from dataclasses import replace

    stages = {}
    for lot in grupo:
        for stage in lot.pracas:
            previous = stages.get(stage.numero)
            if previous is None:
                stages[stage.numero] = replace(stage)
                continue
            for field, label in (("data", "data"), ("minimo", "mínimo")):
                a, b = getattr(previous, field), getattr(stage, field)
                if a is None:
                    setattr(previous, field, b)
                    if field == "data" and b:
                        previous.horario_confirmado = stage.horario_confirmado
                elif b is not None and a != b:
                    diffs.append(f"praça {stage.numero}, {label}: {a} vs. {b}")
                    primary.divergencia_critica = True
    primary.pracas = list(stages.values())
    for attr, label in (
        ("processo", "CNJ"),
        ("objeto", "objeto"),
        ("status", "status"),
        ("autor", "credor no anúncio"),
        ("imovel", "descrição"),
    ):
        values = []
        for l in grupo:
            value = getattr(l, attr)
            if attr in {"primeira_praca", "ultima_praca"}:
                p = getattr(l, attr)
                value = f"{p.data.isoformat() if p and p.data else ''} / {p.minimo if p else ''}"
            value = str(value or "").strip()
            if value and value not in values:
                values.append(value)
        if len(values) > 1:
            diffs.append(f"{label}: " + " vs. ".join(values))
            if attr in {"processo", "objeto", "status", "autor"}:
                primary.divergencia_critica = True
                fields = (
                    ["data_ultima", "minimo_ultima"]
                    if attr == "ultima_praca"
                    else [attr]
                )
                primary.qualificacao.setdefault("campos_conflitantes", []).extend(
                    fields
                )
    primary.outras_plataformas = "\n".join(
        links + ["Divergências: " + "; ".join(diffs)] if diffs else links
    )
    if len(grupo) > 1 and not diffs:
        primary.outras_plataformas = "\n".join(links)
    return primary
