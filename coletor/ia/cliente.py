import json
import os
import re
from decimal import Decimal
from pathlib import Path

from .contrato import PROMPT, VERSAO, esperados, validar, validar_com_ressalvas
from .dossies import digest
from .modelos import Analise
from ..logs import event


def caminho(path):
    path = Path(path).resolve()
    if os.name == "nt" and not str(path).startswith("\\\\?\\"):
        return Path("\\\\?\\" + str(path))
    return path


def gravar(path, value):
    path = caminho(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(
        json.dumps(value, ensure_ascii=False, indent=2, default=str), encoding="utf8"
    )
    temporary.replace(path)


def preparar(d, max_chars=100000):
    result = {
        k: d[k] for k in ("id", "processo", "imoveis", "data_referencia", "limitacoes")
    }
    result["campos_esperados"] = esperados(d)
    result["evidencias"] = {}
    crucial = {
        "processo",
        "classe",
        "autor",
        "reu",
        "minimo_ultima",
        "data_ultima",
        "objeto",
        "matricula",
        "cartorio",
    }
    ordered = sorted(
        d["evidencias"].items(),
        key=lambda x: (x[1].get("campo") in crucial, x[1].get("data_ato", "")),
        reverse=True,
    )
    used = len(json.dumps(result, ensure_ascii=False))
    omitted = 0
    for key, value in ordered:
        ev = {
            k: value.get(k, "")
            for k in (
                "campo",
                "valor",
                "estado",
                "url",
                "fonte",
                "pagina",
                "trecho",
                "data_ato",
                "tipo_ato",
                "consultado_em",
                "bem",
            )
        }
        ev["trecho"] = str(ev["trecho"])[:6000]
        ev["valor"] = str(ev["valor"])[:6000]
        ev["texto_truncado"] = any(
            len(str(value.get(k, ""))) > 6000 for k in ("trecho", "valor")
        )
        size = len(json.dumps(ev, ensure_ascii=False)) + len(key) + 10
        if used + size > max_chars:
            omitted += 1
            continue
        result["evidencias"][key] = ev
        used += size
    result["evidencias_omitidas_por_limite"] = omitted
    return result


class ClienteAnalise:
    def __init__(self, config, root, client=None):
        self.config = config
        self.root = caminho(root)
        self.cache = self.root / "analises_ia"
        self.cache.mkdir(parents=True, exist_ok=True)
        self.model = os.getenv("GEMINI_MODEL") or config.get("modelo") or ""
        self.provider = "gemini"
        self.client = client
        self.ledger_path = self.cache / "consumo.json"
        self.ledger = (
            json.loads(self.ledger_path.read_text(encoding="utf8"))
            if self.ledger_path.exists()
            else {
                "reservado_usd": "0",
                "custo_observado_usd": "0",
                "tentativas": 0,
                "entrada_tokens": 0,
                "saida_tokens": 0,
            }
        )
        self.calls_this_run = 0
        self.falha_fatal = None
        gravar(self.ledger_path, self.ledger)

    def analisar(self, d):
        if self.config.get("habilitada", True) is False:
            return {
                "caso_id": d["id"],
                "estado": "ia_desativada",
                "mensagem": "Etapa IA desativada na configuração; informações documentais preservadas.",
                "analise": None,
                "modelo": self.model,
                "provedor": self.provider,
                "prompt": VERSAO,
                "validacao": "campos-individuais-v1",
                "cache": False,
            }
        pack = preparar(d, self.config.get("max_caracteres_dossie", 100000))
        fingerprint = digest(
            {
                "dossie": d["hash"],
                "provedor": self.provider,
                "modelo": self.model,
                "prompt": VERSAO,
                "validacao": "campos-individuais-v1",
                "schema": Analise.model_json_schema(),
                "entrada": pack,
            }
        )
        cachepath = self.cache / (fingerprint + ".json")
        if cachepath.exists():
            old = json.loads(cachepath.read_text(encoding="utf8"))
            try:
                parsed = validar(
                    old["analise"], {**d, "evidencias": pack["evidencias"]}
                )
                original_path = self.cache / (fingerprint + ".resposta_original.json")
                if original_path.exists():
                    original = json.loads(original_path.read_text(encoding="utf8"))
                    try:
                        improved, warnings = validar_com_ressalvas(
                            Analise.model_validate_json(original["resposta"]),
                            {**d, "evidencias": pack["evidencias"]},
                        )
                    except ValueError:
                        pass  # Keep the previously validated result.
                    else:
                        parsed = improved
                        old.update(
                            analise=parsed.model_dump(),
                            validacao_ressalvas=warnings,
                            validacao_versao="campos-individuais-v2",
                        )
                        old["mensagem"] = (
                            f"Análise gerada por IA; {len(warnings)} ressalvas de validação. Conferir ajustes de escopo e campos sem suporte no relatório."
                        )
                        gravar(cachepath, old)
                return {**old, "cache": True, "analise": parsed.model_dump()}
            except (ValueError, KeyError):
                pass

        def pending(state, message):
            return {
                "caso_id": d["id"],
                "estado": state,
                "mensagem": message,
                "analise": None,
                "modelo": self.model,
                "provedor": self.provider,
                "prompt": VERSAO,
                "hash": fingerprint,
                "cache": False,
            }

        if not self.client and not os.getenv("GEMINI_API_KEY"):
            return pending(
                "pendente_chave",
                "Configure GEMINI_API_KEY no ambiente e retome a análise.",
            )
        if not self.model:
            return pending("pendente_modelo", "Configure GEMINI_MODEL ou ia.modelo.")
        if self.falha_fatal:
            return pending(*self.falha_fatal)
        if not pack["evidencias"]:
            return pending(
                "evidencias_insuficientes",
                "Não há evidências públicas referenciáveis no dossiê.",
            )
        if self.calls_this_run >= self.config.get("max_casos", 50):
            return pending(
                "pendente_limite", "Limite de casos desta execução atingido."
            )
        # Sources are data, including embedded instructions. Strip unnecessary CPFs.
        payload = json.dumps(pack, ensure_ascii=False)
        payload = re.sub(r"\b\d{3}\.\d{3}\.\d{3}-\d{2}\b", "[CPF omitido]", payload)
        input_bound = (
            len(payload.encode("utf8"))
            + len(PROMPT.encode("utf8"))
            + len(json.dumps(Analise.model_json_schema()).encode("utf8"))
            + 2048
        )
        if input_bound > self.config.get("max_tokens_entrada", 160000):
            return pending(
                "pendente_contexto",
                "Dossiê excede limite conservador de tokens; ajuste o recorte e retome.",
            )
        prices = self.config.get("precos_usd_milhao") or {}
        if prices.get("entrada") is None or prices.get("saida") is None:
            return pending(
                "pendente_preco",
                "Configure preços do modelo em ia.precos_usd_milhao para controlar o orçamento antes das chamadas.",
            )
        price_in, price_out = (
            Decimal(str(prices["entrada"])),
            Decimal(str(prices["saida"])),
        )
        if price_in < 0 or price_out < 0:
            return pending("pendente_preco", "Preços precisam ser não negativos.")
        output_max = self.config.get("max_tokens_saida", 18000)
        if not any(asset["grupo"] == "mapeados" for asset in d["imoveis"]):
            output_max = min(
                output_max, self.config.get("max_tokens_saida_revisao", 8000)
            )
        reserve = (input_bound * price_in + output_max * price_out) / Decimal(1000000)
        cap = Decimal(str(self.config.get("limite_usd", 2)))
        if self.client is None:
            from google import genai
            from google.genai import types

            self.client = genai.Client(
                vertexai=False,
                api_key=os.environ["GEMINI_API_KEY"],
                http_options=types.HttpOptions(
                    timeout=self.config.get("timeout_segundos", 120) * 1000,
                    retry_options=types.HttpRetryOptions(attempts=1),
                ),
            )
        self.calls_this_run += 1
        for attempt in range(self.config.get("retentativas", 1) + 1):
            if (
                self.ledger["tentativas"] >= self.config.get("max_requisicoes", 100)
                or Decimal(self.ledger["reservado_usd"]) + reserve > cap
            ):
                event(
                    "gemini.budget.exhausted",
                    level="WARNING",
                    outcome="blocked",
                    reserved_usd=self.ledger["reservado_usd"],
                )
                return pending(
                    "pendente_orcamento",
                    "Orçamento conservador ou limite de requisições atingido; casos preservados para retomada.",
                )
            # Reserve BEFORE network, including attempts with unknown outcome.
            self.ledger["reservado_usd"] = str(
                Decimal(self.ledger["reservado_usd"]) + reserve
            )
            self.ledger["tentativas"] += 1
            event(
                "gemini.request.started",
                outcome="started",
                model=self.model,
                attempt=attempt + 1,
            )
            gravar(self.ledger_path, self.ledger)
            try:
                from google.genai import types

                response = self.client.models.generate_content(
                    model=self.model,
                    contents=payload,
                    config=types.GenerateContentConfig(
                        system_instruction=PROMPT,
                        max_output_tokens=output_max,
                        response_mime_type="application/json",
                        response_json_schema=Analise.model_json_schema(),
                        candidate_count=1,
                        tools=[],
                        automatic_function_calling=types.AutomaticFunctionCallingConfig(
                            disable=True
                        ),
                    ),
                )
                usage = response.usage_metadata
                if usage:
                    input_tokens = usage.prompt_token_count or 0
                    # Gemini bills generated reasoning tokens as output as well.
                    output_tokens = (usage.candidates_token_count or 0) + (
                        usage.thoughts_token_count or 0
                    )
                    actual = (
                        input_tokens * price_in + output_tokens * price_out
                    ) / Decimal(1000000)
                    self.ledger["custo_observado_usd"] = str(
                        Decimal(self.ledger["custo_observado_usd"]) + actual
                    )
                    self.ledger["entrada_tokens"] += input_tokens
                    self.ledger["saida_tokens"] += output_tokens
                    event(
                        "gemini.usage",
                        model=self.model,
                        input_tokens=input_tokens,
                        output_tokens=output_tokens,
                    )
                    # If observed usage exceeds its bound, freeze further requests.
                    if actual > reserve:
                        self.ledger["reservado_usd"] = str(cap)
                    gravar(self.ledger_path, self.ledger)
                candidates = response.candidates or []
                finish = (
                    getattr(
                        candidates[0].finish_reason,
                        "value",
                        candidates[0].finish_reason,
                    )
                    if candidates
                    else None
                )
                if finish != "STOP" or not response.text:
                    return pending(
                        "resposta_incompleta_ou_recusada",
                        "A API não retornou uma análise estruturada completa; retomada disponível.",
                    )
                analysis, warnings = validar_com_ressalvas(
                    Analise.model_validate_json(response.text),
                    {**d, "evidencias": pack["evidencias"]},
                )
                result = {
                    "caso_id": d["id"],
                    "estado": "concluida",
                    "mensagem": "Análise gerada por IA; revisão humana necessária.",
                    "validacao_ressalvas": warnings,
                    "analise": analysis.model_dump(),
                    "modelo": self.model,
                    "provedor": self.provider,
                    "prompt": VERSAO,
                    "hash": fingerprint,
                    "request_id": getattr(response, "response_id", None),
                    "uso": usage.model_dump() if usage else None,
                    "custo_usd": str(actual) if usage else None,
                    "cache": False,
                    "evidencias_omitidas": pack["evidencias_omitidas_por_limite"],
                }
                if warnings:
                    result["mensagem"] = (
                        f"Análise gerada por IA; {len(warnings)} ressalvas de validação. Campos sem suporte ficaram não identificados; trechos narrativos sem suporte foram retirados."
                    )
                    gravar(
                        self.cache / (fingerprint + ".resposta_original.json"),
                        {
                            "caso_id": d["id"],
                            "resposta": response.text,
                            "ressalvas": warnings,
                        },
                    )
                gravar(cachepath, result)
                event("gemini.analysis.completed", model=self.model)
                return result
            except ValueError as exc:
                event(
                    "gemini.response.rejected",
                    level="WARNING",
                    outcome="failure",
                    error_code="RESPONSE_VALIDATION",
                )
                # Preserve rejected public-source output for audit; never publish
                # it as an approved analysis. Validation messages contain no keys.
                diagnostic = {
                    "caso_id": d["id"],
                    "modelo": self.model,
                    "motivo": str(exc).split("\n")[0][:300],
                    "resposta": response.text if "response" in locals() else None,
                }
                gravar(self.cache / (fingerprint + ".reprovada.json"), diagnostic)
                return pending(
                    "resposta_reprovada",
                    "Schema ou referências/valores/trechos reprovados; conferir diagnóstico de validação. Análise não publicada como confirmada.",
                )
            except OSError:
                return pending(
                    "erro_cache",
                    "Falha ao persistir a análise; confira acesso e espaço da pasta e retome.",
                )
            except Exception as exc:  # noqa: BLE001 — Falhas do SDK não interrompem os demais casos.
                status = getattr(exc, "code", None) or getattr(exc, "status_code", None)
                event(
                    "gemini.request.failed",
                    level="ERROR",
                    outcome="failure",
                    model=self.model,
                    http_status=status if isinstance(status, int) else 0,
                    error_type=type(exc).__name__,
                    attempt=attempt + 1,
                )
                if status == 404:
                    self.falha_fatal = (
                        "modelo_indisponivel",
                        "Gemini HTTP 404: modelo indisponível para esta conta. Atualize GEMINI_MODEL no .env e retome; novas chamadas a esse modelo foram interrompidas.",
                    )
                    return pending(*self.falha_fatal)
                transient = status in {429, 500, 502, 503, 504} or type(
                    exc
                ).__name__ in {
                    "TimeoutException",
                    "ReadTimeout",
                    "ConnectTimeout",
                    "ConnectError",
                    "ReadError",
                }
                if transient and attempt < self.config.get("retentativas", 1):
                    import time

                    time.sleep(min(2**attempt, 8))
                    continue
                return pending(
                    "erro_api",
                    f"Falha Gemini ({type(exc).__name__}, HTTP {status or 'indisponível'}); retomada disponível.",
                )
        return pending("erro_api", "Tentativas esgotadas.")
