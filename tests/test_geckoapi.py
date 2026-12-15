from datetime import datetime, timedelta
from types import SimpleNamespace
from zoneinfo import ZoneInfo

import pytest

from coletor.fontes.geckoapi import GeckoAPIClient, GeckoAPIStopped
from coletor.fontes.zuk_gecko import ZukGecko


class Response:
    def __init__(self, body, status=200):
        self.body = body
        self.status_code = status

    def json(self):
        return self.body

    def raise_for_status(self):
        if self.status_code >= 400:
            raise RuntimeError(f"HTTP {self.status_code}")


class Session:
    def __init__(self, response):
        self.response = response
        self.calls = []

    def post(self, url, json, headers, timeout):
        self.calls.append((url, json, headers, timeout))
        return self.response


def test_gecko_client_auth_cache_and_offline(tmp_path):
    session = Session(Response({"data": {"items": []}}))
    client = GeckoAPIClient(
        cache=tmp_path, api_key="test-only", session=session, max_calls=3
    )
    request = {"target": "portalzuk.com.br", "type": "plp", "page": 1}
    assert client.extract(request) == {"data": {"items": []}}
    assert session.calls[0][2]["Authorization"] == "Bearer test-only"

    offline = GeckoAPIClient(cache=tmp_path, offline=True)
    assert offline.extract(request) == {"data": {"items": []}}


def test_gecko_client_stops_on_credits_or_access(tmp_path):
    session = Session(Response({"error": "blocked"}, status=402))
    client = GeckoAPIClient(
        cache=tmp_path, api_key="test-only", session=session, max_calls=3
    )
    with pytest.raises(GeckoAPIStopped):
        client.extract({"target": "portalzuk.com.br", "type": "plp", "page": 1})
    assert len(session.calls) == 1


def test_zuk_gecko_maps_plp_and_pdp_without_network(tmp_path):
    url = "https://www.portalzuk.com.br/imovel/sp/sao-paulo/centro/rua-exemplo/99999-12345"
    plp = {
        "data": {
            "items": [
                {
                    "url": url,
                    "title": "Apartamento em leilão",
                    "propertyType": "Apartamento",
                    "address": {
                        "city": "São Paulo",
                        "state": "SP",
                        "formatted": "Rua Exemplo, São Paulo/SP",
                    },
                    "auctionRounds": [
                        {
                            "label": "1º Leilão",
                            "price": 3000000,
                            "date": "2027-02-01T15:00:00-03:00",
                        },
                        {
                            "label": "2º Leilão",
                            "price": 2100000,
                            "date": "2027-03-01T15:00:00-03:00",
                        },
                    ],
                    "metadata": {"judicial": True},
                }
            ],
            "nextPage": None,
        }
    }
    pdp = {
        "data": {
            "title": "Apartamento em leilão",
            "address": {"city": "São Paulo", "state": "SP"},
            "auctionType": "Judicial",
            "lawsuitNumber": "1094135-22.2016.8.26.0100",
            "registration": "Matrícula 62.345, 13º RI de São Paulo",
            "features": [
                {
                    "label": "Classe processual",
                    "value": "Execução de título extrajudicial",
                },
                {"label": "Vara", "value": "22ª Vara Cível"},
                {"label": "Exequente", "value": "Banco Fibra"},
            ],
            "documents": [
                {
                    "label": "Edital",
                    "url": "https://www.portalzuk.com.br/edital.pdf",
                    "requiresLogin": False,
                },
                {
                    "label": "Documento privado",
                    "url": "https://www.portalzuk.com.br/private.pdf",
                    "requiresLogin": True,
                },
            ],
        }
    }

    class FakeAPI:
        def __init__(self):
            self.payloads = []

        def extract(self, payload):
            self.payloads.append(payload)
            return plp if payload["type"] == "plp" else pdp

    api = FakeAPI()
    http = SimpleNamespace(cache=tmp_path, offline=False)
    source = ZukGecko(http, limite=10, api_client=api, include_details=True)
    assert source.listar() == [url]
    lot = source.extrair(url)
    assert [x["type"] for x in api.payloads] == ["plp", "pdp"]
    assert lot.processo == "1094135-22.2016.8.26.0100"
    assert lot.classe == "Execução de título extrajudicial"
    assert lot.vara == "22ª Vara Cível"
    assert lot.matricula == "62.345"
    assert lot.primeira_praca.data == datetime(2027, 2, 1, 15, 0)
    assert lot.ultima_praca.minimo == 2100000
    assert lot.pdfs == ["https://www.portalzuk.com.br/edital.pdf"]


def test_zuk_gecko_plp_mode_never_calls_pdp(tmp_path):
    url = "https://www.portalzuk.com.br/imovel/sp/cotia/centro/rua-exemplo/99999-12345"
    response = {
        "data": {
            "items": [
                {
                    "url": url,
                    "title": "Terreno",
                    "address": {"city": "Cotia", "state": "SP"},
                    "metadata": {"judicial": True},
                    "auctionRounds": [
                        {
                            "label": "2º Leilão",
                            "price": 2500000,
                            "date": "2027-03-01T15:00:00-03:00",
                        }
                    ],
                }
            ],
            "nextPage": None,
        }
    }

    class FakeAPI:
        def __init__(self):
            self.payloads = []

        def extract(self, payload):
            self.payloads.append(payload)
            return response

    api = FakeAPI()
    source = ZukGecko(SimpleNamespace(cache=tmp_path, offline=False), api_client=api)
    url = source.listar()[0]
    lot = source.extrair(url)
    assert [x["type"] for x in api.payloads] == ["plp"]
    assert lot.processo == ""
    assert lot.ultima_praca.minimo == 2500000


def test_zuk_gecko_zero_limit_does_not_spend_credit(tmp_path):
    class FakeAPI:
        def __init__(self):
            self.calls = 0

        def extract(self, payload):
            self.calls += 1
            raise AssertionError("No request expected")

    api = FakeAPI()
    source = ZukGecko(
        SimpleNamespace(cache=tmp_path, offline=False), limite=0, api_client=api
    )
    assert source.listar() == []
    assert api.calls == 0


def test_zuk_pdp_includes_future_auction_later_today(tmp_path):
    now = datetime.now(ZoneInfo("America/Sao_Paulo"))
    later_today = now.replace(hour=23, minute=59, second=0, microsecond=0)
    if later_today <= now:
        later_today = now + timedelta(days=1)
    item = {
        "metadata": {"judicial": True},
        "auctionRounds": [
            {
                "label": "1º leilão",
                "price": 5000000,
                "date": (now - timedelta(days=1)).isoformat(),
            },
            {"label": "2º leilão", "price": 2500000, "date": later_today.isoformat()},
        ],
    }
    source = ZukGecko(
        SimpleNamespace(cache=tmp_path, offline=False),
        api_client=object(),
        include_details=True,
    )
    assert source._needs_detail(item)
