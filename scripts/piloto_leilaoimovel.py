"""Piloto isolado e limitado: sem IA, APIs pagas ou consultas judiciais novas."""

import argparse
import json
from pathlib import Path

from coletor.dedupe import chave_principal, deduplicar
from coletor.evidencias import agora
from coletor.main import main as coletar
from coletor.modelos import Lote


def identidade(raw):
    return Lote(
        **{
            key: raw.get(key, "")
            for key in (
                "fonte",
                "url",
                "processo",
                "imovel",
                "objeto",
                "matricula",
                "cartorio",
                "identidade",
            )
        }
    )


def comparar(candidatos, base):
    """Aplicar a mesma deduplicação, sem promover ausência de match a elegibilidade."""
    lots = [identidade(raw) for raw in candidatos]
    old = [identidade(raw) for raw in base]
    groups, _ = deduplicar([*old, *lots])
    old_ids = {id(lot) for lot in old}
    duplicate_ids = {
        id(lot)
        for group in groups
        if any(id(l) in old_ids for l in group)
        for lot in group
        if id(lot) not in old_ids
    }
    return {
        "candidatos": len(lots),
        "duplicados_confirmados": len(duplicate_ids),
        "sem_correspondencia_com_identidade": sum(
            id(l) not in duplicate_ids and bool(chave_principal(l)) for l in lots
        ),
        "identidade_pendente": sum(
            id(l) not in duplicate_ids and not chave_principal(l) for l in lots
        ),
    }


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument(
        "--saida",
        type=Path,
        default=Path("output")
        / ("piloto_leilaoimovel_" + agora().strftime("%Y%m%d_%H%M%S")),
    )
    ap.add_argument(
        "--base",
        type=Path,
        help="evidencias.json de uma coleta anterior para medir sobreposição",
    )
    ap.add_argument(
        "--limite", type=int, default=20, choices=range(1, 21), metavar="1..20"
    )
    ap.add_argument(
        "--paginas", type=int, default=2, choices=range(1, 4), metavar="1..3"
    )
    ap.add_argument(
        "--http",
        action="store_true",
        help="HTTP explícito; padrão navegador, sem fallback após bloqueio",
    )
    ap.add_argument("--offline", action="store_true")
    ap.add_argument("--cache", default="cache")
    args = ap.parse_args(argv)
    # Validar entrada antes de acessar o portal ou criar a saída.
    baseline = json.loads(args.base.read_text(encoding="utf8")) if args.base else []
    if not isinstance(baseline, list):
        ap.error("Base precisa ser a lista de registros de evidencias.json")
    if args.saida.exists():
        ap.error("Use uma pasta de saída nova para preservar o piloto anterior")
    args.saida.mkdir(parents=True)
    workbook = args.saida / "mapeamento.xlsx"
    values = [
        "--fonte",
        "leilaoimovel",
        "--limite",
        str(args.limite),
        "--paginas",
        str(args.paginas),
        "--sem-pdf",
        "--sem-checklist-pdf",
        "--cache",
        args.cache,
        "--saida",
        str(workbook),
    ]
    if args.offline:
        values += ["--offline"]
    elif not args.http:
        values += ["--leilaoimovel-navegador"]
    coletar(values)
    root = workbook.with_suffix("")
    manifest = json.loads((root / "manifesto.json").read_text(encoding="utf8"))
    candidates = json.loads((root / "evidencias.json").read_text(encoding="utf8"))
    failures = [e for e in manifest["execucoes"] if e.get("Erros")]
    summary = {
        "executado_em": manifest["executado_em"],
        "situacao": "Bloqueado ou parcial" if failures else "Concluído",
        "base_comparacao": str(args.base.resolve()) if args.base else None,
        "coleta_offline": args.offline,
        "limite_anuncios": args.limite,
        "lidos": len(candidates),
        "elegiveis": manifest["elegiveis"],
        "revisao": manifest["revisao"],
        "descartados": manifest["descartados"],
        "sobreposicao": comparar(candidates, baseline) if args.base else None,
        "ganho_elegiveis_novos": None,
        "limitacao": "Piloto de descoberta sem enriquecimento judicial/documental. Ganho de elegíveis exige validação integrada; ausência de correspondência não comprova imóvel novo.",
        "execucoes": manifest["execucoes"],
    }
    (args.saida / "piloto.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf8"
    )
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    return 2 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
