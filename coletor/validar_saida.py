"""Verifica integridade dos artefatos; não recalcula fórmulas de Excel."""

import argparse
import json
from pathlib import Path
from urllib.parse import urlsplit
from decimal import Decimal
from openpyxl import load_workbook
from .planilha import RESUMO_AJUSTES


def _validar_formulas_resumo(wb, quantidade):
    # The supplied template is the trusted contract, not the output being audited.
    template = (
        Path(__file__).parents[1]
        / "templates"
        / "Mapeamento de leiloes judiciais SP - exemplo.xlsx"
    )
    model = load_workbook(template, data_only=False)
    last = max(500, quantidade + 1)
    expected = {}
    for row in model["Resumo"]:
        for cell in row:
            if cell.data_type == "f":
                formula = RESUMO_AJUSTES.get(cell.coordinate, cell.value).replace("$500", "$" + str(last))
                if cell.coordinate in {"B47", "B48"}:
                    formula = formula.replace(
                        "Mapeamento!AD$2:AD$", "Mapeamento!AC$2:AC$"
                    )
                expected[cell.coordinate] = formula
    model.close()
    for address, formula in expected.items():
        if wb["Resumo"][address].value != formula:
            raise ValueError(f"Fórmula divergente em Resumo!{address}")
    for row in wb["Resumo"]:
        for cell in row:
            if cell.data_type == "f" and cell.coordinate not in expected:
                raise ValueError(f"Fórmula inesperada em Resumo!{cell.coordinate}")


def validar(path):
    path = Path(path)
    root = path.with_suffix("")
    manifest = json.loads((root / "manifesto.json").read_text(encoding="utf-8"))
    wb = load_workbook(path, data_only=False)
    expected = {
        "Mapeamento": manifest["elegiveis"],
        "Revisar": manifest["revisao"],
        "Descartados": manifest["descartados"],
    }
    for name, count in expected.items():
        if name not in wb:
            raise ValueError("Aba ausente: " + name)
        index = 1 if name == "Descartados" else 2
        observed = sum(
            bool(row[index]) for row in wb[name].iter_rows(min_row=2, values_only=True)
        )
        if observed != count:
            raise ValueError(f"Contagem divergente em {name}: {observed} / {count}")
    for name in (
        "Resumo",
        "Execução",
        "Evidências",
        "Qualificação",
        "Fila operacional",
        "Conferência",
    ):
        if name not in wb:
            raise ValueError("Aba ausente: " + name)
    for sheet in wb:
        for row in sheet:
            for cell in row:
                if cell.hyperlink:
                    target = cell.hyperlink.target or ""
                    if urlsplit(target).scheme not in {"http", "https"}:
                        raise ValueError(
                            f"Link inesperado: {sheet.title} {cell.coordinate}"
                        )
                    if str(cell.value) != target:
                        raise ValueError(
                            f"Link diverge da URL exibida: {sheet.title} {cell.coordinate}"
                        )
                if cell.data_type == "f" and sheet.title not in {
                    "Resumo",
                    "Mapeamento",
                }:
                    raise ValueError(
                        f"Fórmula inesperada em conteúdo externo: {sheet.title} {cell.coordinate}"
                    )
    _validar_formulas_resumo(wb, manifest["elegiveis"])
    minimums = []
    for row in wb["Mapeamento"].iter_rows(min_row=2, values_only=True):
        if row[2]:
            value = row[12]
            try:
                minimum = Decimal(str(value))
            except Exception as exc:
                raise ValueError("Mínimo inválido no Mapeamento") from exc
            if not minimum.is_finite():
                raise ValueError("Mínimo não finito no Mapeamento")
            minimums.append(minimum)
    return {
        "arquivo": str(path),
        "contagens": expected,
        "processos": manifest["processos"],
        "soma_minimos_calculada": str(sum(minimums, Decimal("0"))),
        "formulas": "expressões verificadas; recálculo requer Excel/LibreOffice",
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("planilha")
    args = ap.parse_args()
    print(json.dumps(validar(args.planilha), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
