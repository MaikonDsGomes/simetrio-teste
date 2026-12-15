from pathlib import Path
from decimal import Decimal
import shutil
from coletor.documentos import extrair_pdf, analisar_edital
from coletor.fontes.tjsp import parse_esaj
from coletor.modelos import Lote

ROOT = Path(__file__).parent / "fixtures"


def test_edital_publico_real_etapa_unica(tmp_path):
    path = tmp_path / "edital.pdf"
    shutil.copyfile(ROOT / "grupo_lance_28113.pdf", path)
    lot = Lote(
        fonte="Grupo Lance",
        url="https://www.grupolance.com.br/28113",
        processo="1015798-24.2023.8.26.0019",
    )
    doc = extrair_pdf(path, ocr=False)
    analisar_edital(lot, doc, "https://cdn.grupolance.com.br/edital.pdf")
    assert lot.ultima_praca.minimo == Decimal("1170000")
    assert lot.matricula == "25.326"
    assert "Itatiba" in lot.cartorio
    assert lot.ultima_praca.data.isoformat() == "2026-12-17T15:00:00"
    assert lot.qualificacao["calculo_minimo"].startswith("2340000.00")


def test_capa_publica_real():
    result = parse_esaj(
        (ROOT / "esaj_capa.html").read_text(encoding="utf-8"),
        "0000031-51.1983.8.26.0152",
        "https://esaj.tjsp.jus.br/cpopg/search.do",
    )
    assert result["campos"]["classe"] == "Execução de Título Extrajudicial"
    assert result["campos"]["vara"] == "2ª Vara Cível"
    assert any(p["nome"] == "Espólio de Rubens Leme" for p in result["partes"])
