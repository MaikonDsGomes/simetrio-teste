import csv
from datetime import datetime
from decimal import Decimal
from pathlib import Path
from urllib.parse import urlsplit

from .base import Fonte
from ..modelos import Lote, Praca

COLUNAS = (
    "fonte",
    "url",
    "codigo",
    "imovel",
    "cidade",
    "categoria",
    "objeto",
    "natureza",
    "status",
    "processo",
    "classe",
    "vara",
    "autor",
    "reu",
    "tipo_credor",
    "matricula",
    "cartorio",
    "data_primeira",
    "minimo_primeira",
    "data_ultima",
    "minimo_ultima",
    "numero_ultima",
    "coletado_em",
    "evidencia",
    "observacoes",
    "edital_conferido",
)


class Entrada(Fonte):
    nome = "Importação CSV"

    def __init__(self, http, limite=None, *, caminho):
        super().__init__(http, limite)
        self.caminho = Path(caminho)
        self.linhas = {}

    def listar(self):
        with self.caminho.open(encoding="utf-8-sig", newline="") as arquivo:
            linhas = csv.DictReader(arquivo)
            obrigatorias = {"fonte", "url", "codigo", "coletado_em", "evidencia"}
            if not obrigatorias.issubset(linhas.fieldnames or ()):
                raise ValueError(
                    "CSV sem as colunas obrigatórias: "
                    + ", ".join(sorted(obrigatorias))
                )
            self.linhas = {
                f"linha {numero}": {
                    chave: (valor or "").strip()
                    for chave, valor in linha.items()
                    if chave
                }
                for numero, linha in enumerate(linhas, 2)
            }
        return list(self.linhas)

    def extrair(self, url):
        linha = self.linhas[url]
        for campo in ("fonte", "url", "codigo", "coletado_em", "evidencia"):
            if not linha.get(campo):
                raise ValueError(f"Campo obrigatório ausente: {campo}")
        link = urlsplit(linha["url"])
        if link.scheme != "https" or not link.hostname:
            raise ValueError("URL pública HTTPS esperada")
        datas = {}
        for campo in ("coletado_em", "data_primeira", "data_ultima"):
            valor = linha.get(campo)
            datas[campo] = datetime.fromisoformat(valor) if valor else None
            if datas[campo] and datas[campo].tzinfo:
                raise ValueError("Use datas ISO locais de São Paulo, sem offset")
        ultima = int(linha.get("numero_ultima") or "1")
        if ultima < 1:
            raise ValueError("Número da última praça deve ser positivo")
        etapas = (
            [(1, "primeira"), (ultima, "ultima")] if ultima > 1 else [(1, "ultima")]
        )
        pracas = []
        for numero, etapa in etapas:
            valor = linha.get(f"minimo_{etapa}")
            minimo = Decimal(valor) if valor else None
            if minimo is not None and (not minimo.is_finite() or minimo < 0):
                raise ValueError("Lance mínimo inválido")
            pracas.append(
                Praca(
                    numero,
                    datas[f"data_{etapa}"],
                    minimo,
                    "T" in linha.get(f"data_{etapa}", "")
                    or " " in linha.get(f"data_{etapa}", ""),
                )
            )
        campos = {campo: linha.get(campo, "") for campo in COLUNAS[:17]}
        return Lote(
            **campos,
            pracas=pracas,
            coletado_em=datas["coletado_em"],
            edital_conferido=linha.get("edital_conferido", ""),
            observacoes=f"Evidência da captura: {linha['evidencia']}. {linha.get('observacoes', '')}",
        )
