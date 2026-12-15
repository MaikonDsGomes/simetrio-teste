from datetime import datetime
from decimal import Decimal
from types import SimpleNamespace
import pytest
from coletor.fontes.geckoapi import GeckoAPIClient, GeckoAPIStopped
from coletor.fontes.zuk_gecko import ZukGecko
from coletor.fontes.grupolance import GrupoLance
from coletor.fontes.djen import tipo_ato
from coletor.modelos import Lote, Praca
from coletor.filtros import avaliar


def test_orcamento_zero_nao_faz_chamada(tmp_path):
    class Session:
        def post(self, *a, **k):
            raise AssertionError("Não deve chamar API")

    c = GeckoAPIClient(cache=tmp_path, api_key="teste", session=Session(), max_calls=0)
    with pytest.raises(GeckoAPIStopped):
        c.extract({"type": "plp"})
    assert c.calls == 0


def test_pagina_parcial_e_pdp_falho_preservam_lote(tmp_path):
    url = "https://www.portalzuk.com.br/imovel/sp/cotia/a/123-456"

    class API:
        def extract(self, p):
            if p.get("page") == 1:
                return {
                    "data": {
                        "items": [
                            {
                                "url": url,
                                "metadata": {"judicial": True},
                                "auctionRounds": [
                                    {"label": "2º", "price": None, "date": None}
                                ],
                            }
                        ],
                        "nextPage": 2,
                    }
                }
            raise RuntimeError("HTTP 429")

    s = ZukGecko(
        SimpleNamespace(cache=tmp_path, offline=False),
        api_client=API(),
        include_details=True,
    )
    assert s.listar() == [url]
    lot = s.extrair(url)
    assert lot.url == url and "PDP pendente" in lot.observacoes
    assert s.avisos


def test_grupo_lance_nao_mistura_cards_relacionados():
    html = "<title>Casa, Cotia/SP</title><p>Veja também R$ 9.000.000,00 2ª Praça</p><p>Judicial 123 LOTE 1 Processo 1094135-22.2016.8.26.0100 Autor Banco Réu Pessoa Vara 1ª Comarca Cotia</p>"
    l = GrupoLance.parse(
        html, "https://www.grupolance.com.br/sp/cotia/imoveis/casas/casa-123"
    )
    assert l.processo == "1094135-22.2016.8.26.0100"
    assert l.autor == "Banco" and not l.pracas
    assert avaliar(l).status == "Revisar"


def test_djen_tipifica_sem_aplicar_ato_a_outro_bem():
    assert tipo_ato("Retificação do edital de leilão").startswith("Retificação")
    assert tipo_ato("Suspensão do leilão").startswith("Suspensão")


def test_dois_bens_mesmo_cnj_e_fracao_no_limite():
    from coletor.dedupe import deduplicar

    args = dict(
        fonte="Zuk",
        cidade="Cotia/SP",
        natureza="Judicial",
        classe="Execução de título extrajudicial",
        autor="Credor privado",
        processo="1094135-22.2016.8.26.0100",
        objeto="Fração ideal de 50%",
        pracas=[Praca(1, datetime(2027, 2, 1), Decimal("2000000"))],
        cartorio="1º CRI Cotia",
    )
    a = Lote(url="https://a.example/1", matricula="1", **args)
    b = Lote(url="https://a.example/2", matricula="2", **args)
    groups, uncertain = deduplicar([a, b])
    assert len(groups) == 2 and not uncertain
    assert avaliar(a, hoje=datetime(2026, 12, 14).date()).status == "Elegível"
    a.observacoes = "Fazenda Pública como terceira interessada."
    assert avaliar(a, hoje=datetime(2026, 12, 14).date()).status == "Elegível"
    a.autor = "Fazenda Pública do Estado de São Paulo"
    assert avaliar(a).status == "Descartado"
    a.autor = "Credor privado"
    a.status = "Cancelado por retificação"
    assert avaliar(a).status == "Descartado"
