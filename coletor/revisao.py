"""Decisões humanas por campo, com evidência e trilha de auditoria."""

import csv
from datetime import datetime
from decimal import Decimal
from pathlib import Path
from urllib.parse import urlsplit
from .evidencias import ESTADOS, registrar
from .modelos import Praca

COLUNAS = (
    "processo",
    "url_bem",
    "campo",
    "valor",
    "estado",
    "fonte",
    "url_fonte",
    "pagina",
    "data_ato",
    "tipo_ato",
    "conferido_em",
    "responsavel",
    "acao",
    "justificativa",
)
CAMPOS = {
    "cidade",
    "processo",
    "natureza",
    "classe",
    "objeto",
    "autor",
    "reu",
    "vara",
    "matricula",
    "cartorio",
    "identidade",
    "status",
    "minimo_ultima",
    "data_ultima",
    "numero_ultima",
}


def carregar(caminho):
    path = Path(caminho)
    if not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("w", encoding="utf-8-sig", newline="") as f:
            csv.DictWriter(f, fieldnames=COLUNAS).writeheader()
        return []
    with path.open(encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        if not set(COLUNAS).issubset(reader.fieldnames or []):
            raise ValueError("CSV de revisão por campo sem colunas obrigatórias")
        rows = [{k: (v or "").strip() for k, v in row.items()} for row in reader]
    for n, row in enumerate(rows, 2):
        if row["campo"] not in CAMPOS and not row["campo"].startswith("checklist:"):
            raise ValueError(f"Revisão linha {n}: campo não permitido")
        if not row["url_bem"] and not row["processo"]:
            raise ValueError(f"Revisão linha {n}: falta identificar processo ou bem")
        if not all(
            row[k]
            for k in (
                "fonte",
                "url_fonte",
                "conferido_em",
                "responsavel",
                "justificativa",
            )
        ):
            raise ValueError(
                f"Revisão linha {n}: decisão sem evidência, responsável ou justificativa"
            )
        if row["estado"] not in ESTADOS or row["acao"] not in {
            "confirmar",
            "resolver",
            "registrar",
        }:
            raise ValueError(f"Revisão linha {n}: estado/ação inválido")
        datetime.fromisoformat(row["conferido_em"])
        if (
            urlsplit(row["url_fonte"]).scheme not in {"https", "http"}
            or not urlsplit(row["url_fonte"]).hostname
        ):
            raise ValueError(f"Revisão linha {n}: URL pública da evidência inválida")
        if row["pagina"] and (not row["pagina"].isdigit() or int(row["pagina"]) < 1):
            raise ValueError(f"Revisão linha {n}: página inválida")
        if row["estado"] == "Identificado" and not row["valor"]:
            raise ValueError(f"Revisão linha {n}: informação identificada exige valor")
        if (
            row["campo"]
            in {
                "minimo_ultima",
                "data_ultima",
                "numero_ultima",
                "objeto",
                "matricula",
                "cartorio",
                "identidade",
            }
            and not row["url_bem"]
        ):
            raise ValueError(f"Revisão linha {n}: campo do imóvel exige url_bem")
    from .evidencias import FUSO

    def order(row):
        value = datetime.fromisoformat(row["conferido_em"])
        return value.astimezone(FUSO).replace(tzinfo=None) if value.tzinfo else value

    return sorted(rows, key=order)


def aplicar(lote, rows):
    for row in rows:
        urls = {
            u.rstrip("/")
            for u in [lote.url, *lote.qualificacao.get("urls_associadas", [])]
        }
        if row["url_bem"] and row["url_bem"].rstrip("/") not in urls:
            continue
        if row["processo"] and row["processo"] != lote.processo:
            continue
        field, value = row["campo"], row["valor"]
        if row["estado"] == "Identificado" and row["acao"] in {"confirmar", "resolver"}:
            if field in {"minimo_ultima", "data_ultima", "numero_ultima"}:
                if not lote.pracas:
                    lote.pracas = [Praca(1)]
                last = lote.ultima_praca
                if field == "minimo_ultima":
                    number = Decimal(value)
                    if not number.is_finite() or number < 0:
                        raise ValueError("Mínimo manual inválido")
                    last.minimo = number
                elif field == "data_ultima":
                    parsed = datetime.fromisoformat(value)
                    if parsed.tzinfo:
                        from .evidencias import FUSO

                        parsed = parsed.astimezone(FUSO).replace(tzinfo=None)
                    last.data = parsed
                    last.horario_confirmado = "T" in row["valor"] or " " in row["valor"]
                    value = parsed.isoformat()
                else:
                    last.numero = int(value)
                    if last.numero < 1:
                        raise ValueError("Praça manual inválida")
            elif field.startswith("checklist:"):
                lote.qualificacao[field.removeprefix("checklist:")] = value
            else:
                setattr(lote, "credor_processo" if field == "autor" else field, value)
        current = registrar(
            lote,
            field,
            value,
            fonte=row["fonte"],
            url=row["url_fonte"],
            pagina=int(row["pagina"]) if row["pagina"] else None,
            data_ato=row["data_ato"],
            tipo_ato=row["tipo_ato"],
            estado=row["estado"],
            metodo="revisão humana",
            responsavel=row["responsavel"],
            consultado_em=row["conferido_em"],
            trecho=row["justificativa"],
        )
        if row["estado"] == "Identificado" and row["acao"] == "resolver":
            # Replaying an event restores that event, never supersedes itself.
            # Earlier events remain in the audit trail; the last row wins.
            for old in lote.evidencias:
                if old["campo"] == field and old is not current:
                    old["estado"] = "Superado por revisão"
            current["estado"] = row["estado"]
            resolved = lote.qualificacao.setdefault("conflitos_resolvidos", [])
            if field not in resolved:
                resolved.append(field)
    # A boolean conflict is never cleared just because one arbitrary field changed.
    conflicts = lote.qualificacao.get("campos_conflitantes", [])
    resolved = lote.qualificacao.get("conflitos_resolvidos", [])
    if conflicts and set(conflicts).issubset(resolved):
        lote.divergencia_critica = False


def aplicar_legado(lote, record):
    """Mantém o CSV anterior como consulta histórica, sem datá-la como atual."""
    if not record:
        return
    rawdate = record.get("data_consulta", "")
    try:
        stamp = datetime.strptime(rawdate, "%d/%m/%Y").isoformat()
    except ValueError:
        try:
            stamp = datetime.fromisoformat(rawdate).isoformat()
        except ValueError:
            return
    if not record.get("link_consulta"):
        return
    for field, key in (("classe", "classe"), ("autor", "credor_processo")):
        value = record.get(key)
        if not value:
            continue
        if not getattr(lote, "credor_processo" if field == "autor" else field):
            setattr(lote, "credor_processo" if field == "autor" else field, value)
        registrar(
            lote,
            field,
            value,
            fonte=record.get("sistema", "Revisão legada"),
            url=record["link_consulta"],
            consultado_em=stamp,
            metodo="CSV legado",
            tipo_ato="Consulta parcial",
            trecho=record.get("observacoes", ""),
        )
