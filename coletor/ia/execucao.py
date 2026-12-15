import json
import os
from collections import Counter
from pathlib import Path

from openpyxl import load_workbook

from ..evidencias import agora
from .cliente import ClienteAnalise, gravar
from .dossies import montar
from .pdfs import gerar


def executar(workbook, evidence_dir, output_dir, config, client=None):
    root = Path(output_dir)
    root.mkdir(parents=True, exist_ok=True)
    lock = root / ".analise.lock"
    try:
        fd = os.open(lock, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
    except FileExistsError:
        raise RuntimeError(
            "Outra análise pode estar em execução; conferir .analise.lock antes de retomar"
        ) from None
    os.write(fd, str(os.getpid()).encode())
    os.close(fd)
    try:
        dossiers = montar(workbook, evidence_dir, destino=root)
        analyzer = ClienteAnalise(config, root, client)
        results = {}
        for index, (key, d) in enumerate(dossiers.items(), 1):
            print(f"[IA] {index}/{len(dossiers)} — {key}", flush=True)
            result = analyzer.analisar(d)
            results[key] = result
            gravar(root / "analises_ia" / (key + ".estado.json"), result)
        outputs = {
            group: gerar(root / name, group, dossiers, results)
            for group, name in (
                ("mapeados", "analise_preliminar_mapeados.pdf"),
                ("revisao", "triagem_preliminar_revisao.pdf"),
            )
        }
        status = dict(Counter(r["estado"] for r in results.values()))
        summary = {
            "executado_em": agora().isoformat(),
            "estados": status,
            "consumo": analyzer.ledger,
            "pdfs": outputs,
            "concluida": all(r["estado"] == "concluida" for r in results.values()),
            "casos": len(results),
        }
        gravar(root / "analises_ia" / "manifesto_ia.json", summary)
        atualizar_excel(workbook, dossiers, results)
        lines = [
            "# Relatório da execução",
            "",
            f"Análises IA concluídas: {status.get('concluida', 0)} de {len(results)} casos.",
            f"Estados: {json.dumps(status, ensure_ascii=False)}.",
            "Os PDFs incluem indicação explícita de casos pendentes. As abas de seleção não foram alteradas pela IA.",
            f"Reserva conservadora USD: {analyzer.ledger['reservado_usd']}. Estimativa por tokens às tarifas configuradas USD: {analyzer.ledger['custo_observado_usd']}. Esse cálculo não confirma cobrança e pode ser superior ao custo efetivo no plano gratuito.",
            "Para retomar, configure a chave/modelo/preços e execute --retomar para a mesma pasta.",
        ]
        (root / "relatorio_execucao.md").write_text("\n\n".join(lines), encoding="utf8")
        return summary
    finally:
        lock.unlink(missing_ok=True)


def atualizar_excel(workbook, dossiers, results):
    wb = load_workbook(workbook)
    by_url = {
        a["url"]: (results[key], a) for key, d in dossiers.items() for a in d["imoveis"]
    }
    for name in ("Mapeamento", "Revisar"):
        if name not in wb.sheetnames:
            continue
        sheet = wb[name]
        headers = {str(c.value): c.column for c in sheet[1] if c.value}
        columns = {}
        for label in ("Status análise IA", "Resumo análise IA", "Relatório análise IA"):
            col = headers.get(label) or sheet.max_column + 1
            if label not in headers:
                sheet.cell(1, col, label)
            columns[label] = col
        for row in range(2, sheet.max_row + 1):
            url = sheet.cell(row, headers.get("Link do lote", 4)).value
            if not url:
                continue
            entry = by_url.get(str(url))
            state = "Fora do recorte de IA"
            text = ""
            pdf = ""
            if entry:
                result, asset = entry
                state = result["estado"]
                text = result["mensagem"]
                if result.get("analise"):
                    text = " ".join(
                        f["texto"]
                        for f in result["analise"]["resumo"]
                        if f["bem_id"] in {None, asset["id"]}
                    )
                pdf = (
                    "analise_preliminar_mapeados.pdf"
                    if name == "Mapeamento"
                    else "triagem_preliminar_revisao.pdf"
                )
            for label, value in zip(columns, (state, text, pdf)):
                cell = sheet.cell(row, columns[label])
                cell.value = str(value)[:32000]
                cell.data_type = "s"
                if label == "Relatório análise IA" and pdf:
                    cell.hyperlink = pdf
    if "Análise IA" in wb.sheetnames:
        del wb["Análise IA"]
    ws = wb.create_sheet("Análise IA")
    ws.append(["Caso", "Processo", "Estado", "Modelo", "Cache", "Mensagem"])
    for key, r in results.items():
        ws.append(
            [
                key,
                dossiers[key]["processo"],
                r["estado"],
                r.get("modelo", ""),
                str(r.get("cache", False)),
                r["mensagem"],
            ]
        )
        for cell in ws[ws.max_row]:
            cell.data_type = "s"
    ws.freeze_panes = "A2"
    # A failed/interrupted save must not truncate the last usable workbook.
    target = Path(workbook)
    temporary = target.with_name(target.stem + ".ia.tmp.xlsx")
    try:
        wb.save(temporary)
    finally:
        wb.close()
    temporary.replace(target)
