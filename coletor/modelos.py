from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from decimal import Decimal
from .evidencias import agora


@dataclass
class Praca:
    numero: int | None = None
    data: datetime | None = None
    minimo: Decimal | None = None
    horario_confirmado: bool = True


@dataclass
class Lote:
    fonte: str
    url: str
    codigo: str = ""
    imovel: str = ""
    cidade: str = ""
    categoria: str = ""
    objeto: str = ""
    natureza: str = ""
    status: str = ""
    processo: str = ""
    classe: str = ""
    vara: str = ""
    autor: str = ""
    reu: str = ""
    credor_processo: str = ""
    tipo_credor: str = ""
    processo_sistema: str = ""
    processo_status: str = ""
    processo_data_consulta: datetime | None = None
    processo_url_consulta: str = ""
    processo_consulta_status: str = ""
    processo_data_ajuizamento: str = ""
    processo_atualizado_em: str = ""
    processo_grau: str = ""
    processo_sigilo: int | None = None
    processo_assuntos: str = ""
    matricula: str = ""
    cartorio: str = ""
    identidade: str = ""
    pracas: list[Praca] = field(default_factory=list)
    pdfs: list[str] = field(default_factory=list)
    outras_plataformas: str = ""
    observacoes: str = ""
    coletado_em: datetime = field(default_factory=agora)
    html_path: str = ""
    canal_coleta: str = ""
    divergencia_critica: bool = False
    edital_conferido: str = ""
    evidencias: list[dict] = field(default_factory=list)
    atos: list[dict] = field(default_factory=list)
    pendencias: list[str] = field(default_factory=list)
    qualificacao: dict = field(default_factory=dict)
    documentos: list[dict] = field(default_factory=list)

    @property
    def ultima_praca(self) -> Praca | None:
        """Última etapa anunciada; em praça única, é a 1ª e última praça.

        Etapas posteriores anunciadas, ainda que incompletas, permanecem
        relevantes e não permitem recuo silencioso para a 1ª praça.
        """
        return max(
            self.pracas,
            key=lambda p: (p.numero or -1, p.data or datetime.min),
            default=None,
        )

    @property
    def praca_unica(self) -> bool:
        """Indica que a 1ª praça é também a última praça anunciada."""
        return len(self.pracas) == 1 and self.pracas[0].numero == 1

    @property
    def primeira_praca(self) -> Praca | None:
        return min(
            self.pracas,
            key=lambda p: (p.numero or 10**6, p.data or datetime.max),
            default=None,
        )
