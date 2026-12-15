from __future__ import annotations

import csv
from pathlib import Path

COLUNAS = (
    "processo",
    "classe",
    "status_processual",
    "credor_processo",
    "tipo_credor",
    "sistema",
    "data_consulta",
    "link_consulta",
    "consulta_realizada",
    "validacao",
    "observacoes",
)


def carregar_revisao(caminho="revisao_manual.csv"):
    path = Path(caminho)
    if not path.exists():
        return {}
    with path.open(encoding="utf-8-sig", newline="") as f:
        return {
            r["processo"].strip(): {**r, "manual": True}
            for r in csv.DictReader(f)
            if r.get("processo", "").strip()
        }


def criar_modelo_revisao(caminho="revisao_manual.csv"):
    path = Path(caminho)
    if not path.exists():
        with path.open("w", encoding="utf-8-sig", newline="") as f:
            w = csv.DictWriter(f, fieldnames=COLUNAS)
            w.writeheader()
    return path
