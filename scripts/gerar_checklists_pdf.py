from __future__ import annotations

import argparse
import csv
import sys
from collections import defaultdict
from pathlib import Path

import pymupdf as fitz
from openpyxl import load_workbook

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from coletor.qualificacao import CAMPOS


PAGE = (842, 595)  # A4 landscape, points
INK = (0.10, 0.16, 0.24)
BLUE = (0.10, 0.28, 0.48)
MUTED = (0.36, 0.40, 0.46)
LIGHT = (0.91, 0.94, 0.97)
ORANGE = (0.72, 0.34, 0.08)


def text(value):
    return str(value or "").replace("\r", " ").replace("\n", " ").strip()


def read_table(workbook, sheet_name):
    sheet = workbook[sheet_name]
    iterator = sheet.values
    headers = [text(value) for value in next(iterator)]
    rows = []
    for row in iterator:
        if any(value is not None and text(value) for value in row):
            rows.append({headers[i]: row[i] for i in range(min(len(headers), len(row)))})
    return rows


def wrap_value(value, limit=100):
    value = text(value)
    if len(value) <= limit:
        return value
    return value[: limit - 3].rstrip() + "..."


def build_cases(workbook_path, evidence_dir):
    wb = load_workbook(workbook_path, data_only=True, read_only=True)
    cases = defaultdict(lambda: {"lots": [], "classification": "Revisar"})
    for sheet_name, classification in (("Mapeamento", "Elegível na coleta"), ("Revisar", "Revisar")):
        for row in read_table(wb, sheet_name):
            cnj = text(row.get("Processo (CNJ)"))
            if not cnj:
                continue
            cases[cnj]["lots"].append(row)
            if classification == "Elegível na coleta":
                cases[cnj]["classification"] = classification

    qualifications = defaultdict(lambda: defaultdict(list))
    qpath = evidence_dir / "qualificacao.csv"
    if qpath.exists():
        with qpath.open(encoding="utf-8-sig", newline="") as stream:
            for row in csv.DictReader(stream):
                cnj = text(row.get("processo"))
                if cnj in cases:
                    qualifications[cnj][(text(row.get("secao")), text(row.get("campo")))].append(row)
    evidence = {}
    epath = evidence_dir / "evidencias_campos.csv"
    if epath.exists():
        with epath.open(encoding="utf-8-sig", newline="") as stream:
            for row in csv.DictReader(stream):
                evidence[text(row.get("id"))] = row
    return cases, qualifications, evidence


def draw_header(page, cnj, classification, page_no, total_pages):
    page.draw_rect(fitz.Rect(0, 0, PAGE[0], 54), color=BLUE, fill=BLUE)
    page.insert_text((30, 24), "CHECKLIST DE QUALIFICAÇÃO PROCESSUAL", fontsize=15, fontname="hebo", color=(1, 1, 1))
    page.insert_text((30, 43), f"Processo {cnj} | {classification}", fontsize=9, fontname="helv", color=(1, 1, 1))
    page.insert_text((PAGE[0] - 105, 35), f"Página {page_no}/{total_pages}", fontsize=8, fontname="helv", color=(1, 1, 1))


def draw_lot_summary(page, lots, y):
    page.insert_text((30, y), "Bens e anúncios vinculados", fontsize=11, fontname="hebo", color=BLUE)
    y += 14
    for lot in lots:
        label = " | ".join(filter(None, [
            text(lot.get("Fonte")),
            f"Lote {text(lot.get('Lote'))}" if text(lot.get("Lote")) else "",
            text(lot.get("Imóvel")),
            text(lot.get("Cidade")),
            text(lot.get("Status do leilão na coleta")),
        ]))
        price = lot.get("Lance mínimo da última praça (R$)")
        if isinstance(price, (int, float)):
            label += f" | última praça: R$ {price:,.2f}"
        rect = fitz.Rect(30, y - 10, PAGE[0] - 30, y + 9)
        page.draw_rect(rect, color=LIGHT, fill=LIGHT)
        page.insert_textbox(fitz.Rect(36, y - 8, PAGE[0] - 40, y + 8), wrap_value(label, 160), fontsize=8, fontname="helv", color=INK)
        url = text(lot.get("Link do lote"))
        if url.startswith("http"):
            page.insert_text((PAGE[0] - 98, y + 7), "Abrir anúncio", fontsize=7, fontname="helv", color=BLUE)
            page.insert_link({"kind": fitz.LINK_URI, "from": fitz.Rect(PAGE[0] - 102, y - 8, PAGE[0] - 38, y + 10), "uri": url})
        y += 22
    return y + 3


def field_records(cnj, qualifications):
    records = []
    for section, fields in CAMPOS.items():
        for field in fields:
            rows = qualifications[cnj].get((section, field), [])
            # Preserve distinct public observations instead of choosing among conflicts.
            unique = []
            seen = set()
            for row in rows:
                key = (text(row.get("resposta")), text(row.get("fonte")), text(row.get("url")))
                if key not in seen:
                    seen.add(key)
                    unique.append(row)
            records.append((section, field, unique))
    return records


def draw_field(page, x, y, width, section, label, rows, evidence, height=39):
    page.draw_rect(fitz.Rect(x, y, x + width, y + height - 3), color=(0.88, 0.91, 0.94), fill=(1, 1, 1), width=0.5)
    page.insert_text((x + 5, y + 10), wrap_value(label, 55), fontsize=7.5, fontname="hebo", color=INK)
    if not rows:
        page.insert_text((x + 5, y + 21), "Não identificado na fonte consultada", fontsize=7.2, fontname="helv", color=MUTED)
        page.insert_text((x + 5, y + 31), "Fonte pública consultada: sem informação localizada nesta coleta", fontsize=6.5, fontname="helv", color=MUTED)
        return
    chosen = rows[-2:]
    first = chosen[0]
    response = text(first.get("resposta")) or "Não identificado na fonte consultada"
    page.insert_text((x + 5, y + 21), wrap_value(response, 82), fontsize=7.1, fontname="helv", color=INK)
    ev = evidence.get(text(first.get("evidencia")), {})
    source = text(first.get("fonte")) or "Fonte não identificada"
    pg = text(ev.get("pagina")) or text(first.get("pagina"))
    excerpt = text(ev.get("trecho"))
    source_line = f"Fonte: {source}" + (f" | p. {pg}" if pg else "")
    page.insert_text((x + 5, y + 31), wrap_value(source_line + (f" | {excerpt}" if excerpt else ""), 105), fontsize=6.2, fontname="helv", color=MUTED)
    url = text(first.get("url")) or text(ev.get("url"))
    if url.startswith("http"):
        link_rect = fitz.Rect(x + width - 51, y + 2, x + width - 3, y + 12)
        page.insert_text((link_rect.x0, link_rect.y1 - 1), "fonte/link", fontsize=6.2, fontname="helv", color=BLUE)
        page.insert_link({"kind": fitz.LINK_URI, "from": link_rect, "uri": url})


def generate(workbook_path: Path, evidence_dir: Path, output_path: Path):
    cases, qualifications, evidence = build_cases(workbook_path, evidence_dir)
    doc = fitz.open()
    cover = doc.new_page(width=PAGE[0], height=PAGE[1])
    cover.draw_rect(fitz.Rect(0, 0, PAGE[0], PAGE[1]), color=(0.97, 0.98, 0.99), fill=(0.97, 0.98, 0.99))
    cover.draw_rect(fitz.Rect(0, 0, PAGE[0], 105), color=BLUE, fill=BLUE)
    cover.insert_text((40, 48), "QUALIFICAÇÃO PRELIMINAR DE PROCESSOS", fontsize=20, fontname="hebo", color=(1, 1, 1))
    cover.insert_text((40, 76), "Leilões judiciais de imóveis - Estado de São Paulo", fontsize=12, fontname="helv", color=(1, 1, 1))
    cover.insert_text((40, 150), f"Processos com checklist: {len(cases)}", fontsize=13, fontname="hebo", color=INK)
    cover.insert_text((40, 177), "Os checklists abrangem os imóveis elegíveis na coleta e os candidatos em revisão com CNJ identificado.", fontsize=9, fontname="helv", color=INK)
    cover.insert_text((40, 200), "Campos sem informação localizada são marcados como 'Não identificado na fonte consultada'.", fontsize=9, fontname="helv", color=INK)
    cover.insert_text((40, 235), "Este material é uma triagem automatizada, não substitui a análise integral dos autos nem constitui parecer jurídico.", fontsize=9, fontname="helv", color=ORANGE)
    cover.insert_text((40, 280), "Fonte dos registros: planilha e evidências da execução indicada no nome do arquivo.", fontsize=9, fontname="helv", color=MUTED)
    cover.insert_text((40, 305), f"Gerado a partir de {len(evidence)} evidências de campo.", fontsize=9, fontname="helv", color=MUTED)

    # Four fields per page-column group; every process uses the complete checklist schema.
    fields_per_page = 20
    for cnj, case in sorted(cases.items()):
        records = field_records(cnj, qualifications)
        pages_for_case = max(1, (len(records) + fields_per_page - 1) // fields_per_page)
        for page_index in range(pages_for_case):
            page = doc.new_page(width=PAGE[0], height=PAGE[1])
            draw_header(page, cnj, case["classification"], page_index + 1, pages_for_case)
            y0 = 69
            if page_index == 0:
                y0 = draw_lot_summary(page, case["lots"], y0)
                page.insert_text((30, y0 + 4), "Checklist", fontsize=11, fontname="hebo", color=BLUE)
                y0 += 13
            chunk = records[page_index * fields_per_page:(page_index + 1) * fields_per_page]
            card_h = min(39, (PAGE[1] - y0 - 28) / 10)
            col_gap = 12
            col_w = (PAGE[0] - 60 - col_gap) / 2
            for i, (section, label, rows) in enumerate(chunk):
                col = 0 if i < 10 else 1
                row_index = i if i < 10 else i - 10
                x = 30 + col * (col_w + col_gap)
                y = y0 + row_index * card_h
                draw_field(page, x, y, col_w, section, f"{section} - {label}", rows, evidence, card_h)

    # Add consistent footer and page numbering after all pages exist.
    total = len(doc)
    for index, page in enumerate(doc):
        page.draw_line(fitz.Point(30, PAGE[1] - 23), fitz.Point(PAGE[0] - 30, PAGE[1] - 23), color=(0.82, 0.85, 0.88), width=0.5)
        page.insert_text((30, PAGE[1] - 10), "Uso interno | Dados públicos consultados em 14/12/2026", fontsize=7, fontname="helv", color=MUTED)
        page.insert_text((PAGE[0] - 72, PAGE[1] - 10), f"{index + 1}/{total}", fontsize=7, fontname="helv", color=MUTED)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    doc.save(output_path, garbage=4, deflate=True)
    doc.close()
    check = fitz.open(output_path)
    if len(check) < 2 or "CHECKLIST DE QUALIFICAÇÃO PROCESSUAL" not in check[1].get_text():
        raise RuntimeError("A validação do PDF falhou: cabeçalho de checklist ausente")
    return len(cases), len(check)


def main():
    parser = argparse.ArgumentParser(description="Gera PDF combinado com checklists processuais preliminares")
    parser.add_argument("--workbook", type=Path, required=True)
    parser.add_argument("--evidence-dir", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    cases, pages = generate(args.workbook, args.evidence_dir, args.output)
    print(f"PDF gerado: {args.output} | processos: {cases} | páginas: {pages}")


if __name__ == "__main__":
    main()
