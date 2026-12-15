from datetime import datetime
from decimal import Decimal

from coletor.dedupe import deduplicar
from coletor.documentos import analisar_edital_texto, calendario_explicito
from coletor.filtros import avaliar, cnj_valido
from coletor.fontes.mega import data_br, dinheiro
from coletor.modelos import Lote, Praca
from coletor.planilha import criar_planilha


def lote(**kw):
    fields = dict(
        fonte="Mega",
        url="https://megaleiloes.com.br/imoveis/apartamentos/sp/sao-paulo/J1",
        processo="1094135-22.2016.8.26.0100",
        natureza="Cumprimento de sentença",
        classe="Cumprimento de sentença",
        cidade="São Paulo/SP",
        objeto="Imóvel inteiro",
        autor="Banco Fibra",
        tipo_credor="Banco",
        pracas=[Praca(1, datetime(2027, 2, 4), Decimal("2000000.00"))],
    )
    fields.update(kw)
    return Lote(**fields)


def test_conversores_br():
    assert dinheiro("Lance: R$ 2.058.079,85") == Decimal("2058079.85")
    assert data_br("04/02/2027 às 10:30") == datetime(2027, 2, 4, 10, 30)


def test_cnj_mod97():
    assert cnj_valido("1094135-22.2016.8.26.0100")
    assert not cnj_valido("1094135-23.2016.8.26.0100")


def test_corte_limite():
    assert avaliar(lote()).status == "Elegível"
    assert (
        avaliar(
            lote(pracas=[Praca(1, datetime(2027, 2, 4), Decimal("1999999.99"))])
        ).status
        == "Descartado"
    )


def test_autor_matricula_e_consulta_processual_nao_sao_gates_de_contagem():
    assert avaliar(lote(autor="", matricula="", cartorio="")).status == "Elegível"


def test_execucao_de_titulo_extrajudicial_em_leilao_judicial():
    assert (
        avaliar(
            lote(natureza="Judicial", classe="Execução de Título Extrajudicial")
        ).status
        == "Elegível"
    )
    assert (
        avaliar(
            lote(natureza="Judicial", classe="Cumprimento Provisório de Sentença")
        ).status
        == "Elegível"
    )
    assert (
        avaliar(
            lote(natureza="Extrajudicial", classe="Execução de Título Extrajudicial")
        ).status
        == "Descartado"
    )
    assert (
        avaliar(lote(credor_processo="Município de São Paulo")).status == "Descartado"
    )


def test_regras_filtro():
    assert (
        "extrajudicial"
        in " ".join(avaliar(lote(natureza="Extrajudicial")).motivos).lower()
    )
    assert (
        "fiscal"
        in " ".join(
            avaliar(lote(classe="Execução fiscal", autor="Fazenda Pública")).motivos
        ).lower()
    )
    assert avaliar(lote(processo="")).status == "Revisar"
    assert (
        avaliar(
            lote(cidade="Curitiba/PR", url="https://site.test/imovel/pr/curitiba")
        ).status
        == "Descartado"
    )
    assert avaliar(lote(cidade="Curitiba/PR")).status == "Revisar"
    assert avaliar(lote(autor="Fazenda Pública do Estado de SP")).status == "Descartado"
    assert (
        avaliar(
            lote(classe="Cumprimento de sentença contra Fazenda Pública", autor="")
        ).status
        == "Elegível"
    )
    assert (
        avaliar(
            lote(observacoes="Fazenda Pública aparece em notícia sem indicação do polo")
        ).status
        == "Revisar"
    )
    assert (
        avaliar(
            lote(cidade="", url="https://portalzuk.com.br/imovel/pr/cwb/123-abc")
        ).status
        == "Descartado"
    )
    assert (
        avaliar(lote(url="https://portalzuk.com.br/imovel/pr/cwb/123-abc")).status
        == "Revisar"
    )
    assert avaliar(lote(status="cancelado")).status == "Descartado"
    assert (
        avaliar(
            lote(status="suspenso", pracas=[Praca(1, None, Decimal("2500000"))])
        ).status
        == "Descartado"
    )
    assert (
        avaliar(
            lote(
                status="suspenso",
                pracas=[Praca(1, datetime(2027, 2, 4), Decimal("2500000"))],
            )
        ).status
        == "Elegível"
    )
    assert avaliar(lote(natureza="Falência")).status == "Descartado"
    assert avaliar(lote(processo="1094135-23.2016.8.26.0100")).status == "Revisar"
    assert avaliar(lote(processo="1094135-22.2016.8.19.0100")).status == "Descartado"
    assert (
        avaliar(lote(pracas=[Praca(1, datetime(2027, 2, 4), None)])).status == "Revisar"
    )
    assert (
        avaliar(
            lote(pracas=[Praca(1, datetime(2026, 12, 14), Decimal("2500000"))]),
            hoje=datetime(2026,12,14).date(),
        ).status
        == "Revisar"
    )


def test_dedupe_por_matricula_e_processo_distinto():
    a = lote(
        matricula="62.345", cartorio="1º Oficial", codigo="J1", imovel="Descrição A"
    )
    b = lote(
        matricula="62.345",
        cartorio="1º Oficial",
        codigo="J2",
        fonte="Zuk",
        url="https://portalzuk.com.br/imovel/sp/sao-paulo/62-abc",
        imovel="Descrição divergente",
    )
    c = lote(matricula="9", cartorio="2º Oficial", processo=a.processo)
    groups, uncertain = deduplicar([a, b, c])
    assert sorted(len(g) for g in groups) == [1, 2]
    assert not uncertain
    from coletor.dedupe import consolidar

    merged = consolidar([a, b])
    assert "Zuk:" in merged.outras_plataformas
    assert "descrição" in merged.outras_plataformas


def test_ultima_praca_usa_numero_mesmo_quando_data_ausente():
    x = lote(
        pracas=[
            Praca(1, datetime(2027, 2, 4), Decimal("3000000")),
            Praca(2, None, Decimal("1800000")),
        ]
    )
    assert x.ultima_praca.numero == 2
    assert avaliar(x).status == "Descartado"


def test_praca_unica_primeira_e_ultima_para_o_corte():
    x = lote(pracas=[Praca(1, datetime(2027, 1, 20), Decimal("2500000"))])
    assert x.praca_unica is True
    assert x.ultima_praca is x.primeira_praca
    assert avaliar(x).status == "Elegível"
    assert "Praça única (nº 1)" in avaliar(x).motivos[1]


def test_calendario_com_apenas_primeira_praca_usa_a_etapa_anunciada():
    text = "1ª praça encerra em 20/01/2027 às 15:00, lance mínimo de R$ 2.500.000,00."
    rounds = calendario_explicito(text)
    assert len(rounds) == 1
    assert rounds[0][0].numero == 1
    assert rounds[0][0].minimo == Decimal("2500000.00")
    assert rounds[0][0].data == datetime(2027, 1, 20, 15)
    parsed = lote(pracas=[])
    analisar_edital_texto(parsed, text, "https://example.test/edital.pdf", fonte="DJEN")
    assert parsed.praca_unica is True
    assert parsed.ultima_praca.minimo == Decimal("2500000.00")


def test_praça_sem_numero_nao_e_confirmada_como_praça_unica():
    x = lote(pracas=[Praca(None, datetime(2027, 1, 20), Decimal("2500000"))])
    assert x.praca_unica is False
    assert avaliar(x).status == "Revisar"
    assert "Número da última etapa não identificado" in avaliar(x).motivos


def test_primeira_acima_e_segunda_abaixo_continua_usando_ultima():
    x = lote(
        pracas=[
            Praca(1, datetime(2027, 1, 20), Decimal("2500000")),
            Praca(2, datetime(2027, 1, 27), Decimal("1900000")),
        ]
    )
    assert x.praca_unica is False
    decision = avaliar(x)
    assert decision.status == "Descartado"
    assert "última praça abaixo" in decision.motivos[0]


def test_etapa_de_maior_numero_e_usada_mesmo_quando_nao_e_segunda():
    x = lote(
        pracas=[
            Praca(1, datetime(2027, 1, 20), Decimal("5000000")),
            Praca(3, datetime(2027, 2, 10), Decimal("1800000")),
        ]
    )
    assert x.ultima_praca.numero == 3
    assert avaliar(x).status == "Descartado"
    assert "última praça abaixo" in avaliar(x).motivos[0]


def test_planilha_sem_formula_de_conteudo_externo(tmp_path):
    l = lote(imovel="=1+1", matricula="62.345", cartorio="1º Oficial")
    path = criar_planilha(tmp_path / "out.xlsx", [(l, avaliar(l), None)], [], [], [])
    from openpyxl import load_workbook

    wb = load_workbook(path, data_only=False)
    ws = wb["Mapeamento"]
    assert ws["A2"].value == "=ROW()-1"
    assert ws["E2"].data_type == "s"
    assert ws["E2"].value == "=1+1"
    assert "Resumo" in wb.sheetnames


def test_template_simetrio_preserva_resumo_formulas_e_limpa_amostras(tmp_path):
    from pathlib import Path
    from openpyxl import load_workbook

    template = (
        Path(__file__).parents[1]
        / "templates"
        / "Mapeamento de leiloes judiciais SP - exemplo.xlsx"
    )
    path = criar_planilha(tmp_path / "modelo.xlsx", [], [], [], [], template=template)
    wb = load_workbook(path, data_only=False)
    assert wb.sheetnames[:3] == ["Resumo", "Mapeamento", "Descartados"]
    assert wb["Resumo"]["B6"].value == "=COUNTA(Mapeamento!C$2:C$500)"
    assert (
        wb["Resumo"]["B47"].value
        == '=COUNTIF(Mapeamento!AC$2:AC$500,"Pendente: classe e natureza processual")'
    )
    assert (
        wb["Resumo"]["B48"].value
        == '=COUNTIF(Mapeamento!AC$2:AC$500,"Anúncio vigente; confirmação judicial pendente")'
    )
    assert wb["Mapeamento"]["C2"].value is None
    assert wb["Descartados"]["B2"].value is None
    assert wb["Mapeamento"]["A500"].value == "=ROW()-1"
    assert wb["Mapeamento"].freeze_panes == "F2"
