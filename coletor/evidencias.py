"""Proveniência por campo e validação final dos critérios de seleção."""

from dataclasses import asdict, dataclass
from datetime import datetime
from decimal import Decimal
from zoneinfo import ZoneInfo
import hashlib
import json
import re
import unicodedata
from urllib.parse import urlsplit

FUSO = ZoneInfo("America/Sao_Paulo")
ESTADOS = {
    "Identificado",
    "Não identificado",
    "Conflitante",
    "Não confirmado após migração",
    "Não aplicável",
    "Pendente",
}


def agora():
    return datetime.now(FUSO).replace(tzinfo=None)


@dataclass
class Evidencia:
    campo: str
    valor: str
    fonte: str
    url: str
    consultado_em: str
    trecho: str = ""
    pagina: int | None = None
    documento: str = ""
    data_ato: str = ""
    tipo_ato: str = "Anúncio"
    estado: str = "Identificado"
    metodo: str = "parser"
    responsavel: str = ""
    bem: str = ""

    @property
    def id(self):
        raw = json.dumps(asdict(self), sort_keys=True, ensure_ascii=False)
        return hashlib.sha256(raw.encode()).hexdigest()[:20]


def registrar(
    lote,
    campo,
    valor,
    *,
    fonte=None,
    url=None,
    trecho="",
    pagina=None,
    documento="",
    data_ato="",
    tipo_ato="Anúncio",
    estado="Identificado",
    metodo="parser",
    responsavel="",
    consultado_em=None,
):
    if valor is None or str(valor).strip() == "":
        return
    ev = Evidencia(
        campo,
        str(valor),
        fonte or lote.fonte,
        url or lote.url,
        consultado_em or agora().isoformat(),
        trecho[:3000],
        pagina,
        documento,
        data_ato,
        tipo_ato,
        estado,
        metodo,
        responsavel,
        lote.url,
    )
    data = {**asdict(ev), "id": ev.id}
    for existing in lote.evidencias:
        if existing.get("id") == ev.id:
            return existing
    lote.evidencias.append(data)
    return data


def evidenciar_anuncio(lote, *, consultado_em=None):
    if not lote.objeto and lote.imovel:
        lote.objeto = lote.imovel
    for campo in (
        "cidade",
        "processo",
        "natureza",
        "classe",
        "autor",
        "reu",
        "vara",
        "objeto",
        "matricula",
        "cartorio",
        "identidade",
        "status",
    ):
        registrar(
            lote,
            campo,
            getattr(lote, campo),
            documento=lote.html_path,
            consultado_em=consultado_em,
        )
    if lote.ultima_praca:
        registrar(
            lote, "minimo_ultima", lote.ultima_praca.minimo, consultado_em=consultado_em
        )
        if lote.ultima_praca.data:
            registrar(
                lote,
                "data_ultima",
                lote.ultima_praca.data.isoformat(),
                consultado_em=consultado_em,
            )
    from .filtros import uf_imovel

    uf = uf_imovel(lote)
    if uf:
        registrar(
            lote,
            "uf_imovel",
            uf,
            documento=lote.html_path,
            url=lote.url,
            trecho=lote.cidade or urlsplit(lote.url).path,
            consultado_em=consultado_em,
        )


def _atual(ev, referencia):
    try:
        dt = datetime.fromisoformat(ev["consultado_em"])
        if dt.tzinfo:
            dt = dt.astimezone(FUSO).replace(tzinfo=None)
        if ev.get("campo") not in {"minimo_ultima", "data_ultima", "status"}:
            return dt <= referencia
        return dt.date() == referencia.date() and dt <= referencia
    except (KeyError, TypeError, ValueError):
        return False


def _igual(campo, primeiro, segundo):
    if campo == "minimo_ultima":
        try:
            return Decimal(str(primeiro)) == Decimal(str(segundo))
        except Exception:
            return False
    if campo == "data_ultima":
        try:
            return datetime.fromisoformat(str(primeiro)) == datetime.fromisoformat(
                str(segundo)
            )
        except ValueError:
            return False

    def norm(value):
        value = (
            unicodedata.normalize("NFKD", str(value))
            .encode("ascii", "ignore")
            .decode()
            .casefold()
        )
        return re.sub(r"[^a-z0-9]+", " ", value).strip()

    return norm(primeiro) == norm(segundo)


def revalidar(lote, decisao, *, referencia=None):
    from .filtros import Decisao, uf_imovel

    referencia = referencia or agora()
    motivos = list(decisao.motivos) if decisao.status == "Revisar" else []
    if (
        lote.ultima_praca
        and lote.ultima_praca.data
        and lote.ultima_praca.data > referencia
    ):
        motivos = [m for m in motivos if m != "Última praça ocorre na data da coleta"]
    if decisao.status == "Descartado":
        return decisao
    if lote.divergencia_critica:
        motivos.append("Conflito material ou revalidação pendente")
    if not lote.objeto and lote.imovel:
        lote.objeto = lote.imovel
        registrar(
            lote,
            "objeto",
            lote.objeto,
            documento=lote.html_path,
            trecho="Título público do lote usado para identificar o objeto ofertado.",
        )
    uf = uf_imovel(lote)
    if uf:
        registrar(
            lote,
            "uf_imovel",
            uf,
            documento=lote.html_path,
            url=lote.url,
            trecho=lote.cidade or urlsplit(lote.url).path,
        )
    campos = {
        "uf_imovel": uf,
        "processo": lote.processo,
        "classe": lote.classe,
        "objeto": lote.objeto or lote.imovel,
        "autor": lote.credor_processo or lote.autor,
    }
    if lote.ultima_praca:
        campos["minimo_ultima"] = lote.ultima_praca.minimo
        campos["data_ultima"] = (
            lote.ultima_praca.data.isoformat() if lote.ultima_praca.data else ""
        )
        if (
            lote.ultima_praca.data
            and lote.ultima_praca.data.date() == referencia.date()
            and not lote.ultima_praca.horario_confirmado
        ):
            motivos.append("Horário da última praça não confirmado")
        elif lote.ultima_praca.data and lote.ultima_praca.data <= referencia:
            return Decisao(
                "Descartado", ["Última praça encerrada pelo horário de São Paulo"]
            )
    for campo, valor in campos.items():
        normalized = (
            unicodedata.normalize("NFKD", str(valor or ""))
            .encode("ascii", "ignore")
            .decode()
            .casefold()
            .strip()
        )
        if not normalized or re.match(
            r"^(?:nao (?:informad|identificad|confirmad)|pendente|a confirmar|indisponivel|n/?a\b)",
            normalized,
        ):
            motivos.append(f"Informação decisiva não identificada: {campo}")
            continue
        atuais = [
            e
            for e in lote.evidencias
            if e.get("campo") == campo
            and e.get("estado") == "Identificado"
            and e.get("url")
            and _igual(campo, e.get("valor"), valor)
            and _atual(e, referencia)
        ]
        if not atuais:
            motivos.append(f"Evidência atual pendente: {campo}")
        if campo in {
            "classe",
            "natureza",
            "objeto",
            "processo",
            "minimo_ultima",
            "data_ultima",
        }:
            if any(
                e.get("campo") == campo
                and e.get("estado") == "Identificado"
                and _atual(e, referencia)
                and not _igual(campo, e.get("valor"), valor)
                for e in lote.evidencias
            ):
                motivos.append(f"Fontes atuais divergem: {campo}")
    for e in lote.evidencias:
        if e.get("estado") == "Conflitante":
            motivos.append(f"Conflito sem resolução: {e.get('campo')}")
    if motivos:
        return Decisao("Revisar", list(dict.fromkeys(motivos)))
    return Decisao(
        "Elegível",
        list(
            dict.fromkeys(
                [
                    *decisao.motivos,
                    "Critérios comprovados por evidências atuais; vigência em São Paulo",
                ]
            )
        ),
    )
