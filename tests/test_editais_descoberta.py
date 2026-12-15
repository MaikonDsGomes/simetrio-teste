from datetime import timedelta
from decimal import Decimal
from coletor.fontes.publicjud import PublicJud
from coletor.evidencias import agora
from coletor.prioridade import ordem, proxima_consulta
from coletor.modelos import Praca
from coletor.descoberta import anuncios
from coletor.fontes.djen import DJENEditais
from coletor.documentos import analisar_edital_texto
from test_qualificacao_pipeline import lot


def test_publicjud_processa_texto_e_preserva_anexo_sem_login():
    html = """<table><tr><th>Cidade/UF</th><td>COTIA/SP</td></tr>
    <tr><th>Justiça</th><td>TJSP</td></tr><tr><th>Situação</th><td>Publicado</td></tr>
    <tr><th>Anexo</th><td><a href="/files/edital.pdf">Edital</a></td></tr>
    <tr><th>Conteúdo</th><td>AÇÃO: Cumprimento de sentença PROCESSO Nº: 1094135-22.2016.8.26.0100
    EXEQUENTE(S)/AUTOR(ES): Credor privado EXECUTADO(S)/RÉU(S): Devedor TERCEIRO(S): Outro.
    LOTE 1 DESCRIÇÃO DO(S) BEM(NS): Terreno em Cotia. MATRÍCULA: 123.
    1ª praça encerra em 20/01/2027 às 15:00, lance mínimo de R$ 2.500.000,00.
    </td></tr></table>"""
    record = PublicJud.parse(html, "https://www.publicjud.com.br/edital/1")
    assert record.processo == "1094135-22.2016.8.26.0100"
    assert record.autor == "Credor privado"
    assert record.natureza == "Judicial"
    assert record.ultima_praca.minimo == Decimal("2500000")
    assert record.pdfs == ["https://www.publicjud.com.br/files/edital.pdf"]


def test_prioridade_busca_mais_proximo_da_aprovacao_e_indica_documento():
    ready = lot()
    incomplete = lot()
    incomplete.processo = ""
    below = lot()
    below.pracas = [Praca(2, agora() + timedelta(days=5), Decimal("100000"))]
    assert ordem(ready) < ordem(incomplete) < ordem(below)
    ready.documentos = [{"tipo": "Edital", "url": "https://example.test/edital.pdf"}]
    assert (
        proxima_consulta(ready, "Valor mínimo não extraído")
        == ready.documentos[0]["url"]
    )


def test_descoberta_nao_segue_homepage_ou_dominio_imitador():
    class HTTP:
        def get(self, url):
            raise AssertionError(
                "Não deveria consultar links genéricos ou outro domínio"
            )

    assert anuncios(
        [
            {
                "url": "https://example.test/edital",
                "links": [
                    "https://www.megaleiloes.com.br/",
                    "https://megaleiloes.com.br.evil.test/imovel-j123",
                ],
            }
        ],
        [],
        HTTP(),
    ) == ([], [])


def test_descoberta_recupera_lote_especifico_e_preserva_edital_de_origem(monkeypatch):
    from coletor.fontes.mega import Mega

    url = "https://www.megaleiloes.com.br/imoveis/casas/sp/cotia/casa-j123"
    calls = []

    def extrair(self, link):
        calls.append(link)
        record = lot()
        record.url = link
        return record

    monkeypatch.setattr(Mega, "extrair", extrair)
    publication = {"url": "https://example.test/edital", "links": [url, url]}
    found, errors = anuncios([publication], [], object())
    assert calls == [url]
    assert not errors
    assert found[0].qualificacao["edital_de_origem"] == publication["url"]
    assert found[0].canal_coleta == "Anúncios via editais"


def test_djen_descobre_edital_sem_valor_literal_para_triangular():
    class HTTP:
        def get_json_api(self, url):
            return {
                "items": [
                    {
                        "hash": "ABC123",
                        "ativo": True,
                        "siglaTribunal": "TJSP",
                        "tipoComunicacao": "Edital",
                        "texto": "Leilão de imóvel, matrícula 123, mínimo de 60% da avaliação, encerra em "
                        + (agora() + timedelta(days=30)).strftime("%d/%m/%Y"),
                    }
                ]
            }

    found = DJENEditais(HTTP()).listar()
    assert found == [
        "https://comunicaapi.pje.jus.br/api/v1/comunicacao/ABC123/certidao"
    ]


def test_cabecalho_de_edital_identifica_fase_e_objeto_sem_inferir_preco():
    record = lot()
    record.objeto = record.classe = ""
    record.pracas = []
    text = (
        "Classe/Assunto: Cumprimento de Sentença. BEM: DIREITOS SOBRE O APARTAMENTO 52, "
        "no Município de Barueri/SP. Matrícula nº 128.431 do CRI de Barueri/SP. "
        "1ª Praça começa em 14/12/2026 às 15:00, e termina em 17/12/2026 às 15:00; "
        "2ª Praça começa em 17/12/2026 às 15:01, e termina em 26/01/2027 às 15:00. "
        "O valor de avaliação será atualizado à época das praças."
    )
    analisar_edital_texto(
        record, text, "https://example.test/edital", fonte="PublicJud"
    )
    assert record.classe == "Cumprimento de Sentença"
    assert record.objeto.startswith("DIREITOS SOBRE O APARTAMENTO 52")
    assert record.ultima_praca.numero == 2
    assert record.ultima_praca.minimo is None
