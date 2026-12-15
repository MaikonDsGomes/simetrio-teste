from datetime import timedelta
from decimal import Decimal
from coletor.evidencias import agora
from coletor.modelos import Lote, Praca
from coletor.main import main
from coletor.validar_saida import validar


def test_pipeline_completo_qualifica_sem_exigir_autos_restritos(tmp_path, monkeypatch):
    import coletor.main as cli

    class Good:
        nome = "Fonte pública de teste"

        def __init__(self, *a, **k):
            self.avisos = ["Página 2: HTTP 429"]
            self.parada = "Página 2 indisponível"

        def listar(self):
            return [
                "https://source.test/imovel/sp/cotia/1",
                "https://source.test/imovel/sp/cotia/2",
            ]

        def extrair(self, url):
            i = url[-1]
            return Lote(
                fonte=self.nome,
                url=url,
                codigo=i,
                cidade="Cotia/SP",
                natureza="Judicial",
                classe="Execução de título extrajudicial",
                processo="1094135-22.2016.8.26.0100",
                autor="Credor privado",
                objeto="Imóvel inteiro",
                matricula=i,
                cartorio="1º CRI Cotia",
                pracas=[
                    Praca(
                        1,
                        agora() + timedelta(days=30),
                        Decimal("2000000" if i == "1" else "1999999.99"),
                    )
                ],
            )

    class Bad(Good):
        nome = "Fonte bloqueada"

        def listar(self):
            raise RuntimeError("HTTP 403")

    monkeypatch.setattr(cli, "FONTES", {"good": Good, "bad": Bad})
    monkeypatch.chdir(tmp_path)
    assert main(["--sem-pdf", "--saida", "entrega.xlsx"]) == 0
    result = validar("entrega.xlsx")
    assert result["contagens"] == {"Mapeamento": 1, "Revisar": 0, "Descartados": 1}
    import json

    raw = json.loads((tmp_path / "entrega/evidencias.json").read_text(encoding="utf-8"))
    assert raw[0]["processo"] == raw[1]["processo"]
    assert raw[0]["matricula"] != raw[1]["matricula"]
    assert len(list((tmp_path / "entrega").glob("1094135*.csv"))) == 1
    assert "Não identificado" in (tmp_path / "entrega/qualificacao.csv").read_text(
        encoding="utf-8-sig"
    )
