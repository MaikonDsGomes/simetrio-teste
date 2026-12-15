from html import escape
from pathlib import Path
from urllib.parse import urlsplit

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import (
    LongTable,
    PageBreak,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    TableStyle,
)

from .contrato import base_documental, esperados


def gerar(path, group, dossiers, results):
    font = "Helvetica"
    arial = Path("C:/Windows/Fonts/arial.ttf")
    if arial.exists():
        if "SimetrioArial" not in pdfmetrics.getRegisteredFontNames():
            pdfmetrics.registerFont(TTFont("SimetrioArial", str(arial)))
        font = "SimetrioArial"
    styles = getSampleStyleSheet()
    styles.add(
        ParagraphStyle(
            name="CorpoSimples", fontName=font, fontSize=9, leading=12, spaceAfter=5
        )
    )
    styles.add(
        ParagraphStyle(name="CelulaSimples", fontName=font, fontSize=8, leading=10)
    )
    styles.add(
        ParagraphStyle(name="FonteSimples", fontName=font, fontSize=7, leading=9)
    )
    normal = styles["CorpoSimples"]
    small = styles["CelulaSimples"]

    def p(text, style=normal):
        return Paragraph(escape(str(text or "")).replace("\n", "<br/>"), style)

    def sources(ids, d):
        pieces = []
        for ref in ids:
            e = d["evidencias"].get(ref, {})
            label = f"{e.get('fonte', 'Fonte')} | {e.get('tipo_ato', '')} | {e.get('data_ato') or e.get('consultado_em', '')}"
            if e.get("pagina"):
                label += f" | p. {e['pagina']}"
            label = escape(label)
            url = e.get("url", "")
            if urlsplit(url).scheme in {"https", "http"}:
                label = f'<a href="{escape(url, quote=True)}" color="blue">{label}</a>'
            pieces.append(label)
        return Paragraph(
            "<br/><br/>".join(pieces) or "Fonte não identificada",
            styles["FonteSimples"],
        )

    title = (
        "Análise preliminar dos imóveis mapeados"
        if group == "mapeados"
        else "Triagem preliminar dos imóveis em revisão acima de R$ 2 milhões"
    )
    selected = [
        d for d in dossiers.values() if any(a["grupo"] == group for a in d["imoveis"])
    ]
    mapped = sum(a["grupo"] == group for d in selected for a in d["imoveis"])
    story = [
        p(title, styles["Title"]),
        p(f"Simetrio Capital | {len(selected)} casos | {mapped} imóveis"),
        p(
            "Análise descritiva com base nas informações públicas disponíveis. Campos não confirmados permanecem explicitamente pendentes."
        ),
        Spacer(1, 8),
    ]
    if not selected:
        story.append(
            p(
                "Não há imóveis neste grupo na execução. Nenhuma chamada à IA foi necessária."
            )
        )
    for index, d in enumerate(selected):
        if index:
            story.append(PageBreak())
        assets = [a for a in d["imoveis"] if a["grupo"] == group]
        ids = {a["id"] for a in assets}
        result = results[d["id"]]
        analysis = result.get("analise")
        story.extend(
            [
                p(
                    "Processo " + d["processo"]
                    if d["processo"]
                    else "Triagem do anúncio — processo não identificado",
                    styles["Heading1"],
                ),
                p(
                    f"Referência da coleta: {d['data_referencia'] or 'não identificada'}"
                ),
                p(
                    "Texto gerado por IA — aguarda revisão do analista."
                    if result["estado"] == "concluida"
                    else "ANÁLISE IA PENDENTE — informações documentais abaixo não constituem análise gerada por IA."
                ),
                p(result["mensagem"]),
            ]
        )
        if result.get("modelo"):
            story.append(
                p(f"Modelo: {result['modelo']} | Prompt: {result.get('prompt', '')}")
            )
        if result.get("evidencias_omitidas"):
            story.append(
                p(
                    f"Limite de contexto: {result['evidencias_omitidas']} evidências do dossiê não foram enviadas à IA. As conclusões se limitam ao recorte examinado; consulte o dossiê completo."
                )
            )
        for a in assets:
            story.extend(
                [
                    p(f"Lote {a['codigo']} — {a['imovel']}", styles["Heading2"]),
                    p(
                        f"Fonte: {a['fonte']} | Cidade: {a['cidade']} | Objeto: {a['objeto']}"
                    ),
                    p(
                        f"Última etapa anunciada: {a['ultima_etapa'].get('numero', 'não identificada')} | Data: {a['ultima_etapa'].get('data') or 'não identificada'} | Mínimo anunciado (R$): {a['ultima_etapa'].get('minimo') or 'não identificado'}"
                    ),
                ]
            )
            if urlsplit(a["url"]).scheme in {"https", "http"}:
                story.append(
                    Paragraph(
                        f'<a href="{escape(a["url"], quote=True)}" color="blue">Abrir anúncio e conferir informações</a>',
                        normal,
                    )
                )
            if group == "revisao":
                story.extend(
                    [
                        p("Motivos de não mapeamento", styles["Heading3"]),
                        p(a["motivos"] or "Consultar fila operacional e evidências."),
                        p("Prioridade de diligência: " + a["prioridade"]),
                    ]
                )
        warnings = [
            w
            for w in result.get("validacao_ressalvas", [])
            if w.get("bem_id") is None or w.get("bem_id") in ids
        ]
        if warnings:
            story.append(p("Ressalvas da validação automática", styles["Heading3"]))
            story.append(
                p(
                    "A validação registrou ajustes de escopo ou campos/trechos sem suporte. Campos sem suporte ficaram não identificados; trechos narrativos sem suporte foram retirados. A resposta original está preservada para auditoria."
                )
            )
            for warning in warnings:
                story.append(
                    p(f"{warning['secao']} / {warning['campo']}: {warning['motivo']}")
                )
        story.append(
            p(
                "Resumo executivo"
                if analysis
                else "Informações documentais disponíveis",
                styles["Heading2"],
            )
        )
        if analysis:
            summary_facts = [
                f
                for f in analysis["resumo"]
                if f["bem_id"] is None or f["bem_id"] in ids
            ]
            if not summary_facts:
                story.append(
                    p(
                        "Não foi possível validar uma síntese narrativa com as fontes examinadas. Consulte o checklist e as ressalvas abaixo."
                    )
                )
            for fact in summary_facts:
                story.extend([p(fact["texto"]), sources(fact["evidencias"], d)])
        else:
            story.append(
                p(
                    "A síntese por IA será produzida após configurar o acesso e retomar a execução. As respostas documentais foram organizadas pelo coletor."
                )
            )
        answers = analysis["checklist"] if analysis else base_documental(d)
        if group == "revisao":
            allowed = {
                (k["secao"], k["campo"], k["bem_id"])
                for k in esperados({**d, "imoveis": assets})
            }
            answers = [
                a
                for a in answers
                if (a["secao"], a["campo"], a.get("bem_id")) in allowed
            ]
        rows = [[p(x, small) for x in ("Bloco", "Campo", "Resposta", "Evidência")]]
        for answer in answers:
            if answer.get("bem_id") and answer["bem_id"] not in ids:
                continue
            name = answer["campo"]
            if answer.get("bem_id"):
                asset = next(a for a in assets if a["id"] == answer["bem_id"])
                name += f"\nLote {asset['codigo']}"
            response = answer["resposta"] + "\nEstado: " + answer["estado"]
            if answer.get("justificativa_na"):
                response += "\nJustificativa: " + answer["justificativa_na"]
            rows.append(
                [
                    p(answer["secao"], small),
                    p(name, small),
                    p(response, small),
                    sources(answer.get("evidencias", []), d),
                ]
            )
        table = LongTable(
            rows,
            colWidths=[59, 107, 234, 123],
            repeatRows=1,
            hAlign="LEFT",
            splitByRow=1,
            splitInRow=1,
        )
        table.setStyle(
            TableStyle(
                [
                    ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#ededed")),
                    ("GRID", (0, 0), (-1, -1), 0.35, colors.grey),
                    ("VALIGN", (0, 0), (-1, -1), "TOP"),
                    ("LEFTPADDING", (0, 0), (-1, -1), 5),
                    ("RIGHTPADDING", (0, 0), (-1, -1), 5),
                    ("TOPPADDING", (0, 0), (-1, -1), 5),
                    ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
                ]
            )
        )
        story.append(table)
        if analysis:
            for key, label in (
                ("controversias", "Controvérsias documentadas"),
                ("pendencias", "Pendências para aprofundamento"),
                ("diligencias", "Próximas diligências"),
            ):
                story.append(p(label, styles["Heading2"]))
                facts = [
                    f
                    for f in analysis[key]
                    if f["bem_id"] is None or f["bem_id"] in ids
                ]
                if not facts:
                    story.append(
                        p(
                            "Nenhuma informação validada neste bloco; isso não comprova inexistência do fato."
                        )
                    )
                for fact in facts:
                    story.extend([p(fact["texto"]), sources(fact["evidencias"], d)])
        limitations = list(
            dict.fromkeys(x for a in assets for x in a.get("limitacoes", []))
        )
        if limitations:
            story.append(p("Limitações de acesso e informação", styles["Heading2"]))
            for limitation in limitations:
                story.append(p(limitation))
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)

    def footer(canvas, doc):
        canvas.setFont(font, 8)
        canvas.drawString(
            36, 22, "Simetrio Capital — análise preliminar | revisão humana necessária"
        )
        canvas.drawRightString(A4[0] - 36, 22, str(doc.page))

    SimpleDocTemplate(
        str(path),
        pagesize=A4,
        rightMargin=36,
        leftMargin=36,
        topMargin=36,
        bottomMargin=40,
        title=title,
        author="Simetrio Capital",
    ).build(story, onFirstPage=footer, onLaterPages=footer)
    return {"casos": len(selected), "imoveis": mapped, "arquivo": str(path)}
