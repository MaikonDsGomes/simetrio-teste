import csv
from datetime import datetime, timedelta
from types import SimpleNamespace
from zoneinfo import ZoneInfo

from openpyxl import load_workbook

from coletor.fontes.entrada import COLUNAS
from coletor.fontes.djen import DJENEditais
from coletor.filtros import avaliar
from coletor.http import FonteBloqueada
from coletor.main import _enriquecer, main
from coletor.modelos import Lote


def test_falha_de_fonte_preserva_entrada_e_enriquecimento(tmp_path, monkeypatch):
    from coletor.fontes import FONTES
    from coletor.http import ClienteHTTP

    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(
        ClienteHTTP, "get", lambda self, url: ("<html>captura</html>", "local.html")
    )
    monkeypatch.setattr(FONTES["mega"], "listar", lambda self: falhar())

    def falhar():
        raise FonteBloqueada("HTTP 403 de teste")

    def publicar(self, url):
        assert "numeroProcesso=10941352220168260100" in url
        return {
            "items": [
                {
                    "numero_processo": "10941352220168260100",
                    "siglaTribunal": "TJSP",
                    "ativo": True,
                    "nomeClasse": "Execução de Título Extrajudicial",
                    "hash": "abc123",
                    "data_disponibilizacao": "2026-12-14",
                }
            ]
        }

    monkeypatch.setattr(ClienteHTTP, "get_json_api", publicar)
    hoje = datetime.now(ZoneInfo("America/Sao_Paulo")).date()
    with open("entrada.csv", "w", newline="", encoding="utf-8") as arquivo:
        writer = csv.DictWriter(arquivo, fieldnames=COLUNAS)
        writer.writeheader()
        writer.writerow(
            dict(
                fonte="Leiloeiro",
                url="https://leiloeiro.example/imovel",
                codigo="1",
                imovel="Imóvel A",
                cidade="Cotia/SP",
                objeto="Imóvel inteiro",
                natureza="Judicial",
                processo="1094135-22.2016.8.26.0100",
                autor="Credor privado",
                minimo_ultima="2000000",
                data_ultima=hoje + timedelta(days=30),
                coletado_em=hoje,
                evidencia="https://leiloeiro.example/edital",
            )
        )
    assert (
        main(
            [
                "--sem-fonte",
                "zuk",
                "--sem-fonte",
                "grupolance",
                "--sem-fonte",
                "leje",
                "--sem-fonte",
                "d1lance",
                "--entrada",
                "entrada.csv",
                "--djen",
            ]
        )
        == 0
    )
    planilha = load_workbook("mapeamento.xlsx")
    assert planilha["Revisar"]["C2"].value == "1"
    assert "abc123/certidao" in planilha["Revisar"]["AA2"].value
    dados = list(planilha["Execução"].values)
    assert [(row[0], row[9]) for row in dados[1:]] == [
        ("Grupo Lance", "Desativada"),
        ("Mega", "Falha"),
        ("Zuk", "Desativada"),
        ("PublicJud", "Falha"),
        ("LEJE", "Desativada"),
        ("D1Lance", "Desativada"),
        ("Importação CSV", "Concluída"),
        ("PDF", "Concluída sem resultados"),
        ("DJEN", "Concluída"),
    ]


def test_edital_com_indicios_nao_vira_lote_elegivel():
    dia = (datetime.now(ZoneInfo("America/Sao_Paulo")) + timedelta(days=30)).strftime(
        "%d/%m/%Y"
    )
    edital = {
        "hash": "ab123",
        "ativo": True,
        "siglaTribunal": "TJSP",
        "tipoComunicacao": "Edital",
        "texto": f"<p>Leilão de imóvel. Avaliação R$ 3.000.000,00. Praça em {dia}.</p>",
        "numeroprocessocommascara": "1094135-22.2016.8.26.0100",
        "nomeClasse": "Execução de Título Extrajudicial",
    }

    class HTTP:
        def get_json_api(self, url):
            return {"items": [edital, {**edital, "ativo": False, "hash": "ab124"}]}

    fonte = DJENEditais(HTTP())
    urls = fonte.listar()
    assert len(urls) == 1
    lote = fonte.extrair(urls[0])
    assert lote.ultima_praca is None
    assert avaliar(lote).status == "Revisar"


def test_edital_403_fica_registrado_sem_interromper_enriquecimento():
    url = "https://cdn1.megaleiloes.com.br/batches/1/edital.pdf"

    class HTTP:
        def download(self, _url):
            raise FonteBloqueada(
                "HTTP 403; coleta interrompida para cdn1.megaleiloes.com.br"
            )

    lot = Lote(
        fonte="Mega",
        url="https://www.megaleiloes.com.br/imoveis/casas/sp/cotia/casa-j123",
        processo="",
        documentos=[{"url": url, "tipo": "Edital"}],
    )
    counters = {"PDF": 0, "PDF erros": 0, "DJEN": 0, "DJEN erros": 0, "TJSP": 0, "TJSP erros": 0}
    _enriquecer(
        lot,
        HTTP(),
        SimpleNamespace(sem_pdf=False, pdf_max=10, sem_ocr=True, tessdata=None),
        {},
        counters,
        [],
    )
    assert lot.documentos[0]["status"] == "Bloqueado HTTP 403"
    assert "Dados da página pública preservados" in lot.pendencias[0]
    assert any(e["campo"] == "status_documento_edital" for e in lot.evidencias)
    assert counters["PDF erros"] == 1
