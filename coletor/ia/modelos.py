from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class Estrito(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Fato(Estrito):
    texto: str = Field(max_length=6000)
    evidencias: list[str]
    bem_id: str | None


class Resposta(Estrito):
    secao: str
    campo: str
    bem_id: str | None
    resposta: str = Field(max_length=8000)
    estado: Literal[
        "Identificado",
        "Não confirmado",
        "Conflitante",
        "Não identificado na fonte consultada",
        "Não confirmado após a migração",
        "N/A",
    ]
    evidencias: list[str]
    trechos: list[str]
    justificativa_na: str | None


class Analise(Estrito):
    caso_id: str
    resumo: list[Fato]
    checklist: list[Resposta]
    controversias: list[Fato]
    pendencias: list[Fato]
    diligencias: list[Fato]
