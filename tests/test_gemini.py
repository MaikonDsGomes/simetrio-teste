import json
from decimal import Decimal
from types import SimpleNamespace

import httpx
from google import genai
from google.genai import types

from coletor.ia.cliente import ClienteAnalise
from coletor.ia.contrato import DESCONHECIDO, esperados
from coletor.pipeline import Configuracao, diagnostico


def dados():
    d = {
        "id": "caso-teste",
        "hash": "hash-teste",
        "processo": "",
        "data_referencia": "2026-12-15",
        "limitacoes": [],
        "imoveis": [{"id": "bem-a", "url": "https://exemplo.br/a", "grupo": "revisao"}],
        "evidencias": {
            "ev": {
                "campo": "minimo_ultima",
                "valor": "2100000",
                "bem": "https://exemplo.br/a",
            }
        },
    }
    result = {
        "caso_id": d["id"],
        "resumo": [],
        "controversias": [],
        "pendencias": [],
        "diligencias": [],
        "checklist": [
            {
                **k,
                "resposta": DESCONHECIDO,
                "estado": DESCONHECIDO,
                "evidencias": [],
                "trechos": [],
                "justificativa_na": None,
            }
            for k in esperados(d)
        ],
    }
    return d, result


def conf():
    return {
        "modelo": "gemini-modelo-teste",
        "precos_usd_milhao": {"entrada": 1, "saida": 2},
        "max_tokens_saida": 2000,
        "limite_usd": 2,
        "retentativas": 0,
    }


def test_sdk_real_serializa_schema_e_conta_raciocinio(tmp_path):
    d, result = dados()
    requests = []

    def respond(request):
        requests.append(request)
        body = json.loads(request.content)
        assert request.url.host == "generativelanguage.googleapis.com"
        assert request.url.path.endswith(":generateContent")
        assert body["generationConfig"]["responseMimeType"] == "application/json"
        assert body["generationConfig"]["responseJsonSchema"]["required"]
        assert body["generationConfig"]["maxOutputTokens"] == 2000
        assert body["systemInstruction"]["parts"][0]["text"]
        assert not body.get("tools")
        return httpx.Response(
            200,
            json={
                "candidates": [
                    {
                        "content": {
                            "role": "model",
                            "parts": [{"text": json.dumps(result)}],
                        },
                        "finishReason": "STOP",
                    }
                ],
                "usageMetadata": {
                    "promptTokenCount": 100,
                    "candidatesTokenCount": 200,
                    "thoughtsTokenCount": 50,
                    "totalTokenCount": 350,
                },
                "responseId": "gemini-response-teste",
            },
        )

    with genai.Client(
        vertexai=False,
        api_key="chave-simulada",
        http_options=types.HttpOptions(
            retry_options=types.HttpRetryOptions(attempts=1),
            client_args={"transport": httpx.MockTransport(respond)},
        ),
    ) as sdk:
        c = ClienteAnalise(conf(), tmp_path, sdk)
        r = c.analisar(d)
        assert r["estado"] == "concluida", r["mensagem"]
        assert r["provedor"] == "gemini"
        assert r["request_id"] == "gemini-response-teste"
        assert c.ledger["saida_tokens"] == 250
        assert Decimal(c.ledger["custo_observado_usd"]) == Decimal("0.0006")
        assert c.analisar(d)["cache"] is True
        assert len(requests) == 1


def test_sdk_sem_retentativa_oculta_e_orcamento_persistido(tmp_path):
    d, _ = dados()
    calls = []

    def respond(request):
        calls.append(request)
        return httpx.Response(
            429,
            json={
                "error": {
                    "code": 429,
                    "message": "Quota de teste",
                    "status": "RESOURCE_EXHAUSTED",
                }
            },
        )

    cfg = conf()
    cfg.update(retentativas=1, max_requisicoes=1)
    with genai.Client(
        vertexai=False,
        api_key="chave-simulada",
        http_options=types.HttpOptions(
            retry_options=types.HttpRetryOptions(attempts=1),
            client_args={"transport": httpx.MockTransport(respond)},
        ),
    ) as sdk:
        c = ClienteAnalise(cfg, tmp_path, sdk)
        assert c.analisar(d)["estado"] == "pendente_orcamento"
        assert c.ledger["tentativas"] == 1
        assert len(calls) == 1


def test_chave_e_modelo_openai_nao_ativam_gemini(tmp_path, monkeypatch):
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.delenv("GEMINI_MODEL", raising=False)
    monkeypatch.setenv("OPENAI_API_KEY", "antiga-chave-simulada")
    monkeypatch.setenv("OPENAI_MODEL", "modelo-antigo")
    c = ClienteAnalise({}, tmp_path)
    d, _ = dados()
    assert c.model == ""
    r = c.analisar(d)
    assert r["estado"] == "pendente_chave"
    assert "GEMINI_API_KEY" in r["mensagem"]
    diag = diagnostico(Configuracao())
    assert diag["provedor_ia"] == "gemini"
    assert diag["gemini_chave_configurada"] is False


def test_limite_de_saida_nao_e_publicado_como_concluido(tmp_path):
    d, result = dados()

    class Models:
        def generate_content(self, **kwargs):
            return types.GenerateContentResponse(
                candidates=[
                    types.Candidate(
                        finish_reason="MAX_TOKENS",
                        content=types.Content(
                            parts=[types.Part(text=json.dumps(result))]
                        ),
                    )
                ]
            )

    r = ClienteAnalise(conf(), tmp_path, SimpleNamespace(models=Models())).analisar(d)
    assert r["estado"] == "resposta_incompleta_ou_recusada"
    assert r["analise"] is None


def test_json_invalido_nao_e_publicado(tmp_path):
    d, _ = dados()

    class Models:
        def generate_content(self, **kwargs):
            return types.GenerateContentResponse(
                candidates=[
                    types.Candidate(
                        finish_reason="STOP",
                        content=types.Content(
                            parts=[types.Part(text='{"resposta": "inventada"}')]
                        ),
                    )
                ]
            )

    r = ClienteAnalise(conf(), tmp_path, SimpleNamespace(models=Models())).analisar(d)
    assert r["estado"] == "resposta_reprovada"
    assert r["analise"] is None


def test_modelo_removido_interrompe_chamadas_repetidas(tmp_path):
    d, _ = dados()

    class RemovedModelError(Exception):
        code = 404

    class Models:
        calls = 0

        def generate_content(self, **kwargs):
            self.calls += 1
            raise RemovedModelError()

    models = Models()
    client = ClienteAnalise(conf(), tmp_path, SimpleNamespace(models=models))
    assert client.analisar(d)["estado"] == "modelo_indisponivel"
    assert client.analisar(d)["estado"] == "modelo_indisponivel"
    assert models.calls == 1
    assert client.ledger["tentativas"] == 1
