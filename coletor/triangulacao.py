"""Liga lotes a publicações oficiais antes da classificação."""

import re
from dataclasses import replace
from urllib.parse import urlsplit

from .atos import associado, registrar_ato
from .dedupe import chave_principal
from .documentos import analisar_edital_texto
from .evidencias import _igual, registrar
from .filtros import cnj_valido
from .modelos import Lote


def chave_url(url):
    try:
        parts = urlsplit(url)
    except ValueError:
        return None
    if parts.scheme in {"http", "https"} and parts.hostname and parts.path.strip("/"):
        return (
            parts.hostname.lower().removeprefix("www."),
            parts.path.rstrip("/"),
            parts.query,
        )
    return None


def codigo_mega(lote):
    if urlsplit(lote.url).hostname in {
        "megaleiloes.com.br",
        "www.megaleiloes.com.br",
    } and re.fullmatch(r"J\d+", lote.codigo, re.I):
        return lote.codigo
    return ""


def vinculo(lote, ato):
    """CNJ em comum permite buscar publicações, mas não identifica o imóvel."""
    if lote.url == ato["url"]:
        return "publicação de origem"
    texto = ato["texto"]
    links = ato["links"] + [
        url.rstrip(".,;)") for url in re.findall(r"https?://[^\s<>]+", texto)
    ]
    chave = chave_url(lote.url)
    if chave and any(chave_url(link) == chave for link in links):
        return "URL do lote no edital"
    if (
        lote.matricula
        and lote.cartorio
        and associado(lote, texto, apenas_matricula=True)
    ):
        return "matrícula e cartório no edital"
    codigo = codigo_mega(lote)
    if (
        codigo
        and re.search(r"\bmega\s*leil[õo]es\b|megaleiloes\.com\.br", texto, re.I)
        and re.search(
            rf"\b(?:lote|c[óo]digo)\s*(?:n[º°.]?\s*)?[:#-]?\s*{re.escape(codigo)}\b",
            texto,
            re.I,
        )
    ):
        return "código do lote e leiloeiro no edital"
    return ""


def _aplicar_pracas(lote, edital):
    if not edital.pracas:
        return
    anterior = lote.ultima_praca
    publicada = edital.ultima_praca
    if (
        anterior
        and anterior.numero == publicada.numero
        and (
            (anterior.data and publicada.data and anterior.data != publicada.data)
            or (
                anterior.minimo is not None
                and publicada.minimo is not None
                and anterior.minimo != publicada.minimo
            )
        )
    ):
        lote.divergencia_critica = True
        lote.pendencias.append(
            "Última praça diverge entre anúncio e publicação oficial"
        )
        return
    pracas = {p.numero: p for p in lote.pracas}
    for nova in edital.pracas:
        previa = pracas.get(nova.numero)
        pracas[nova.numero] = replace(
            nova,
            data=nova.data or (previa.data if previa else None),
            minimo=nova.minimo
            if nova.minimo is not None
            else (previa.minimo if previa else None),
            horario_confirmado=nova.horario_confirmado
            if nova.data or not previa
            else previa.horario_confirmado,
        )
    lote.pracas = list(pracas.values())


def cruzar_editais(lote, publicacoes):
    candidatos = []
    for ato in {a["url"]: a for a in publicacoes or []}.values():
        motivo = vinculo(lote, ato)
        if not motivo:
            continue
        processo = ato["processo"]
        if processo and cnj_valido(lote.processo) and lote.processo != processo:
            lote.divergencia_critica = True
            lote.pendencias.append(
                f"Vínculo com publicação de outro processo: {ato['url']}"
            )
            continue
        if ato["tipo"].startswith(("Suspensão", "Retificação")):
            registrar_ato(
                lote,
                texto=ato["texto"],
                url=ato["url"],
                data=ato["data"],
                tipo=ato["tipo"],
                vinculado=True,
            )
            continue
        if ato["edital"] and re.search(
            r"\bleil[ãa]o|\bpra[çc]a|aliena[çc][ãa]o", ato["texto"], re.I
        ):
            candidatos.append((ato, motivo))
    candidatos.sort(key=lambda x: x[0]["data"], reverse=True)
    if not candidatos:
        return
    ato, motivo = candidatos[0]
    fonte_edital = ato.get("fonte", "DJEN")
    processos = {a["processo"] for a, _ in candidatos if cnj_valido(a["processo"])}
    if len(processos) > 1:
        lote.divergencia_critica = True
        lote.pendencias.append(
            "Publicações explicitamente vinculadas apontam processos distintos"
        )
        return
    if ato["url"] in lote.qualificacao.get("editais_analisados", ()):
        return
    processo = ato["processo"] if cnj_valido(ato["processo"]) else ""
    if processo and not cnj_valido(lote.processo):
        lote.processo = processo
    if processo and processo == lote.processo:
        for campo, valor in (
            ("processo", processo),
            ("classe", ato["classe"]),
            ("vara", ato["vara"]),
        ):
            if valor:
                if not getattr(lote, campo):
                    setattr(lote, campo, valor)
                registrar(
                    lote,
                    campo,
                    valor,
                    fonte=fonte_edital,
                    url=ato["url"],
                    tipo_ato="Edital",
                    data_ato=ato["data"],
                    trecho=f"Metadados da publicação. Vínculo: {motivo}",
                )
    lote.qualificacao.setdefault("editais_analisados", []).append(ato["url"])
    cnj_anunciado = lote.processo if cnj_valido(lote.processo) else ""
    edital = Lote(fonte=fonte_edital, url=lote.url, processo=processo or cnj_anunciado)
    analisar_edital_texto(
        edital, ato["texto"], ato["url"], fonte=fonte_edital, data_ato=ato["data"]
    )
    lote.pendencias.extend(p for p in edital.pendencias if p not in lote.pendencias)
    if edital.divergencia_critica:
        lote.divergencia_critica = True
        return
    if not cnj_anunciado and cnj_valido(edital.processo):
        lote.processo = edital.processo
    if edital.autor:
        lote.qualificacao["polo_ativo_edital"] = edital.autor
    for campo in (
        "cidade",
        "natureza",
        "classe",
        "objeto",
        "matricula",
        "cartorio",
        "autor",
    ):
        valor = getattr(edital, campo)
        original = getattr(lote, campo)
        if not valor:
            continue
        if (
            campo in {"matricula", "cartorio"}
            and original
            and not _igual(campo, original, valor)
        ):
            if chave_principal(edital) != chave_principal(lote):
                lote.divergencia_critica = True
                lote.pendencias.append(
                    f"Identificação do bem diverge no edital: {campo}"
                )
        if not original:
            setattr(lote, campo, valor)
    _aplicar_pracas(lote, edital)
    ids = {v["id"] for v in lote.evidencias}
    lote.evidencias.extend(e for e in edital.evidencias if e["id"] not in ids)
    if not lote.imovel and lote.objeto:
        lote.imovel = lote.objeto
    lote.documentos.append(
        {
            "url": ato["url"],
            "tipo": f"Edital publicado em {fonte_edital}",
            "texto_publico": True,
            "vinculo": motivo,
            "data": ato["data"],
        }
    )
    lote.observacoes += f"\nEdital {fonte_edital} associado por {motivo}: {ato['url']}."
