from datetime import datetime, timedelta
from decimal import Decimal
from pathlib import Path
from types import SimpleNamespace
import csv
import pymupdf
import pytest
from coletor.evidencias import agora, evidenciar_anuncio, revalidar, registrar
from coletor.filtros import avaliar
from coletor.http import ClienteHTTP, FonteBloqueada
from coletor.modelos import Lote, Praca
from coletor.documentos import extrair_pdf, analisar_edital
from coletor.fontes.tjsp import parse_esaj
from coletor.revisao import carregar, aplicar, COLUNAS
from coletor.atos import registrar_ato


def lot():
    return Lote(
        fonte="Teste",
        url="https://example.test/imovel/sp/cotia/1",
        codigo="123",
        cidade="Cotia/SP",
        natureza="Judicial",
        classe="Execução de título extrajudicial",
        processo="1094135-22.2016.8.26.0100",
        autor="Credor privado",
        objeto="Imóvel inteiro",
        matricula="1.234",
        cartorio="1º CRI Cotia",
        pracas=[Praca(2, agora() + timedelta(days=5), Decimal("2000000"))],
    )


def test_evidencia_atual_obrigatoria_e_cache_historico_nao_renova():
    l = lot()
    assert revalidar(l, avaliar(l)).status == "Revisar"
    evidenciar_anuncio(l, consultado_em=(agora() - timedelta(days=2)).isoformat())
    assert revalidar(l, avaliar(l)).status == "Revisar"
    evidenciar_anuncio(l)
    assert revalidar(l, avaliar(l)).status == "Elegível"
    l.pracas[0].minimo = Decimal("3000000")
    assert revalidar(l, avaliar(l)).status == "Revisar"


def test_horario_sao_paulo_mesmo_dia():
    l = lot()
    l.pracas[0].data = agora() + timedelta(minutes=5)
    evidenciar_anuncio(l)
    assert revalidar(l, avaliar(l)).status == "Elegível"
    l.pracas[0].data = agora() - timedelta(minutes=5)
    assert revalidar(l, avaliar(l)).status == "Descartado"


def test_placeholder_de_autor_nao_comprova_polo_ativo():
    l = lot()
    l.autor = "Não informado"
    evidenciar_anuncio(l)
    result = revalidar(l, avaliar(l))
    assert result.status == "Revisar"
    assert any("autor" in m for m in result.motivos)


def test_robots_404_nao_e_proibicao_e_403_continua_bloqueado(tmp_path, monkeypatch):
    monkeypatch.setattr("coletor.http.time.sleep", lambda x: None)

    class Session:
        headers = {}

        def __init__(self, status):
            self.status = status
            self.calls = []

        def get(self, url, timeout):
            self.calls.append(url)
            return SimpleNamespace(
                status_code=self.status if url.endswith("robots.txt") else 200,
                text="conteúdo",
                raise_for_status=lambda: None,
            )

    s = Session(404)
    c = ClienteHTTP(cache=tmp_path, session=s)
    assert c.get("https://example.test/lote")[0] == "conteúdo"
    s2 = Session(403)
    c2 = ClienteHTTP(cache=tmp_path / "deny", session=s2)
    with pytest.raises(FonteBloqueada):
        c2.get("https://denied.test/lote")
    assert len(s2.calls) == 1


def test_robots_500_nao_libera_acesso(tmp_path, monkeypatch):
    import requests

    monkeypatch.setattr("coletor.http.time.sleep", lambda x: None)

    class Session:
        headers = {}

        def get(self, url, timeout):
            assert url.endswith("robots.txt")

            def fail():
                raise requests.HTTPError("500")

            return SimpleNamespace(status_code=500, text="", raise_for_status=fail)

    with pytest.raises(requests.HTTPError):
        ClienteHTTP(cache=tmp_path, session=Session()).get("https://example.test/lote")


def test_esaj_capa_nao_confunde_autor_com_terceiro_e_senha_generica():
    html = """<span id="numeroProcesso">1094135-22.2016.8.26.0100</span>
    <span id="classeProcesso">Execução de título extrajudicial</span>
    <table id="tableTodasPartes"><tr><td class="tipoDeParticipacao">Exeqte</td>
    <td class="nomeParteEAdvogado">Banco privado<br/>Advogado: Nome</td></tr>
    <tr><td class="tipoDeParticipacao">Interesdo.</td><td class="nomeParteEAdvogado">Fazenda Pública</td></tr></table>
    <p>Digite a senha para visualizar autos em segredo de justiça</p>"""
    result = parse_esaj(
        html, lot().processo, "https://esaj.tjsp.jus.br/cpopg/search.do"
    )
    assert result["campos"]["classe"].startswith("Execução")
    assert len(result["partes"]) == 2
    assert result["partes"][0]["nome"] == "Banco privado"
    assert result["estado"].startswith("Parcial")
    assert not parse_esaj(html, "0000031-51.1983.8.26.0152", "https://example.test")[
        "campos"
    ]


def test_atos_no_mesmo_cnj_nao_afetam_outro_bem():
    l = lot()
    registrar_ato(
        l,
        texto="Fica suspenso o leilão da matrícula 9.999.",
        url="https://oficial.test/1",
        data="2026-12-14",
        tipo="Decisão",
    )
    assert not l.divergencia_critica
    registrar_ato(
        l,
        texto="Fica suspenso o leilão da matrícula 1.234 do 1º CRI Cotia.",
        url="https://oficial.test/2",
        data="2026-12-14",
        tipo="Decisão",
    )
    assert l.divergencia_critica
    assert l.evidencias[-1]["estado"] == "Conflitante"


def make_pdf(path, text):
    doc = pymupdf.open()
    page = doc.new_page()
    page.insert_textbox(pymupdf.Rect(40, 40, 550, 800), text, fontsize=10)
    doc.save(path)
    doc.close()


def test_pdf_digital_etapa_unica_com_calculo_e_pagina(tmp_path):
    text = """EDITAL DE ALIENAÇÃO POR INICIATIVA PARTICULAR.
    Por este Juízo processam-se os autos da Ação de Execução de Título Extrajudicial.
    Processo 1094135-22.2016.8.26.0100.
    DA ALIENAÇÃO POR INICIATIVA PARTICULAR: do dia 10/01/2027 às 00:00 ao dia
    20/02/2027 às 15:00, pelo preço mínimo correspondente a 50% da avaliação judicial.
    CONDIÇÕES DE VENDA: conforme edital.
    LOTE 1: Matriculado no CRI de Cotia sob o nº 1.234.
    VALOR DA AVALIAÇÃO DO BEM: R$ 4.000.000,00.
    """
    path = tmp_path / "edital.pdf"
    make_pdf(path, text)
    doc = extrair_pdf(path, ocr=False)
    l = lot()
    analisar_edital(l, doc, "https://official.test/edital.pdf")
    assert l.ultima_praca.minimo == Decimal("2000000.00")
    assert l.ultima_praca.data == datetime(2027, 2, 20, 15)
    assert l.matricula == "1.234"
    assert any(e.get("pagina") == 1 for e in l.evidencias)
    assert doc["sha256"] == extrair_pdf(path, ocr=False)["sha256"]


def test_pdf_multibens_preserva_associacao_para_revisao(tmp_path):
    path = tmp_path / "varios.pdf"
    make_pdf(path, "LOTE 1: imóvel A. LOTE 2: imóvel B. R$ 9.000.000,00.")
    l = lot()
    analisar_edital(l, extrair_pdf(path, ocr=False), "https://example.test/edital.pdf")
    assert l.ultima_praca.minimo == 2000000
    assert any("vários lotes" in p for p in l.pendencias)


def test_pdf_escaneado_ocr_real(tmp_path):
    tessdata = Path(__file__).parents[1] / ".tools" / "tessdata"
    if not (tessdata / "por.traineddata").exists():
        pytest.skip("Idiomas OCR opcionais não instalados")
    original = pymupdf.open()
    page = original.new_page()
    page.insert_text(
        (50, 100), "EDITAL DE LEILAO - VALOR MINIMO R$ 2.000.000,00", fontsize=16
    )
    pix = page.get_pixmap(matrix=pymupdf.Matrix(2, 2))
    scanned = pymupdf.open()
    p = scanned.new_page()
    p.insert_image(p.rect, pixmap=pix)
    target = tmp_path / "scan.pdf"
    scanned.save(target)
    scanned.close()
    original.close()
    result = extrair_pdf(target, tessdata=str(tessdata))
    assert result["paginas"][0]["metodo"] == "OCR"
    assert "2.000.000" in result["paginas"][0]["texto"]


def test_revisao_auditavel_resolve_so_campo_indicado(tmp_path):
    path = tmp_path / "rev.csv"
    carregar(path)
    row = {k: "" for k in COLUNAS}
    row.update(
        processo=lot().processo,
        url_bem=lot().url,
        campo="objeto",
        valor="Fração ideal de 50%",
        estado="Identificado",
        fonte="Edital",
        url_fonte="https://oficial.test/edital.pdf",
        conferido_em=agora().isoformat(),
        responsavel="Revisor teste",
        acao="resolver",
        justificativa="Objeto conferido no edital",
    )
    with path.open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=COLUNAS)
        w.writeheader()
        w.writerow(row)
    l = lot()
    l.divergencia_critica = True
    l.qualificacao["campos_conflitantes"] = ["objeto", "data_ultima"]
    registrar(l, "objeto", "Imóvel inteiro", estado="Conflitante")
    aplicar(l, carregar(path))
    assert l.objeto == "Fração ideal de 50%"
    assert l.divergencia_critica  # Date conflict remains unresolved.
    assert l.evidencias[0]["estado"] == "Superado por revisão"
    assert l.evidencias[-1]["responsavel"] == "Revisor teste"


def test_revisao_sem_fonte_rejeitada(tmp_path):
    path = tmp_path / "rev.csv"
    with path.open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=COLUNAS)
        w.writeheader()
        w.writerow(dict(processo=lot().processo, campo="classe", valor="Execução"))
    with pytest.raises(ValueError):
        carregar(path)


def test_resultado_ocr_nao_descarta_bem_por_preco_sem_conferencia(tmp_path):
    l = lot()
    original = l.ultima_praca.minimo
    doc = {
        "arquivo": str(tmp_path / "scan.pdf"),
        "paginas": [
            {
                "pagina": 1,
                "metodo": "OCR",
                "texto": "LOTE 1: mínimo R$ 100.000,00",
                "erro": "",
            }
        ],
    }
    analisar_edital(l, doc, "https://oficial.test/scan.pdf")
    assert l.ultima_praca.minimo == original
    assert l.evidencias[0]["estado"] == "Pendente"
    assert any("OCR" in p for p in l.pendencias)


def test_matricula_em_dois_canais_preserva_provas_e_normaliza_cri():
    from coletor.dedupe import deduplicar, consolidar

    a = lot()
    b = lot()
    a.cartorio = "1º CRI de Cotia"
    b.cartorio = "1º Registro de Imóveis de Cotia"
    b.url = "https://outra.test/123"
    b.fonte = "Outra"
    registrar(a, "matricula", a.matricula)
    registrar(b, "matricula", b.matricula)
    groups, uncertain = deduplicar([a, b])
    assert len(groups) == 1 and not uncertain
    merged = consolidar(groups[0])
    assert len(merged.evidencias) == 2
    assert len(merged.qualificacao["urls_associadas"]) == 2
