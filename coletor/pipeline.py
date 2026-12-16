"""Entrada única: coleta → Excel → dossiês → IA → dois PDFs."""

import argparse
import importlib.util
import json
import shutil
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from .evidencias import agora
from .ia.cliente import gravar

PROJECT = Path(__file__).parents[1]


class Modelo(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)


class Coleta(Modelo):
    paginas: int = Field(default=25, ge=-1, le=1000)
    djen_paginas: int = Field(default=10, ge=-1, le=1000)
    djen_dias: int = Field(default=90, ge=1, le=3650)
    pdf_max: int = Field(default=150, ge=-1, le=10000)
    tjsp_max_processos: int = Field(default=80, ge=-1, le=5000)
    tjsp_max_relacionados: int = Field(default=3, ge=0, le=10)
    limite_por_fonte: int | None = Field(default=None, ge=0)
    cache: str = "cache"
    offline: bool = False
    mega_navegador: bool = True
    mega_url: str | None = None
    zuk_url: str | None = None
    zuk_gecko: bool = False
    gecko_max_chamadas: int = Field(default=0, ge=0)
    zuk_apify_max_resultados: int = Field(default=800, ge=1, le=3000)
    zuk_apify_teto_usd: float = Field(default=2, gt=0)
    mega_apify_max_resultados: int = Field(default=200, ge=1, le=3000)
    mega_apify_teto_usd: float = Field(default=1, gt=0)
    mega_apify_preco_minimo: float = Field(default=2000000, ge=0)
    mega_apify_actor: str | None = None
    mega_apify_dataset: str | None = None
    leje_navegador: bool = True
    d1lance_navegador: bool = True
    leilaoimovel_navegador: bool = True
    leilaoimovel_url: str | None = None


class Precos(Modelo):
    entrada: float | None = Field(default=None, ge=0)
    saida: float | None = Field(default=None, ge=0)


class IA(Modelo):
    provedor: Literal["gemini"] = "gemini"
    habilitada: bool = True
    modelo: str = ""
    max_casos: int = Field(default=50, ge=0, le=5000)
    max_requisicoes: int = Field(default=100, ge=0)
    max_caracteres_dossie: int = Field(default=100000, ge=5000, le=1000000)
    max_tokens_entrada: int = Field(default=160000, ge=1000)
    max_tokens_saida: int = Field(default=18000, ge=1000, le=100000)
    max_tokens_saida_revisao: int = Field(default=8000, ge=1000, le=100000)
    limite_usd: float = Field(default=2, ge=0)
    precos_usd_milhao: Precos = Field(default_factory=Precos)
    timeout_segundos: int = Field(default=120, ge=10, le=600)
    retentativas: int = Field(default=1, ge=0, le=3)
    concorrencia: Literal[1] = 1


class Configuracao(Modelo):
    meta_imoveis: int = Field(default=25, ge=1)
    fontes: list[
        Literal[
            "grupolance",
            "mega",
            "mega_apify",
            "zuk",
            "zuk_site",
            "zuk_apify",
            "publicjud",
            "djen",
            "leje",
            "d1lance",
            "leilaoimovel",
        ]
    ] = Field(
        default_factory=lambda: [
            "grupolance",
            "mega",
            "mega_apify",
            "zuk_site",
            "zuk_apify",
            "publicjud",
            "djen",
            "leje",
            "d1lance",
        ]
    )
    diretorio_saida: str = "output/pipeline"
    coleta: Coleta = Field(default_factory=Coleta)
    ia: IA = Field(default_factory=IA)


def path_project(path):
    value = Path(path)
    return value if value.is_absolute() else PROJECT / value


def snapshot(path):
    path = Path(path).resolve()
    book = path if path.suffix.lower() == ".xlsx" else path / "mapeamento.xlsx"
    if not book.exists() and path.with_suffix(".xlsx").exists():
        book = path.with_suffix(".xlsx")
    if not book.is_file():
        raise ValueError("Informe uma planilha existente ou pasta com mapeamento.xlsx")
    evidence = (
        book.parent / "evidencias"
        if (book.parent / "evidencias/evidencias.json").exists()
        else book.with_suffix("")
    )
    return book, evidence


def diagnostico(config):
    import os

    def disponivel(module):
        try:
            return importlib.util.find_spec(module) is not None
        except ModuleNotFoundError:
            return False

    return {
        "dependencias": {
            m: disponivel(m)
            for m in (
                "google.genai",
                "pydantic",
                "reportlab",
                "playwright",
                "pymupdf",
                "openpyxl",
            )
        },
        "provedor_ia": config.ia.provedor,
        "credenciais_configuradas": {
            name: bool(os.getenv(name))
            for name in (
                "GEMINI_API_KEY",
                "GECKO_API_KEY",
                "APIFY_API_TOKEN",
                "DATAJUD_API_KEY",
            )
        },
        "gemini_chave_configurada": bool(os.getenv("GEMINI_API_KEY")),
        "gemini_modelo_configurado": bool(
            os.getenv("GEMINI_MODEL") or config.ia.modelo
        ),
        "precos_configurados": config.ia.precos_usd_milhao.entrada is not None
        and config.ia.precos_usd_milhao.saida is not None,
        "coleta_offline": config.coleta.offline,
    }


def _main(argv=None):
    ap = argparse.ArgumentParser(
        description="Coleta e análise preliminar Simetrio em um comando"
    )
    ap.add_argument("--config", type=Path, default=PROJECT / "pipeline.json")
    ap.add_argument("--diagnostico", action="store_true")
    mode = ap.add_mutually_exclusive_group()
    mode.add_argument("--somente-coleta", action="store_true")
    mode.add_argument("--somente-analise", type=Path, metavar="PLANILHA_OU_PASTA")
    mode.add_argument("--retomar", type=Path, metavar="PASTA_EXECUCAO")
    ap.add_argument(
        "--saida",
        type=Path,
        help="Pasta da execução, sem sobrescrever uma coleta existente",
    )
    args = ap.parse_args(argv)
    try:
        config = Configuracao.model_validate(
            json.loads(args.config.read_text(encoding="utf8"))
        )
    except (OSError, ValueError) as exc:
        ap.error(f"Configuração inválida: {exc}")
    if args.diagnostico:
        print(json.dumps(diagnostico(config), ensure_ascii=False, indent=2))
        return 0
    root = (
        args.retomar.resolve()
        if args.retomar
        else (
            args.saida.resolve()
            if args.saida
            else path_project(config.diretorio_saida)
            / agora().strftime("%Y%m%d_%H%M%S")
        )
    )
    if not args.retomar and root.exists() and any(root.iterdir()):
        ap.error("Pasta de execução já existe. Use --retomar ou escolha outra --saida.")
    root.mkdir(parents=True, exist_ok=True)
    workbook = root / "mapeamento.xlsx"
    evidence = root / "evidencias"
    manifest = {
        "iniciado_em": agora().isoformat(),
        "configuracao": config.model_dump(),
        "diagnostico": diagnostico(config),
        "etapas": {},
    }
    if args.retomar:
        if not workbook.exists():
            ap.error(
                "Execução não contém mapeamento.xlsx; informe --somente-analise para importar outra planilha"
            )
        if (root / "pipeline_manifesto.json").exists():
            manifest = json.loads(
                (root / "pipeline_manifesto.json").read_text(encoding="utf8")
            )
        manifest["retomado_em"] = agora().isoformat()
        manifest["configuracao"] = config.model_dump()
        manifest["diagnostico"] = diagnostico(config)
    elif args.somente_analise:
        try:
            original, raw = snapshot(args.somente_analise)
        except ValueError as exc:
            ap.error(str(exc))
        if original.resolve() == workbook.resolve():
            ap.error("Use --retomar para uma execução existente")
        shutil.copy2(original, workbook)
        if raw.is_dir():
            shutil.copytree(raw, evidence, dirs_exist_ok=True)
        manifest["origem_snapshot"] = str(original)
        manifest["etapas"]["coleta"] = (
            "Snapshot importado; não representa consulta nova"
        )
    else:
        from .main import main as coletar

        c = config.coleta
        values = [
            "--triangular",
            "--segundo-grau",
            "--sem-checklist-pdf",
            "--meta-imoveis",
            str(config.meta_imoveis),
            "--saida",
            str(workbook),
            "--cache",
            str(path_project(c.cache)),
            "--paginas",
            str(c.paginas),
            "--pdf-max",
            str(c.pdf_max),
            "--tjsp-max-processos",
            str(c.tjsp_max_processos),
            "--tjsp-max-relacionados",
            str(c.tjsp_max_relacionados),
            "--djen-paginas",
            str(c.djen_paginas),
            "--djen-dias",
            str(c.djen_dias),
        ]
        for name in [
            "grupolance",
            "mega",
            "mega_apify",
            "zuk",
            "zuk_site",
            "zuk_apify",
            "publicjud",
            "djen",
            "leje",
            "d1lance",
            "leilaoimovel",
        ]:
            if name not in config.fontes:
                values += ["--sem-fonte", name]
        if "zuk_site" in config.fontes:
            values += ["--zuk-site"]
        if "leilaoimovel" in config.fontes:
            values += ["--leilaoimovel"]
            if c.leilaoimovel_navegador:
                values += ["--leilaoimovel-navegador"]
            if c.leilaoimovel_url:
                values += ["--leilaoimovel-url", c.leilaoimovel_url]
        if c.leje_navegador and "leje" in config.fontes:
            values += ["--leje-navegador"]
        if c.d1lance_navegador and "d1lance" in config.fontes:
            values += ["--d1lance-navegador"]
        if "zuk_apify" in config.fontes:
            values += [
                "--zuk-apify",
                "--zuk-apify-max-resultados",
                str(c.zuk_apify_max_resultados),
                "--zuk-apify-teto-usd",
                str(c.zuk_apify_teto_usd),
            ]
        if "mega_apify" in config.fontes:
            values += [
                "--mega-apify",
                "--mega-apify-max-resultados",
                str(c.mega_apify_max_resultados),
                "--mega-apify-teto-usd",
                str(c.mega_apify_teto_usd),
                "--mega-apify-preco-minimo",
                str(c.mega_apify_preco_minimo),
            ]
            if c.mega_apify_actor:
                values += ["--mega-apify-actor", c.mega_apify_actor]
            if c.mega_apify_dataset:
                values += ["--mega-apify-dataset", str(path_project(c.mega_apify_dataset))]
        if c.offline:
            values += ["--offline"]
        elif c.mega_navegador and "mega" in config.fontes:
            values += ["--mega-navegador"]
        if c.mega_url:
            values += ["--mega-url", c.mega_url]
        if c.zuk_url:
            values += ["--zuk-url", c.zuk_url]
        if c.zuk_gecko:
            values += [
                "--zuk-api",
                "--zuk-pdp",
                "--gecko-max-chamadas",
                str(c.gecko_max_chamadas),
            ]
        if c.limite_por_fonte is not None:
            values += ["--limite", str(c.limite_por_fonte)]
        gravar(root / "pipeline_manifesto.json", manifest)
        print("[Pipeline] Coleta pública e Excel", flush=True)
        from .logs import event
        event("pipeline.collection.started", outcome="started")
        coleta_codigo = coletar(values)
        event("pipeline.collection.finished")
        evidence.mkdir(exist_ok=True)
        for p in workbook.with_suffix("").iterdir():
            if p.is_file():
                shutil.copy2(p, evidence / p.name)
        raw_manifest = evidence / "manifesto.json"
        manifest["etapas"]["coleta"] = (
            json.loads(raw_manifest.read_text(encoding="utf8"))
            if raw_manifest.exists()
            else "Coleta concluída"
        )
        manifest["meta_imoveis"] = config.meta_imoveis
        manifest["meta_atingida"] = coleta_codigo == 0
    raw_manifest_path = evidence / "manifesto.json"
    raw_manifest = (
        json.loads(raw_manifest_path.read_text(encoding="utf8"))
        if raw_manifest_path.exists()
        else {}
    )
    manifest["fontes_com_falhas"] = [
        {
            "fonte": e.get("Fonte"),
            "detalhes": e.get("Detalhes", ""),
            "erros": e.get("Erros", 0),
        }
        for e in raw_manifest.get("execucoes", [])
        if e.get("Erros", 0) or e.get("Situação") == "Falha"
    ]
    gravar(root / "configuracao_execucao.json", config.model_dump())
    gravar(root / "pipeline_manifesto.json", manifest)
    if args.somente_coleta:
        (root / "relatorio_execucao.md").write_text(
            "# Coleta concluída\n\nExcel e evidências gerados. Etapa IA não solicitada.",
            encoding="utf8",
        )
        print(f"Execução: {root}")
        return 2 if manifest["fontes_com_falhas"] or not manifest.get("meta_atingida", True) else 0
    from .ia.execucao import executar

    print("[Pipeline] Dossiês, análise e dois PDFs", flush=True)
    from .logs import event
    event("pipeline.analysis.started", outcome="started")
    summary = executar(workbook, evidence, root, config.ia.model_dump())
    event("pipeline.reports.generated", outcome="success" if summary["concluida"] else "partial")
    manifest["etapas"]["ia"] = summary
    manifest["finalizado_em"] = agora().isoformat()
    complete = (
        summary["concluida"]
        and not manifest["fontes_com_falhas"]
        and manifest.get("meta_atingida", True)
    )
    manifest["estado"] = (
        "Concluída" if complete else "Parcial — conferir fontes e análise IA"
    )
    if manifest["fontes_com_falhas"]:
        with (root / "relatorio_execucao.md").open("a", encoding="utf8") as stream:
            stream.write(
                "\n\n## Fontes com falhas\n\n"
                + "\n".join(
                    f"- {e['fonte']}: {e['detalhes']}"
                    for e in manifest["fontes_com_falhas"]
                )
            )
    gravar(root / "pipeline_manifesto.json", manifest)
    print(f"Execução: {root}\nEstado: {manifest['estado']}", flush=True)
    return 0 if complete else 2


def main(argv=None):
    import time
    import uuid
    from .logs import configure_logging, bind_context, event

    configure_logging("pipeline")
    if not __import__("os").getenv("SIMETRIO_RUN_ID"):
        bind_context(run_id=str(uuid.uuid4()))
    started = time.monotonic()
    event("pipeline.started", outcome="started")
    try:
        code = _main(argv)
        event(
            "pipeline.finished",
            outcome="success" if code == 0 else "partial",
            duration_ms=(time.monotonic() - started) * 1000,
        )
        return code
    except BaseException as exc:
        event(
            "pipeline.failed",
            level="ERROR",
            outcome="failure",
            error_code="PIPELINE_FAILED",
            error_type=type(exc).__name__,
        )
        raise


if __name__ == "__main__":
    raise SystemExit(main())
