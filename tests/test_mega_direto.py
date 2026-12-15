from decimal import Decimal
from urllib.parse import parse_qs, urlsplit
from coletor.fontes.mega import Mega


def anuncio(terceira="R$ 7.445.867,27"):
    return f"""<div>Judicial</div><h1>Direitos sobre Imóvel Industrial - Itapecerica da Serra - SP</h1>
    <h5>Localização</h5><p>Avenida Dona Anila, 333, Olaria, Itapecerica da Serra, SP</p>
    <h5>Processo</h5><a>1002406-51.2020.8.26.0268 ()</a>
    <h5>Vara</h5><p>2ª Vara Regional</p><h5>Autor</h5><p>Empresa A</p><h5>Réu</h5><p>Empresa B</p>
    <h5>Último Lance</h5><p>Faça sua oferta!</p><h5>Incremento</h5><p>R$ 65.000,00</p>
    <div>Aberto para lances</div>
    <div>1ª Praça: 13/11/2026 às 14:00</div><p>R$ 9.307.334,09</p>
    <div>2ª Praça: 30/11/2026 às 14:00</div><p>R$ 8.376.600,69</p>
    <div>3ª Praça: 15/12/2026 às 14:00</div><p>{terceira}</p>
    <h5>Valor de Avaliação</h5><p>R$ 9.307.334,09</p>
    <a href='/documentos/edital.pdf'>Edital</a>"""


def test_anuncio_tres_pracas_campos_e_cnj_sem_confundir_avaliacao():
    lot = Mega.parse(
        anuncio(),
        "https://www.megaleiloes.com.br/imoveis/galpoes/sp/itapecerica/imovel-j129939",
    )
    assert lot.codigo == "J129939" or lot.codigo == "j129939"
    assert lot.processo == "1002406-51.2020.8.26.0268"
    assert lot.cidade == "Itapecerica da Serra/SP"
    assert lot.autor == "Empresa A"
    assert lot.reu == "Empresa B"
    assert lot.ultima_praca.numero == 3
    assert lot.ultima_praca.minimo == Decimal("7445867.27")
    assert lot.ultima_praca.data.isoformat() == "2026-12-15T14:00:00"
    assert "incremento" in lot.qualificacao["anuncio_padronizado"]
    assert lot.pdfs == ["https://www.megaleiloes.com.br/documentos/edital.pdf"]


def test_terceira_sem_preco_nao_herda_segunda_ou_avaliacao():
    lot = Mega.parse(
        anuncio("Mínimo a confirmar"),
        "https://www.megaleiloes.com.br/imoveis/x-j129939",
    )
    assert lot.ultima_praca.numero == 3
    assert lot.ultima_praca.minimo is None


def test_painel_do_lote_nao_importa_precos_dos_lotes_relacionados():
    html = """<h1>Imóvel industrial</h1><div class="summary-info">
    <div class="instance">1ª Praça: 04/02/2027 às 15:30 R$ 32.019.296,21</div>
    <div class="instance">2ª Praça: 25/02/2027 às 15:30 R$ 16.009.648,10</div></div>
    <div class="card-instance"><div class="instance">1ª Praça: 04/02/2027 às 15:30 R$ 10.475.268,41</div>
    <div class="instance">2ª Praça: 25/02/2027 às 15:30 R$ 5.237.634,20</div></div>"""
    lot = Mega.parse(html, "https://www.megaleiloes.com.br/imoveis/x-j131639")
    assert len(lot.pracas) == 2
    assert lot.ultima_praca.minimo == Decimal("16009648.10")
    assert not lot.divergencia_critica


def test_painel_com_data_e_minimo_em_etapa_unica():
    html = """<h1>Imóvel rural</h1><div class="summary-info">Incremento R$ 60.000,00
    Aberto para lances Início: 30/11/2026 às 15:00 Data: 01/02/2027 às 15:01 R$ 6.186.190,82</div>"""
    lot = Mega.parse(html, "https://www.megaleiloes.com.br/imoveis/x-j131208")
    assert lot.praca_unica
    assert lot.ultima_praca.minimo == Decimal("6186190.82")
    assert lot.ultima_praca.data.isoformat() == "2027-02-01T15:01:00"


def test_descricao_publica_da_pagina_preserva_matricula_e_cnj_relacionado():
    html = """<h1>Casa em São José dos Campos - SP</h1>
    <h5>Localização</h5><p>Rua A, 10, São José dos Campos, SP</p>
    <h5>Processo</h5><a>0092631-18.2004.8.26.0100</a>
    <div class="tab-pane" id="tab-description"><div class="content">
    MATRÍCULA Nº 50.632 DO 1º CARTÓRIO DE REGISTRO DE IMÓVEIS DA COMARCA DE
    SÃO JOSÉ DOS CAMPOS/SP. Consta penhora na execução 0049250-71.2010.8.26.0577.
    </div></div>"""
    lot = Mega.parse(html, "https://www.megaleiloes.com.br/imoveis/casas/sp/sao-jose/casa-j132499")
    assert lot.processo == "0092631-18.2004.8.26.0100"
    assert lot.matricula == "50.632"
    assert lot.cartorio.casefold() == "1º cartório de registro de imóveis da comarca de são josé dos campos/sp"
    assert "0049250-71.2010.8.26.0577" in lot.qualificacao["processos_referenciados_na_descricao"]
    assert "MATRÍCULA" in lot.objeto
    assert any(e["campo"] == "descricao_publica" for e in lot.evidencias)


def test_filtro_remove_teto_e_fixa_minimo_preservando_tipos():
    url = Mega.preparar_busca(
        "https://www.megaleiloes.com.br/sp?valor_min=2450000&valor_max=50000000&tipo%5B0%5D=1"
    )
    query = parse_qs(urlsplit(url).query)
    assert query["valor_min"] == ["2000000"]
    assert "valor_max" not in query
    assert query["tipo[0]"] == ["1"]


def test_paginacao_segue_link_publicado_e_preserva_filtro():
    class HTTP:
        def __init__(self):
            self.urls = []

        def get(self, url):
            self.urls.append(url)
            number = len(self.urls)
            html = f'<a href="/imoveis/casas/sp/cotia/casa-j{number}">Lote</a>'
            if number == 1:
                html += '<a rel="next" href="?pagina=2">Próxima</a>'
            return html, ""

    http = HTTP()
    found = Mega(http).listar()
    assert len(found) == 2
    assert parse_qs(urlsplit(http.urls[1]).query)["valor_min"] == ["2000000"]
    assert "tipo[0]" in parse_qs(urlsplit(http.urls[1]).query)
