from __future__ import annotations

from datetime import datetime
from pathlib import Path
import csv
import json

from openpyxl import Workbook, load_workbook
from openpyxl.workbook.properties import CalcProperties
from openpyxl.styles import Font, PatternFill
from openpyxl.utils import get_column_letter

HEADERS = [
    "Nº",
    "Fonte",
    "Lote",
    "Link do lote",
    "Imóvel",
    "Cidade",
    "Categoria",
    "Objeto do leilão",
    "Status do leilão na coleta",
    "1ª praça — data anunciada",
    "Lance mínimo da 1ª praça (R$)",
    "Última praça — data anunciada",
    "Lance mínimo da última praça (R$)",
    "Redução do lance mínimo entre 1ª e última praça (%)",
    "Processo (CNJ)",
    "Classe processual",
    "Vara",
    "Credor no anúncio",
    "Último credor identificado no processo",
    "Executado(s) / réu(s)",
    "Tipo de credor (último identificado ou anúncio)",
    "Credor banco, cooperativa ou FIDC?",
    "Último status processual identificado",
    "Sistema e data da consulta",
    "Link da consulta processual",
    "Consulta pública realizada?",
    "Observações e pendências",
    "Caso de exemplo",
    "Validação processual (não afeta a contagem dos 25)",
    "Matrícula / registro de imóveis",
    "Data da coleta do anúncio",
    "Outras plataformas (links e divergências)",
    "Status do mapeamento",
    "Status da qualificação processual",
    "Limitação processual",
    "Fonte da evidência",
    "Método de extração",
]
DISCARDED = [
    "Fonte",
    "Lote",
    "Link do lote",
    "Imóvel",
    "Processo (CNJ)",
    "Exequente / autor",
    "Motivo do descarte",
]
EXECUTION = [
    "Fonte",
    "URLs encontradas",
    "Lotes lidos",
    "Elegíveis",
    "Revisão",
    "Descartados",
    "Erros",
    "Início",
    "Fim",
    "Situação",
    "Detalhes",
    "PLP novas",
    "PDP novas",
    "Cache API",
    "Parada",
    "Imóveis distintos",
    "Sem evidência suficiente",
    "Pendências",
    "HTTP novas",
    "Cache HTTP",
]

# Adjust the model's totals to the actual exported categories and populated rows.
RESUMO_AJUSTES = {
    "B9": '=IFERROR(AVERAGEIFS(Mapeamento!N$2:N$500,Mapeamento!C$2:C$500,"<>",Mapeamento!K$2:K$500,">0"),0)',
    "B27": "=B6-SUM(B20:B26)",
    "C27": "=B7-SUM(C20:C26)",
    "B32": '=COUNTIF(Mapeamento!B$2:B$500,"Mega*")',
}


def _string(cell, value):
    cell.value = "" if value is None else str(value)
    cell.data_type = "s"  # Conteúdo externo nunca pode virar fórmula.


def criar_planilha(
    destino, elegiveis, revisoes, descartados, execucoes, *, template=None
):
    destino = Path(destino)
    destino.parent.mkdir(parents=True, exist_ok=True)
    if template and Path(template).exists():
        wb = load_workbook(template)
    else:
        wb = Workbook()
        wb.active.title = "Resumo"
        wb["Resumo"]["A1"] = "Resumo do mapeamento de leilões judiciais"
    if "Resumo" in wb:
        if template and Path(template).is_file():
            wb["Resumo"]["A27"] = "Outro ou tipo não identificado"
            for cell, formula in RESUMO_AJUSTES.items():
                wb["Resumo"][cell] = formula
        wb["Resumo"]["A2"] = (
            "Coleta pública com evidências por campo. Contagem inclui somente imóveis revalidados."
        )
        # In the supplied workbook, rows 47-48 read AC validation statuses but
        # their formulas pointed to AD (the registration field). Correct that
        # reference while keeping all other Summary formulas and styling.
        for cell in ("B47", "B48"):
            current = wb["Resumo"][cell].value
            if isinstance(current, str) and current.startswith("=COUNTIF("):
                wb["Resumo"][cell] = current.replace(
                    "Mapeamento!AD$2:AD$500", "Mapeamento!AC$2:AC$500"
                )
        if wb.calculation is None:
            wb.calculation = CalcProperties()
        wb.calculation.fullCalcOnLoad = True
        wb.calculation.forceFullCalc = True
        wb.calculation.calcMode = "auto"
    # Keep the supplied model's Summary and Mapping sheets, styles, and formulas.
    ws = wb["Mapeamento"] if "Mapeamento" in wb else wb.create_sheet("Mapeamento")
    if ws.max_row > 1:
        for row in ws.iter_rows(min_row=2):
            for cell in row:
                if cell.data_type != "f":
                    cell.value = None
    for name in ("Revisar", "Execução"):
        if name in wb:
            del wb[name]
    review = wb.create_sheet("Revisar")
    disc = wb["Descartados"] if "Descartados" in wb else wb.create_sheet("Descartados")
    for row in disc.iter_rows(min_row=2):
        for cell in row:
            if cell.data_type != "f":
                cell.value = None
    exe = wb.create_sheet("Execução")
    for sheet, headers in (
        (ws, HEADERS),
        (review, HEADERS + ["Motivo da revisão"]),
        (disc, DISCARDED),
        (exe, EXECUTION),
    ):
        if sheet is not ws or sheet.max_row == 1 and sheet.cell(1, 1).value is None:
            for col, value in enumerate(headers, 1):
                _string(sheet.cell(1, col), value)
        if sheet in (review, exe) or sheet.freeze_panes is None:
            sheet.freeze_panes = "A2"
        sheet.auto_filter.ref = (
            f"A1:{get_column_letter(len(headers))}{max(2, sheet.max_row)}"
        )
        for cell in sheet[1]:
            cell.font = Font(bold=True, color="FFFFFF")
            cell.fill = PatternFill("solid", fgColor="17365D")

    def row_for(l, decisao, manual=None):
        from .auditoria import status_qualificacao
        p1, pn = l.primeira_praca, l.ultima_praca
        consulta = manual or {}
        mat = "; ".join(
            x
            for x in (f"Matrícula {l.matricula}" if l.matricula else "", l.cartorio)
            if x
        )
        values = [
            None,
            l.fonte,
            l.codigo,
            l.url,
            l.imovel,
            l.cidade,
            l.categoria,
            l.objeto,
            l.status,
            p1.data if p1 else None,
            float(p1.minimo) if p1 and p1.minimo is not None else None,
            pn.data if pn else None,
            float(pn.minimo) if pn and pn.minimo is not None else None,
            None,
            l.processo,
            consulta.get("classe") or l.classe,
            l.vara,
            l.autor,
            consulta.get("credor_processo")
            or l.credor_processo
            or "Não identificado na fonte consultada",
            l.reu,
            l.tipo_credor or consulta.get("tipo_credor") or "Não identificado na fonte consultada",
            None,
            consulta.get("status_processual") or l.processo_status or "Não verificado",
            (
                f"{consulta.get('sistema', '')}, {consulta.get('data_consulta', '')}".strip(
                    ", "
                )
                if consulta.get("manual")
                else f"{l.processo_sistema or 'Consulta pública'}, {l.processo_data_consulta:%d/%m/%Y %H:%M}"
                if l.processo_data_consulta
                else "Não verificado"
            ),
            consulta.get("link_consulta") or l.processo_url_consulta,
            consulta.get("consulta_realizada")
            or ("Parcial" if l.processo_consulta_status.startswith("Parcial") else l.processo_consulta_status)
            or ("Sim" if consulta.get("manual") else "Não"),
            " ".join(
                x
                for x in (
                    l.observacoes,
                    (
                        "Credor do anúncio; consulta processual não realizada."
                        if not consulta.get("manual") and not l.processo_data_consulta
                        else ""
                    ),
                )
                if x
            ),
            "Não",
            (
                consulta.get("validacao")
                or (
                    "Consulta pública realizada; consultar evidências e limitações"
                    if l.processo_data_consulta
                    else "Anúncio vigente; confirmação judicial pendente"
                    if l.classe
                    else "Pendente: classe e natureza processual"
                )
            ),
            mat,
            l.coletado_em,
            l.outras_plataformas,
            "Mapeado" if decisao.status in {"Elegível", "Mapeado"} else "Em revisão de mapeamento",
            status_qualificacao(l),
            "; ".join(l.pendencias) or "Não identificado na fonte consultada",
            l.fonte,
            "OCR pendente" if any("OCR" in str(p) for p in l.pendencias) else "extração automática",
        ]
        return values

    def append_safe(sheet, values):
        row = sheet.max_row + 1
        sheet.cell(row, 1).value = None
        for col, value in enumerate(values, 1):
            cell = sheet.cell(row, col)
            if isinstance(value, str):
                _string(cell, value)
            else:
                cell.value = value
        return row

    def write_safe(sheet, row, values):
        for col, value in enumerate(values, 1):
            cell = sheet.cell(row, col)
            if isinstance(value, str):
                _string(cell, value)
            else:
                cell.value = value
        return row

    for i, (l, decision, manual) in enumerate(elegiveis, 2):
        vals = row_for(l, decision, manual)
        row = write_safe(ws, i, vals)
        for col, formula in (
            (1, "=ROW()-1"),
            (14, f'=IFERROR((K{row}-M{row})/K{row},"")'),
            (
                22,
                f'=IF(OR(U{row}="",U{row}="Não identificado na fonte consultada"),"Não identificado",IF(OR(U{row}="Banco",U{row}="FIDC",U{row}="Cooperativa de crédito"),"Sim","Não"))',
            ),
        ):
            if ws.cell(row, col).value is None:
                ws.cell(row, col, formula)
    for l, decision, manual in revisoes:
        values = row_for(l, decision, manual)
        p1, pn = l.primeira_praca, l.ultima_praca
        if p1 and pn and p1.minimo and pn.minimo is not None:
            values[13] = float(1 - pn.minimo / p1.minimo)
        if l.tipo_credor:
            values[21] = (
                "Sim"
                if l.tipo_credor in {"Banco", "FIDC", "Cooperativa de crédito"}
                else "Não"
            )
        append_safe(review, values + ["; ".join(decision.motivos)])
    for i, (l, decision) in enumerate(descartados, 2):
        write_safe(
            disc,
            i,
            [
                l.fonte,
                l.codigo,
                l.url,
                l.imovel,
                l.processo,
                l.autor,
                "; ".join(decision.motivos),
            ],
        )
    for item in execucoes:
        append_safe(exe, [item.get(k, "") for k in EXECUTION])
    for sheet in (review, disc, exe):
        sheet.auto_filter.ref = sheet.dimensions
    for col, width in zip("ABCDEFGHIJK", (23, 20, 14, 12, 12, 14, 10, 20, 20, 16, 65)):
        exe.column_dimensions[col].width = width
    for cells in exe.iter_rows(min_row=2, min_col=8, max_col=9):
        for cell in cells:
            cell.number_format = "dd/mm/yyyy hh:mm"
    # The model reserves formulas through row 500; extend them while preserving
    # any existing formula expression at each position.
    last_row = max(500, len(elegiveis) + 1)
    for row in range(2, last_row + 1):
        for col, formula in (
            (1, f"=ROW()-1"),
            (14, f"=IF(K{row}=0,0,1-M{row}/K{row})"),
            (
                22,
                f'=IF(OR(U{row}="Banco",U{row}="FIDC",U{row}="Cooperativa de crédito"),"Sim","Não")',
            ),
        ):
            if ws.cell(row, col).data_type != "f":
                ws.cell(row, col, formula)
    if last_row > 500 and "Resumo" in wb:
        for row in wb["Resumo"]:
            for cell in row:
                if cell.data_type == "f":
                    cell.value = cell.value.replace("$500", f"\u0024{last_row}")
    if "Resumo" in wb:
        last_discard_row = max(500, len(descartados) + 1)
        for row in wb["Resumo"]:
            for cell in row:
                if cell.data_type == "f" and "Descartados!" in cell.value:
                    cell.value = cell.value.replace(
                        "Descartados!B$2:B$500",
                        f"Descartados!B$2:B${last_discard_row}",
                    )
    # Keep the formula block intact for the Summary worksheet's 500-row ranges.
    # Number formats and readable widths.
    for sheet in (ws, review):
        for row in range(2, sheet.max_row + 1):
            for col in (10, 12, 31):
                sheet.cell(row, col).number_format = "dd/mm/yyyy hh:mm"
            for col in (11, 13):
                sheet.cell(row, col).number_format = "R$ #,##0.00"
            sheet.cell(row, 14).number_format = "0.00%"
        for col in range(1, sheet.max_column + 1):
            sheet.column_dimensions[get_column_letter(col)].width = min(
                44, max(12, len(str(sheet.cell(1, col).value or "")) + 2)
            )
    root = destino.with_suffix("")
    for title, filename in (
        ("Evidências", "evidencias_campos.csv"),
        ("Qualificação", "qualificacao.csv"),
        ("Fila operacional", "fila_revisao.csv"),
    ):
        path = root / filename
        if not path.exists():
            continue
        if title in wb:
            del wb[title]
        sheet = wb.create_sheet(title)
        with path.open(encoding="utf-8-sig", newline="") as f:
            for r, values in enumerate(csv.reader(f), 1):
                for c, value in enumerate(values, 1):
                    _string(sheet.cell(r, c), value[:32000])
                    if value.startswith(("https://", "http://")) and " " not in value:
                        sheet.cell(r, c).hyperlink = value
        sheet.freeze_panes = "A2"
        sheet.auto_filter.ref = sheet.dimensions
        for cell in sheet[1]:
            cell.font = Font(bold=True, color="FFFFFF")
            cell.fill = PatternFill("solid", fgColor="17365D")
        for col in range(1, sheet.max_column + 1):
            sheet.column_dimensions[get_column_letter(col)].width = 30
    manifest = root / "manifesto.json"
    if manifest.exists():
        data = json.loads(manifest.read_text(encoding="utf-8"))
        sheet = (
            wb["Conferência"] if "Conferência" in wb else wb.create_sheet("Conferência")
        )
        for r, (label, key) in enumerate(
            (
                ("Executado em", "executado_em"),
                ("Elegíveis revalidados", "elegiveis"),
                ("Revisar", "revisao"),
                ("Descartados", "descartados"),
                ("Processos com ficha", "processos"),
            ),
            1,
        ):
            _string(sheet.cell(r, 1), label)
            _string(sheet.cell(r, 2), data[key])
        sheet.column_dimensions["A"].width = 30
        sheet.column_dimensions["B"].width = 35
    for sheet in (ws, review):
        for row in sheet.iter_rows(min_row=2):
            if (
                len(row) > 3
                and row[3].value
                and str(row[3].value).startswith("https://")
            ):
                row[3].hyperlink = row[3].value
    resumo = wb["Resumo"]
    for label, value in (("Imóveis elegíveis", len(elegiveis)), ("Candidatos em revisão", len(revisoes)), ("Registros descartados", len(descartados))):
        resumo.append([label, value])
    wb.save(destino)
    return destino
