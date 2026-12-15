import csv
import hashlib
import json
from decimal import Decimal, InvalidOperation
from pathlib import Path

from openpyxl import load_workbook

from ..filtros import cnj_valido
from ..qualificacao import CAMPOS


def digest(value):
    return hashlib.sha256(
        json.dumps(value, sort_keys=True, ensure_ascii=False, default=str).encode()
    ).hexdigest()


def ultimo(lot):
    return max(
        lot.get("pracas", []),
        key=lambda p: (p.get("numero") or -1, p.get("data") or ""),
        default={},
    )


def valor(value):
    try:
        result = Decimal(str(value))
        return result if result.is_finite() else None
    except (InvalidOperation, TypeError, ValueError):
        return None


def montar(workbook, root, corte_revisao=Decimal(2000000), destino=None):
    root = Path(root)
    raw_path = root / "evidencias.json"
    raw = json.loads(raw_path.read_text(encoding="utf8")) if raw_path.exists() else []
    by_url = {r["url"]: r for r in raw}
    by_case = {}
    wb = load_workbook(workbook, read_only=True, data_only=True)
    try:
        for sheet, group in (("Mapeamento", "mapeados"), ("Revisar", "revisao")):
            if sheet not in wb.sheetnames:
                continue
            rows = wb[sheet].iter_rows(values_only=True)
            headers = [str(v or "") for v in next(rows)]
            for index, values in enumerate(rows, 2):
                row = dict(zip(headers, values))
                url = str(row.get("Link do lote") or "")
                if not url:
                    continue
                lot = by_url.get(url, {})
                stage = ultimo(lot)
                price = (
                    valor(stage.get("minimo"))
                    if lot
                    else valor(row.get("Lance mínimo da última praça (R$)"))
                )
                if group == "revisao" and (price is None or price <= corte_revisao):
                    continue
                cnj = str(row.get("Processo (CNJ)") or "").strip()
                key = cnj if cnj_valido(cnj) else "lote-" + digest(url)[:20]
                d = by_case.setdefault(
                    key,
                    {
                        "id": key,
                        "processo": cnj if cnj_valido(cnj) else "",
                        "imoveis": [],
                        "evidencias": {},
                        "qualificacao": [],
                        "consultas": [],
                        "limitacoes": [],
                        "data_referencia": "",
                        "schema_checklist": CAMPOS,
                    },
                )
                item = {
                    "id": digest(url)[:20],
                    "url": url,
                    "codigo": str(row.get("Lote") or ""),
                    "grupo": group,
                    "fonte": str(row.get("Fonte") or ""),
                    "imovel": str(row.get("Imóvel") or ""),
                    "cidade": str(row.get("Cidade") or ""),
                    "objeto": str(row.get("Objeto do leilão") or ""),
                    "ultima_etapa": stage
                    or {
                        "data": str(row.get("Última praça — data anunciada") or ""),
                        "minimo": str(price or ""),
                    },
                    "motivos": str(row.get("Motivo da revisão") or ""),
                    "limitacoes": list(lot.get("pendencias", [])),
                    "localizacao_planilha": f"{sheet}!{index}",
                    "prioridade": "Verificação pontual"
                    if cnj_valido(cnj)
                    and len(str(row.get("Motivo da revisão") or "").split(";")) <= 2
                    else "Complementação documental"
                    if cnj_valido(cnj)
                    else "Identificação processual necessária",
                }
                d["imoveis"].append(item)
                if item["imovel"]:
                    ev = {
                        "campo": "imovel",
                        "valor": item["imovel"],
                        "trecho": item["imovel"],
                        "estado": "Identificado",
                        "fonte": item["fonte"],
                        "url": url,
                        "bem": url,
                        "tipo_ato": "Título do anúncio; não comprova penhora",
                        "consultado_em": str(
                            lot.get("coletado_em")
                            or row.get("Data da coleta do anúncio")
                            or ""
                        ),
                    }
                    d["evidencias"].setdefault("anuncio-" + digest(ev)[:20], ev)
                d["data_referencia"] = max(
                    d["data_referencia"],
                    str(
                        lot.get("coletado_em")
                        or row.get("Data da coleta do anúncio")
                        or ""
                    ),
                )
                d["limitacoes"].extend(lot.get("pendencias", []))
                if not lot:
                    d["limitacoes"].append(
                        "Registro bruto não localizado; conferir evidências públicas da planilha"
                    )
                for ev in lot.get("evidencias", []):
                    if ev.get("id"):
                        d["evidencias"][ev["id"]] = {**ev, "bem": ev.get("bem") or url}
                query = lot.get("qualificacao", {}).get("consulta_tjsp")
                if query and query not in d["consultas"]:
                    d["consultas"].append(query)
                # Retain other public documents and docket acts as separately
                # addressable sources, never as automatically confirmed facts.
                for doc in lot.get("documentos", []):
                    path = (
                        Path(doc.get("arquivo", "")).with_suffix(".texto.json")
                        if doc.get("arquivo")
                        else None
                    )
                    if not path or not path.is_file():
                        continue
                    extracted = json.loads(path.read_text(encoding="utf8"))
                    for page in extracted.get("paginas", []):
                        text = page.get("texto", "")
                        if not text:
                            continue
                        ev = {
                            "campo": "documento_publico",
                            "valor": "Texto de documento; análise pendente",
                            "estado": "Pendente",
                            "url": doc.get("url", ""),
                            "fonte": item["fonte"],
                            "pagina": page.get("pagina"),
                            "trecho": text,
                            "bem": url,
                            "documento": str(path),
                            "tipo_ato": doc.get("tipo", "Documento"),
                            "consultado_em": str(lot.get("coletado_em", "")),
                        }
                        d["evidencias"].setdefault("doc-" + digest(ev)[:20], ev)
                if query:
                    for key, label in {
                        "classe": "Classe",
                        "assunto": "Assunto",
                        "foro": "Foro e vara",
                        "juiz": "Juiz atual",
                        "distribuicao": "Data de distribuição",
                        "valor_causa": "Valor da ação",
                    }.items():
                        value = query.get("campos", {}).get(key)
                        if not value:
                            continue
                        ev = {
                            "campo": "checklist:" + label,
                            "valor": value,
                            "trecho": value,
                            "estado": "Identificado",
                            "fonte": "TJSP",
                            "url": query.get("url", ""),
                            "consultado_em": query.get("consultado_em", ""),
                            "tipo_ato": "Capa processual",
                            "bem": "",
                        }
                        d["evidencias"].setdefault("capa-" + digest(ev)[:20], ev)
                    for movement in query.get("movimentos", []):
                        ev = {
                            "campo": "movimento_publico",
                            "valor": movement.get("texto", ""),
                            "trecho": movement.get("texto", ""),
                            "data_ato": movement.get("data", ""),
                            "tipo_ato": "Movimentação pública",
                            "estado": "Identificado",
                            "url": query.get("url", ""),
                            "fonte": "TJSP",
                            "consultado_em": query.get("consultado_em", ""),
                            "bem": "",
                        }
                        d["evidencias"].setdefault("mov-" + digest(ev)[:20], ev)
                    for linked in query.get("vinculados", []):
                        ev = {
                            "campo": "processo_vinculado",
                            "valor": json.dumps(linked, ensure_ascii=False),
                            "trecho": json.dumps(linked, ensure_ascii=False),
                            "estado": "Pendente",
                            "fonte": "TJSP",
                            "url": linked.get("url", ""),
                            "bem": "",
                            "tipo_ato": "Processo relacionado; não transferir fatos sem vínculo",
                        }
                        d["evidencias"].setdefault("vinc-" + digest(ev)[:20], ev)
    finally:
        wb.close()
    qpath = root / "qualificacao.csv"
    if qpath.exists():
        with qpath.open(encoding="utf-8-sig", newline="") as stream:
            for row in csv.DictReader(stream):
                if row.get("processo") in by_case:
                    by_case[row["processo"]]["qualificacao"].append(row)
    target = Path(destino or root) / "dossies"
    target.mkdir(parents=True, exist_ok=True)
    for d in by_case.values():
        d["limitacoes"] = list(dict.fromkeys(d["limitacoes"]))
        d["hash"] = digest(d)
        (target / (d["id"] + ".json")).write_text(
            json.dumps(d, ensure_ascii=False, indent=2, default=str), encoding="utf8"
        )
    return by_case
