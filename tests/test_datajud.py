from datetime import datetime

from coletor.fontes.datajud import DataJudClient, ResultadoDataJud, enriquecer_lote
from coletor.modelos import Lote


class Response:
    status_code = 200

    def __init__(self, body):
        self.body = body

    def json(self):
        return self.body

    def raise_for_status(self):
        return None


class Session:
    def __init__(self, body):
        self.body = body
        self.calls = []

    def post(self, url, json, headers, timeout):
        self.calls.append((url, json, headers, timeout))
        return Response(self.body)


def test_datajud_lookup_and_enrichment_cache(tmp_path):
    body = {
        "hits": {
            "hits": [
                {
                    "_source": {
                        "numeroProcesso": "10941352220168260100",
                        "classe": {"nome": "Execução de título extrajudicial"},
                        "orgaoJulgador": {"nome": "22ª Vara Cível"},
                        "sistema": {"nome": "SAJ"},
                        "grau": "G1",
                        "nivelSigilo": 0,
                        "dataAjuizamento": "2016-05-20T00:00:00.000Z",
                        "dataHoraUltimaAtualizacao": "2026-12-01T12:00:00.000Z",
                        "assuntos": [{"nome": "Inadimplemento"}],
                        "movimentos": [
                            {
                                "nome": "Distribuição",
                                "dataHora": "2016-05-20T00:00:00.000Z",
                            },
                            {"nome": "Penhora", "dataHora": "2026-12-01T12:00:00.000Z"},
                        ],
                    }
                }
            ]
        }
    }
    session = Session(body)
    client = DataJudClient(cache=tmp_path, api_key="public-test-key", session=session)
    result = client.consultar("1094135-22.2016.8.26.0100")
    assert result.encontrado
    url, payload, headers, timeout = session.calls[0]
    assert url == DataJudClient.ENDPOINT
    assert payload["query"]["match"]["numeroProcesso"] == "10941352220168260100"
    assert headers["Authorization"] == "APIKey public-test-key"

    lot = Lote(
        fonte="Zuk",
        url="https://portalzuk.com.br/imovel/sp/a/1-2",
        processo="1094135-22.2016.8.26.0100",
    )
    enriquecer_lote(lot, result)
    assert lot.classe == "Execução de título extrajudicial"
    assert lot.vara == "22ª Vara Cível"
    assert lot.processo_status.startswith("Penhora")
    assert lot.processo_sistema == "SAJ"
    assert lot.processo_consulta_status == "Parcial - DataJud"

    cached_session = Session({})
    cached = DataJudClient(cache=tmp_path, offline=True, session=cached_session)
    assert (
        cached.consultar("1094135-22.2016.8.26.0100").fonte["classe"]["nome"]
        == "Execução de título extrajudicial"
    )
    assert not cached_session.calls


def test_datajud_rejects_invalid_process_number(tmp_path):
    from coletor.fontes.datajud import DataJudError
    import pytest

    client = DataJudClient(
        cache=tmp_path, api_key="public-test-key", session=Session({})
    )
    with pytest.raises(DataJudError, match="20 dígitos"):
        client.consultar("123")
