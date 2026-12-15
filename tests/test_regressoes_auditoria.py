from copy import deepcopy
from datetime import timedelta
from decimal import Decimal
import json
import pytest
from openpyxl import Workbook, load_workbook

from coletor.documentos import analisar_edital, extrair_pdf
from coletor.evidencias import agora, evidenciar_anuncio, revalidar
from coletor.filtros import avaliar
from coletor.revisao import COLUNAS, aplicar
from coletor.planilha import criar_planilha
from coletor.historico_decisoes import (
    aplicar as aplicar_historico,
    carregar as carregar_historico,
    motivo_exclusao_segunda_praca,
)
from coletor.qualificacao import exportar_operacional
from coletor.validar_saida import validar
from test_qualificacao_pipeline import lot, make_pdf
from coletor.modelos import Praca


@pytest.mark.parametrize(
    "autor",
    [
        "União",
        "União Federal",
        "UNIÃO FEDERAL (FAZENDA NACIONAL)",
        "Credor privado; União Federal",
        "Estado de São Paulo",
        "Município de Cotia",
    ],
)
def test_polo_ativo_publico_excluido(autor):
    l = lot()
    l.autor = autor
    evidenciar_anuncio(l)
    assert revalidar(l, avaliar(l)).status == "Descartado"


def test_fazenda_interessada_nao_vira_autora():
    l = lot()
    l.observacoes = "Fazenda Pública como terceira interessada."
    evidenciar_anuncio(l)
    assert revalidar(l, avaliar(l)).status == "Elegível"


def test_revogacao_historica_de_praca_unica_fica_auditavel():
    l = lot()
    l.fonte = "Zuk"
    l.codigo = "L-10"
    l.natureza = "Judicial"
    l.status = "Aberto"
    l.pracas = [Praca(1, agora() + timedelta(days=30), Decimal("2500000"))]
    evidenciar_anuncio(l)
    decision = avaliar(l)
    old_reason = "Apenas primeira praça: segunda etapa exigida para inclusão"
    old = {"Fonte": "Zuk", "Lote": "L-10", "Motivo do descarte": old_reason}
    assert motivo_exclusao_segunda_praca(old_reason)
    assert not motivo_exclusao_segunda_praca("Apenas primeira praça; leilão cancelado")
    revoked = aplicar_historico(l, decision, {f"url:{l.url.casefold()}": old}, [])
    assert revoked is not None
    assert revoked["status_anterior"] == "Descartado"
    assert revoked["motivo_anterior"] == old_reason
    assert revoked["decisao_atual"] == "Elegível"
    assert revoked["texto"].startswith(
        "Exclusão revogada: praça única considerada como última praça; lance mínimo de R$ 2.500.000,00; evidência "
    )
    assert revoked["texto"] in l.observacoes
    assert "Decisão anterior: Descartado" in l.observacoes
    assert "Nova decisão: Elegível" in l.observacoes
    assert any(revoked["texto"] in motive for motive in decision.motivos)


def test_historico_de_exclusao_pode_vir_de_planilha_anterior(tmp_path):
    previous = tmp_path / "anterior.xlsx"
    target = tmp_path / "nova.xlsx"
    wb = Workbook()
    sheet = wb.active
    sheet.title = "Descartados"
    sheet.append(["Fonte", "Lote", "Link do lote", "Motivo do descarte"])
    sheet.append(
        [
            "Zuk",
            "L-10",
            "https://example.test/imovel/sp/cotia/1",
            "Apenas primeira praça",
        ]
    )
    wb.save(previous)
    old_event = {
        "url": "https://example.test/imovel/sp/cotia/2",
        "decisao_anterior": "Apenas primeira praça",
        "chaves": ["url:https://example.test/imovel/sp/cotia/2"],
    }
    previous.with_suffix(".historico_decisoes.json").write_text(
        json.dumps({"revogacoes": [old_event]}), encoding="utf-8"
    )

    exclusions, revoked, sidecar = carregar_historico(target, previous)
    assert "url:https://example.test/imovel/sp/cotia/1" in exclusions
    assert revoked == [old_event]
    assert sidecar == target.with_suffix(".historico_decisoes.json")


@pytest.mark.parametrize(
    "etapa",
    [
        "2º Leilão com data a designar e mínimo pendente.",
        "2º Leilão sem encerramento informado, R$ 1.500.000,00.",
    ],
)
def test_ultima_praca_sem_data_nunca_recua_para_primeira(tmp_path, etapa):
    l = lot()
    l.pracas = [
        Praca(1, agora() + timedelta(days=30), Decimal("3000000")),
        Praca(2, None, None),
    ]
    date = (agora() + timedelta(days=30)).strftime("%d/%m/%Y")
    path = tmp_path / "edital.pdf"
    make_pdf(
        path,
        f"DO LEILÃO: 1º Leilão encerra em {date} às 15:00, R$ 3.000.000,00. {etapa} DOS PAGAMENTOS: conforme edital.",
    )
    analisar_edital(l, extrair_pdf(path, ocr=False), "https://example.test/edital.pdf")
    assert l.ultima_praca.numero == 2
    assert l.ultima_praca.data is None
    assert avaliar(l).status != "Elegível"


def test_edital_omite_posterior_nao_atesta_valor_do_anuncio(tmp_path):
    l = lot()
    l.pracas.insert(0, Praca(1, agora() + timedelta(days=30), Decimal("3000000")))
    date = (agora() + timedelta(days=30)).strftime("%d/%m/%Y")
    path = tmp_path / "incompleto.pdf"
    make_pdf(
        path,
        f"DO LEILÃO: 1º Leilão encerra em {date} às 15:00, R$ 3.000.000,00. DOS PAGAMENTOS: conforme edital.",
    )
    analisar_edital(l, extrair_pdf(path, ocr=False), "https://example.test/edital.pdf")
    assert l.ultima_praca.numero == 2
    assert l.ultima_praca.minimo is None
    assert l.ultima_praca.data is None
    assert not any(e["campo"] == "minimo_ultima" for e in l.evidencias)
    assert avaliar(l).status == "Revisar"


def row(l, valor):
    r = {k: "" for k in COLUNAS}
    r.update(
        processo=l.processo,
        url_bem=l.url,
        campo="objeto",
        valor=valor,
        estado="Identificado",
        fonte="Edital",
        url_fonte=l.url,
        conferido_em=agora().isoformat(),
        responsavel="Teste",
        acao="resolver",
        justificativa="Objeto conferido",
    )
    return r


def test_resolver_idempotente_inclusive_apos_consolidar():
    from coletor.dedupe import consolidar

    l = lot()
    evidenciar_anuncio(l)
    r = row(l, "Imóvel inteiro")
    aplicar(l, [r])
    before = deepcopy(l.evidencias)
    merged = consolidar([l])
    aplicar(merged, [r])
    assert merged.evidencias == before
    assert revalidar(merged, avaliar(merged)).status == "Elegível"


def test_replay_de_duas_revisoes_preserva_ultima_decisao():
    l = lot()
    evidenciar_anuncio(l)
    rows = [row(l, "Direitos aquisitivos"), row(l, "Fração ideal de 50%")]
    aplicar(l, rows)
    before = deepcopy(l.evidencias)
    aplicar(l, rows)
    assert l.evidencias == before
    assert l.objeto == "Fração ideal de 50%"
    assert (
        sum(
            e["campo"] == "objeto" and e["estado"] == "Identificado"
            for e in l.evidencias
        )
        == 1
    )


def entrega(tmp_path):
    l = lot()
    evidenciar_anuncio(l)
    path = tmp_path / "saida.xlsx"
    exportar_operacional(path, [(l, avaliar(l), None)], [], [], [], {})
    from pathlib import Path

    template = (
        Path(__file__).parents[1]
        / "templates"
        / "Mapeamento de leiloes judiciais SP - exemplo.xlsx"
    )
    criar_planilha(path, [(l, avaliar(l), None)], [], [], [], template=template)
    return path


@pytest.mark.parametrize(
    "formula",
    [
        "=COUNTA(Descartados!B$2:B$500)",
        "=COUNTA(Mapeamento!C$2:C$2)",
        "=COUNTA(Mapeamento!C$2:C$500)+1",
        "=0",
    ],
)
def test_validador_rejeita_formula_adulterada(tmp_path, formula):
    path = entrega(tmp_path)
    w = load_workbook(path)
    w["Resumo"]["B6"] = formula
    w.save(path)
    with pytest.raises(ValueError, match="B6"):
        validar(path)


def test_validador_aceita_formula_e_contagem_corretas(tmp_path):
    path = entrega(tmp_path)
    # A workbook generated without a template needs the standard summary formula.
    w = load_workbook(path)
    w["Resumo"]["B6"] = "=COUNTA(Mapeamento!C$2:C$500)"
    w.save(path)
    assert validar(path)["contagens"]["Mapeamento"] == 1


def test_validador_rejeita_soma_adulterada(tmp_path):
    path = entrega(tmp_path)
    w = load_workbook(path)
    w["Resumo"]["B7"] = "=SUM(Mapeamento!M$2:M$500)+100"
    w.save(path)
    with pytest.raises(ValueError, match="B7"):
        validar(path)
