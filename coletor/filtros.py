from __future__ import annotations

import re
from dataclasses import dataclass
from decimal import Decimal
from urllib.parse import urlsplit

from .modelos import Lote

CORTE = Decimal("2000000.00")
_CNJ = re.compile(r"^(\d{7})-(\d{2})\.(\d{4})\.(\d)\.(\d{2})\.(\d{4})$")
_UFS = {
    "ac", "al", "ap", "am", "ba", "ce", "df", "es", "go", "ma", "mt",
    "ms", "mg", "pa", "pb", "pr", "pe", "pi", "rj", "rn", "rs", "ro",
    "rr", "sc", "sp", "se", "to",
}


def cnj_valido(numero: str) -> bool:
    m = _CNJ.fullmatch(numero.strip())
    if not m:
        return False
    n, dv, ano, ramo, tribunal, origem = m.groups()
    return int(f"{n}{ano}{ramo}{tribunal}{origem}{dv}") % 97 == 1


def uf_imovel(lote: Lote) -> str:
    """Return an explicit UF from the city or public listing URL, if present."""
    city = (lote.cidade or "").strip()
    match = re.search(r"(?:[,/\-]\s*|\s+)([A-Z]{2})\s*$", city)
    city_uf = ""
    if match and match[1].casefold() in _UFS:
        city_uf = match[1].upper()
    elif re.fullmatch(r"S[ãa]o Paulo", city, re.I):
        city_uf = "SP"
    segments = [part.casefold() for part in urlsplit(lote.url).path.split("/") if part]
    url_uf = next((segment.upper() for segment in segments if segment in _UFS), "")
    if city_uf and url_uf and city_uf != url_uf:
        return ""
    return city_uf or url_uf


@dataclass
class Decisao:
    status: str
    motivos: list[str]


def avaliar(lote: Lote, *, hoje=None) -> Decisao:
    hoje = hoje or lote.coletado_em.date()
    descartar: list[str] = []
    revisar: list[str] = []
    cnj = lote.processo.strip()
    uf = uf_imovel(lote)
    if uf and uf != "SP":
        descartar.append("Imóvel fora do Estado de São Paulo")
    elif not uf:
        revisar.append("Estado do imóvel não confirmado")
    if _CNJ.fullmatch(cnj) and ".8.26." not in cnj:
        descartar.append("Processo não vinculado ao TJSP (CNJ sem .8.26.)")
    elif not cnj or not cnj_valido(cnj):
        revisar.append("CNJ ausente ou com dígito verificador inválido")

    if re.search(r"extrajudicial|venda direta", lote.natureza, re.I):
        descartar.append("Leilão extrajudicial ou venda direta")
    execucao = re.match(
        r"(?:ação de\s+)?(?:execu[çc][ãa]o\b|cumprimento(?: provis[óo]rio| definitivo)? de senten[çc]a)",
        lote.classe.strip(),
        re.I,
    )
    outras_naturezas = r"fal[eê]ncia|recupera[çc][ãa]o(?: judicial)?|invent[aá]rio|extin[çc][ãa]o de condom[ií]nio"
    if re.search(outras_naturezas, f"{lote.natureza} {lote.classe}", re.I):
        descartar.append(
            "Natureza fora do escopo: falência, recuperação, inventário ou extinção de condomínio"
        )
    elif not execucao:
        revisar.append("Classe não confirmada como execução ou cumprimento de sentença")

    ultima = lote.ultima_praca
    if ultima is not None and ultima.numero is None:
        revisar.append("Número da última etapa não identificado")
    if ultima is None or ultima.minimo is None:
        revisar.append("Valor mínimo não extraído")
    elif ultima.minimo < CORTE:
        descartar.append(
            f"Lance mínimo da última praça abaixo de R$ 2.000.000,00 ({ultima.minimo})"
        )
    if not cnj or not lote.classe:
        revisar.append("Classe processual não confirmada em fonte pública")
    if not (lote.objeto or lote.imovel):
        revisar.append("Objeto efetivamente ofertado não identificado")

    fazenda_classe = re.search(r"execução fiscal|execucao fiscal", lote.classe, re.I)
    padrao_fazenda = r"(?:^|;\s*)(?:a\s+)?(?:fazenda p[úu]blica|fazenda (?:estadual|municipal|nacional)|estado de |munic[íi]pio de |prefeitura |uni[ãa]o(?:\s+federal)?(?=\s*\(|\s*;|\s*$))"
    fazenda_autor = re.search(
        padrao_fazenda,
        (lote.credor_processo or lote.autor).strip(),
        re.I,
    )
    fazenda_contexto = re.search(
        r"fazenda pública|fazenda publica|execução fiscal|execucao fiscal",
        lote.observacoes,
        re.I,
    )
    if fazenda_classe or fazenda_autor:
        descartar.append("Execução fiscal ou Fazenda Pública no polo ativo")
    elif not lote.credor_processo and re.search(
        padrao_fazenda, lote.qualificacao.get("polo_ativo_edital", ""), re.I
    ):
        revisar.append(
            "Edital indica Fazenda Pública no polo ativo; confirmar divergência"
        )
    elif fazenda_contexto and not re.search(
        r"fazenda p[úu]blica[^.;\n]{0,50}(?:terceir|intimad|concorrent|interessad)|(?:terceir|intimad|concorrent|interessad)[^.;\n]{0,50}fazenda p[úu]blica",
        lote.observacoes,
        re.I,
    ):
        revisar.append("Fazenda Pública citada sem polo ativo claro")

    if re.search(r"encerrad|finalizad|arrematad", lote.status, re.I):
        descartar.append("Leilão encerrado")
    if ultima is None or ultima.data is None:
        revisar.append("Data da última praça não identificada")
    elif ultima.data.date() < hoje:
        descartar.append("Sem praça futura")
    elif ultima.data.date() == hoje:
        revisar.append("Última praça ocorre na data da coleta")
    if re.search(r"cancelad", lote.status, re.I):
        descartar.append("Leilão cancelado")
    elif re.search(r"suspens", lote.status, re.I):
        if not ultima or not ultima.data or ultima.data.date() <= hoje:
            descartar.append("Leilão suspenso sem nova data confirmada")

    if descartar:
        return Decisao("Descartado", list(dict.fromkeys(descartar)))
    if revisar:
        return Decisao("Revisar", list(dict.fromkeys(revisar)))
    interpretacao = (
        "Praça única (nº 1) considerada como última praça"
        if lote.praca_unica
        else "Etapa anunciada de maior número considerada como última praça"
    )
    return Decisao(
        "Elegível",
        ["Critérios fixos atendidos; classe judicial confirmada", interpretacao],
    )
