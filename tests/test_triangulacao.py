from datetime import timedelta
from decimal import Decimal

from openpyxl import load_workbook

from coletor.evidencias import agora
from coletor.fontes.djen import publicacao
from coletor.modelos import Lote
from coletor.triangulacao import cruzar_editais


CNJ = "1094135-22.2016.8.26.0100"
LOTE = "https://www.megaleiloes.com.br/imoveis/casas/sp/cotia/casa-j12345"


def ato():
    data1 = (agora() + timedelta(days=10)).strftime("%d/%m/%Y")
    data2 = (agora() + timedelta(days=20)).strftime("%d/%m/%Y")
    return {
        "hash": "abcd",
        "ativo": True,
        "siglaTribunal": "TJSP",
        "tipoComunicacao": "Edital",
        "numeroprocessocommascara": CNJ,
        "nomeClasse": "Execução de Título Extrajudicial",
        "data_disponibilizacao": agora().date().isoformat(),
        "texto": (
            f'<p>Edital de Praça Judicial publicado pelo juízo. <a href="{LOTE}">Oficial</a>. '
            f"Processo {CNJ}. Objeto ofertado: imóvel inteiro. Município de Cotia/SP. "
            "Matriculado no 1º CRI de Cotia sob o nº 1234. "
            f"1ª Praça: {data1} às 13h00 - Lance mínimo: R$ 4.000.000,00. "
            f"2ª Praça: {data2} às 13h00 - Lance mínimo: R$ 2.100.000,00.</p>"
        ),
    }


def test_edital_do_mesmo_processo_nao_preenche_outro_imovel():
    lote = Lote(
        "Mega / Apify", LOTE.replace("j12345", "j67890"), codigo="J67890", processo=CNJ
    )
    cruzar_editais(lote, [publicacao(ato())])
    assert lote.ultima_praca is None
    assert lote.evidencias == []


def test_edital_recupera_cnj_e_minimo_antes_de_exportar(tmp_path, monkeypatch):
    import coletor.main as cli
    from coletor.fontes.tjsp import TJSP

    class Mega:
        nome = "Mega / Apify"

        def __init__(self, *args, **kwargs):
            pass

        def listar(self):
            return [LOTE]

        def extrair(self, url):
            return Lote(self.nome, url, codigo="J12345", imovel="Casa em Cotia")

    consultas = []

    def buscar_djen(self, url):
        if "pagina=1" in url:
            return {"items": []}
        assert "texto=J12345" in url or "numeroProcesso=10941352220168260100" in url
        return {"items": [ato()]}

    def consultar(self, cnj):
        consultas.append(cnj)
        assert cnj == CNJ
        resposta = {
            "url": "https://esaj.tjsp.jus.br/cpopg/search.do",
            "estado": "Parcial",
            "consultado_em": agora().isoformat(),
            "campos": {"classe": "Execução de Título Extrajudicial"},
            "partes": [{"nome": "Credor privado de teste", "papel": "Exequente"}],
            "movimentos": [],
        }
        self.resultados[cnj] = resposta
        return resposta

    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(cli, "FONTES", {"mega": Mega})
    monkeypatch.setattr(cli.ClienteHTTP, "get_json_api", buscar_djen)
    monkeypatch.setattr(TJSP, "consultar", consultar)
    assert cli.main(["--triangular", "--sem-checklist-pdf"]) == 0
    assert consultas == [CNJ]
    wb = load_workbook("mapeamento.xlsx", read_only=True, data_only=True)
    row = next(
        row
        for row in wb["Revisar"].values
        if row[3] == LOTE
    )
    assert row[12] == Decimal("2100000")
    assert row[14] == CNJ
    assert row[18] == "Credor privado de teste"
    assert any(
        "abcd/certidao" in str(cell)
        for values in wb["Evidências"].values
        for cell in values
    )
