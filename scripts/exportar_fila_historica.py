"""Converte rodadas anteriores em fila de entrada auditável."""
import csv
from datetime import datetime
from pathlib import Path
from openpyxl import load_workbook

OUT = Path("output/fila_enriquecimento_ampla_20261214.csv")
FILES = [Path("output/coleta_maxima_20261214.xlsx"), Path("output/rodada_ampla_final_20261214.xlsx"), Path("output/origination_ampla_20261214.xlsx")]
FIELDS = ["fonte","url","codigo","imovel","cidade","categoria","objeto","natureza","status","processo","classe","vara","autor","reu","tipo_credor","matricula","cartorio","data_primeira","minimo_primeira","data_ultima","minimo_ultima","numero_ultima","coletado_em","evidencia","observacoes","edital_conferido"]

def text(row, name):
    value = row.get(name, "")
    if isinstance(value, datetime): return value.isoformat(timespec="minutes")
    return "" if value is None else str(value)

def main():
    rows, seen = [], set()
    mapping = {"Fonte":"fonte","Link do lote":"url","Lote":"codigo","Imóvel":"imovel","Cidade":"cidade","Categoria":"categoria","Objeto do leilão":"objeto","Status do leilão na coleta":"status","Processo (CNJ)":"processo","Classe processual":"classe","Vara":"vara","Credor no anúncio":"autor","Exequente / autor":"autor","Executado(s) / réu(s)":"reu","Tipo de credor (último identificado ou anúncio)":"tipo_credor","Matrícula / registro de imóveis":"matricula","1ª praça — data anunciada":"data_primeira","Lance mínimo da 1ª praça (R$)":"minimo_primeira","Última praça — data anunciada":"data_ultima","Lance mínimo da última praça (R$)":"minimo_ultima","Data da coleta do anúncio":"coletado_em","Observações e pendências":"observacoes","Outras plataformas (links e divergências)":"evidencia"}
    for path in FILES:
        if not path.exists(): continue
        wb = load_workbook(path, read_only=True, data_only=True)
        for sheet in ("Mapeamento", "Revisar", "Descartados"):
            if sheet not in wb.sheetnames: continue
            ws = wb[sheet]; headers = [c.value for c in ws[1]]
            for raw in ws.iter_rows(min_row=2, values_only=True):
                source = dict(zip(headers, raw)); url = text(source, "Link do lote")
                if not url.startswith("https://") or (url, text(source, "Lote")) in seen: continue
                seen.add((url, text(source, "Lote")))
                row = {field: "" for field in FIELDS}
                for key, field in mapping.items(): row[field] = text(source, key)
                row["natureza"] = "Judicial" if "jud" in (row["status"] + row["categoria"]).casefold() else row["categoria"]
                row["numero_ultima"] = "2" if row["data_ultima"] and row["data_primeira"] and row["data_ultima"] != row["data_primeira"] else "1"
                row["evidencia"] = row["evidencia"] or url
                rows.append(row)
        wb.close()
    OUT.parent.mkdir(parents=True, exist_ok=True)
    with OUT.open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=FIELDS); writer.writeheader(); writer.writerows(rows)
    print(f"{len(rows)} registros exportados para {OUT}")

if __name__ == "__main__": main()
