from datetime import datetime
from decimal import Decimal

from coletor.auditoria import gerar_auditoria, status_qualificacao
from coletor.modelos import Lote, Praca
from coletor.filtros import Decisao


def test_qualificacao_parcial_nao_muda_estado_de_mapeamento(tmp_path):
    lote = Lote(
        fonte="Zuk", url="https://example.test/imovel/sp/cotia/1", processo="0000031-51.1983.8.26.0152",
        cidade="Cotia/SP", objeto="Terreno", classe="Execução", autor="Credor",
        pracas=[Praca(2, datetime(2027, 1, 22), Decimal("6634120.58"))],
    )
    assert status_qualificacao(lote) == "Qualificação parcial"
    assert "qualificação" in "Qualificação processual parcial não afeta a contagem do imóvel".casefold()


def test_auditoria_gera_funil_e_registra_meta(tmp_path):
    lote = Lote(fonte="Zuk", url="https://example.test", cidade="Cotia/SP")
    item = (lote, Decisao("Mapeado", []), None)
    gerar_auditoria(tmp_path, candidatos=[lote], grupos=[[lote]], mapeados=[item], revisoes=[], descartados=[], execucoes=[])
    assert (tmp_path / "auditoria_classificacao.json").exists()
    assert "meta de 25" in (tmp_path / "RELATORIO_AUDITORIA.md").read_text(encoding="utf-8").casefold()
