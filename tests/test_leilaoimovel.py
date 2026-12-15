from copy import deepcopy
from datetime import datetime
from decimal import Decimal
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

import pytest
from openpyxl import load_workbook

from coletor.dedupe import consolidar, deduplicar
from coletor.filtros import avaliar
from coletor.fontes.leilaoimovel import LeilaoImovel
from coletor.http import ClienteHTTP, FonteBloqueada

URL = "https://www.leilaoimovel.com.br/imovel/sp/sao-jose-dos-campos/residencial-casa-562-m-jardim-esplanada-sao-jose-dos-campos-sp-imovel-3183427"
HTML = (Path(__file__).parent / "fixtures/leilaoimovel_detalhe.html").read_text(
    encoding="utf8"
)


def test_detalhe_real_isola_painel_e_preserva_documentos_e_processos():
    lot = LeilaoImovel.parse(HTML, URL)
    assert lot.codigo == "3183427" and lot.natureza == "Judicial"
    assert lot.cidade == "São José Dos Campos / SP"
    assert lot.ultima_praca.numero == 2
    assert lot.ultima_praca.minimo == Decimal("3240597.07")
    assert lot.ultima_praca.data == datetime(2027, 3, 8, 15)
    assert len(lot.pracas) == 2  # Não duplica painel móvel ou inclui cards externos.
    assert lot.matricula == "50.632"
    assert (
        lot.cartorio
        == "1º CARTÓRIO DE REGISTRO DE IMÓVEIS da Comarca de SÃO JOSÉ DOS CAMPOS/SP"
    )
    assert len(lot.documentos) == 2 and len(lot.pdfs) == 1
    assert lot.qualificacao["leiloeiro_original"] == "Mega Leilões"
    assert {r["numero"] for r in lot.qualificacao["processos_citados"]} == {
        "92.0401800-3",
        "0049250-71.2010.8.26.0577",
    }
    assert not lot.processo and not lot.classe and not lot.autor
    assert avaliar(lot).status == "Revisar"
    assert "Execução Fiscal" not in lot.objeto
    assert "Execução Fiscal" in lot.qualificacao["descricao_anuncio"]


def test_ultima_incompleta_nao_recua_para_primeira_e_preco_nao_vem_da_avaliacao():
    html = HTML.replace("R$ 3.240.597,07", "Não informado")
    lot = LeilaoImovel.parse(html, URL)
    assert lot.ultima_praca.numero == 2 and lot.ultima_praca.minimo is None
    assert avaliar(lot).status == "Revisar"
    lot = LeilaoImovel.parse(HTML.replace("R$ 3.240.597,07", "R$ 1.439.098,73"), URL)
    assert avaliar(lot).status == "Descartado"


def test_multiplos_cnjs_e_multiplas_matriculas_nao_fundem_bens():
    html = HTML.replace("Formas Pagamento:", "")
    html = html.replace(
        '</div>\n</div>\n<div class="imovel-prices',
        ' Outra matrícula nº 88.999. Processo nº 1094135-22.2016.8.26.0100.</div>\n</div>\n<div class="imovel-prices',
    )
    lot = LeilaoImovel.parse(html, URL)
    assert not lot.processo and not lot.matricula and not lot.cartorio
    assert lot.divergencia_critica


def test_cnj_unico_em_historico_de_onus_nao_e_principal():
    html = HTML.replace("92.0401800-3", "referência antiga sem número")
    lot = LeilaoImovel.parse(html, URL)
    assert not lot.processo


def test_campo_processo_explicito_e_validacao_dos_criterios():
    html = HTML.replace(
        '<div class="more">',
        '<div class="more"><div><b>Processo:</b>1094135-22.2016.8.26.0100</div>',
    )
    lot = LeilaoImovel.parse(html, URL)
    assert lot.processo == "1094135-22.2016.8.26.0100"
    assert avaliar(lot).status == "Revisar"  # Classe não foi inferida do histórico.
    lot.classe = "Execução Fiscal"
    assert avaliar(lot).status == "Descartado"


def test_dedupe_com_mega_preserva_fontes_e_nao_usa_cnj_sozinho():
    lot = LeilaoImovel.parse(HTML, URL)
    mega = deepcopy(lot)
    mega.fonte, mega.url, mega.codigo = (
        "Mega",
        "https://www.megaleiloes.com.br/casa-j132499",
        "J132499",
    )
    groups, uncertain = deduplicar([lot, mega])
    assert len(groups) == 1 and not uncertain
    merged = consolidar(groups[0])
    assert set(merged.qualificacao["urls_associadas"]) == {URL, mega.url}
    assert len(merged.pracas) == 2
    mega.matricula = "99.999"
    mega.processo = lot.processo = "1094135-22.2016.8.26.0100"
    groups, _ = deduplicar([lot, mega])
    assert len(groups) == 2


@pytest.mark.parametrize(
    "url",
    [
        "https://evil.test/leilao-de-imoveis/sp",
        "http://www.leilaoimovel.com.br/leilao-de-imoveis/sp",
        "https://user@www.leilaoimovel.com.br/leilao-de-imoveis/sp",
        "https://www.leilaoimovel.com.br/leilao-de-imoveis/rj",
    ],
)
def test_busca_rejeita_destinos_fora_do_escopo(url):
    with pytest.raises(ValueError):
        LeilaoImovel.preparar_busca(url)


def test_paginacao_publicada_preserva_filtros_e_detecta_repeticao(tmp_path):
    http = ClienteHTTP(cache=tmp_path)
    source = LeilaoImovel(
        http, paginas=4, url_busca=LeilaoImovel.LISTING + "&preco_max=3000000&venda=4"
    )
    calls = []

    def get(url):
        calls.append(url)
        return (
            f'<div id="placesWrapper"><div class="place-box"><a href="{URL}">Imóvel</a></div></div><div id="pagination"><a href="?pag=2">&gt;</a></div>',
            "",
        )

    source._get = get
    assert source.listar() == [URL]
    assert len(calls) == 2 and source.parada == "Catálogo vazio ou repetido"
    query = parse_qs(urlsplit(calls[1]).query)
    assert query["venda"] == ["3"] and query["estado"] == ["35"]
    assert query["preco_min"] == ["2000000"] and "preco_max" not in query


def test_limites_zero_e_falha_parcial_preservam_resultados(tmp_path):
    source = LeilaoImovel(ClienteHTTP(cache=tmp_path), limite=0)
    source._get = lambda url: pytest.fail("Não deveria acessar a rede")
    assert source.listar() == []
    source.limite = 20

    def get(url):
        if "pag=2" in url:
            raise FonteBloqueada("HTTP 403")
        return (
            f'<div id="placesWrapper"><div class="place-box"><a href="{URL}">Casa</a></div></div><div id="pagination"><a href="?pag=2">&gt;</a></div>',
            "",
        )

    source._get = get
    assert source.listar() == [URL] and source.avisos


def test_cache_historico_preserva_data_e_offline_nao_abre_navegador(tmp_path):
    import hashlib
    import os

    from coletor.evidencias import agora

    cached = (
        tmp_path
        / agora().strftime("%Y-%m-%d")
        / ("browser-" + hashlib.sha256(URL.encode()).hexdigest() + ".html")
    )
    cached.parent.mkdir()
    cached.write_text(HTML, encoding="utf8")
    old = datetime(2026, 12, 1, 12).timestamp()
    os.utime(cached, (old, old))
    source = LeilaoImovel(ClienteHTTP(cache=tmp_path, offline=True), navegador=True)
    lot = source.extrair(URL)
    assert source.browser is None and lot.coletado_em == datetime(2026, 12, 1, 12)
    assert all(e["consultado_em"].startswith("2026-12-01") for e in lot.evidencias)


def test_cli_exporta_dossies_sem_promover_anuncio_e_config_aceita_fonte(
    tmp_path, monkeypatch
):
    from coletor.main import main
    from coletor.pipeline import Configuracao

    assert Configuracao(fontes=["leilaoimovel"]).fontes == ["leilaoimovel"]
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(LeilaoImovel, "listar", lambda self: [URL])
    monkeypatch.setattr(
        LeilaoImovel, "extrair", lambda self, url: LeilaoImovel.parse(HTML, url)
    )
    assert (
        main(
            [
                "--fonte",
                "leilaoimovel",
                "--sem-pdf",
                "--sem-checklist-pdf",
                "--saida",
                "piloto.xlsx",
            ]
        )
        == 0
    )
    book = load_workbook("piloto.xlsx")
    assert book["Revisar"].max_row == 2
    assert all(
        row[2] is None
        for row in book["Mapeamento"].iter_rows(min_row=2, values_only=True)
    )
    assert (tmp_path / "piloto/evidencias.json").exists()


def test_html_de_bloqueio_nao_e_catalogo_vazio():
    with pytest.raises(FonteBloqueada):
        LeilaoImovel.parse("<h1>Just a moment...</h1>", URL)


def test_piloto_compara_identidade_extraida_por_adaptadores_distintos():
    from dataclasses import asdict

    from coletor.fontes.mega import Mega
    from scripts.piloto_leilaoimovel import comparar

    public = LeilaoImovel.parse(HTML, URL)
    mega = Mega.parse(
        """<h1>Casa em São José dos Campos - SP</h1>
        <div class="tab-pane" id="tab-description"><div class="content">
        MATRÍCULA Nº 50.632 DO 1º CARTÓRIO DE REGISTRO DE IMÓVEIS DA COMARCA DE
        SÃO JOSÉ DOS CAMPOS/SP. Consta penhora na execução 0049250-71.2010.8.26.0577.
        </div></div>""",
        "https://www.megaleiloes.com.br/imoveis/casa-j132499",
    )
    result = comparar([asdict(public)], [asdict(mega)])
    assert result["duplicados_confirmados"] == 1
    public.cartorio = ""
    public.processo = mega.processo = "1094135-22.2016.8.26.0100"
    result = comparar([asdict(public)], [asdict(mega)])
    assert result["duplicados_confirmados"] == 0 and result["identidade_pendente"] == 1


def test_cnj_principal_explicito_invalido_nao_e_substituido_por_referencia():
    html = HTML.replace(
        '<div class="more">',
        '<div class="more"><div><b>Processo:</b>1094135-00.2016.8.26.0100</div>',
    )
    assert not LeilaoImovel.parse(html, URL).processo


def test_piloto_bloqueado_entrega_relatorio_e_retorna_parcial(tmp_path, monkeypatch):
    import json

    from scripts.piloto_leilaoimovel import main

    def blocked(self):
        raise FonteBloqueada("Navegador HTTP 403: robots.txt")

    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(LeilaoImovel, "listar", blocked)
    assert main(["--saida", "piloto"]) == 2
    summary = json.loads((tmp_path / "piloto/piloto.json").read_text(encoding="utf8"))
    assert summary["lidos"] == 0 and summary["ganho_elegiveis_novos"] is None
    assert summary["execucoes"][0]["Situação"] == "Falha"
