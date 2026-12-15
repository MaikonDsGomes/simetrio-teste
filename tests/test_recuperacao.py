from copy import deepcopy
from datetime import timedelta
from decimal import Decimal

from coletor.dedupe import consolidar
from coletor.evidencias import agora, registrar
from coletor.modelos import Praca
from coletor.reconciliacao import reconciliar
from test_qualificacao_pipeline import lot


def test_ausencia_de_preco_complementa_sem_criar_conflito():
    a = lot()
    b = deepcopy(a)
    b.url = "https://example.test/edital"
    b.pracas = [Praca(2, a.ultima_praca.data, None)]
    merged = consolidar([a, b])
    assert merged.ultima_praca.minimo == a.ultima_praca.minimo
    assert not merged.divergencia_critica
    b.pracas[0].minimo = Decimal("2100000")
    assert consolidar([a, b]).divergencia_critica


def test_etapa_posterior_incompleta_nao_desaparece_na_consolidacao():
    a = lot()
    b = deepcopy(a)
    b.pracas = [Praca(3)]
    merged = consolidar([a, b])
    assert merged.ultima_praca.numero == 3
    assert merged.ultima_praca.minimo is None
    assert merged.ultima_praca.data is None


def test_fase_executiva_documentada_supera_classe_generica():
    a = lot()
    a.classe = "Procedimento Comum Cível"
    registrar(a, "classe", a.classe, fonte="TJSP")
    registrar(
        a,
        "classe",
        "CUMPRIMENTO DE SENTENÇA",
        fonte="DJEN",
        data_ato=(agora() - timedelta(days=2)).date().isoformat(),
    )
    reconciliar(a, agora())
    assert a.classe == "CUMPRIMENTO DE SENTENÇA"
    assert a.qualificacao["classe_original"] == "Procedimento Comum Cível"
    assert "Superado" in a.evidencias[0]["estado"]


def test_execucao_fiscal_nao_e_apagada_por_reconciliacao():
    a = lot()
    a.classe = "Procedimento Comum Cível"
    registrar(a, "classe", "Execução Fiscal", fonte="TJSP")
    registrar(
        a,
        "classe",
        "CUMPRIMENTO DE SENTENÇA",
        fonte="DJEN",
        data_ato=agora().date().isoformat(),
    )
    reconciliar(a, agora())
    assert a.classe == "Procedimento Comum Cível"
    assert all(e["estado"] == "Identificado" for e in a.evidencias)
