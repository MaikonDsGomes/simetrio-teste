"""Artefatos de auditoria do funil e estados independentes do SDD."""
from __future__ import annotations
import csv, json
from collections import Counter
from pathlib import Path

def status_qualificacao(lote):
    texto = " ".join([str(lote.processo_consulta_status or ""), str(lote.processo_sistema or ""), *lote.pendencias]).casefold()
    if "eproc" in texto and "não confirmado" in texto: return "Não confirmado após a migração"
    if "eproc" in texto and "migr" in texto: return "Processo migrado para o eproc"
    if any(x in texto for x in ("indispon", "captcha", "segredo")): return "Processo indisponível"
    return "Qualificação completa" if all(getattr(lote, f, "") for f in ("processo", "classe", "vara", "autor", "reu")) else "Qualificação parcial"

def gerar_auditoria(root, *, candidatos, grupos, mapeados, revisoes, descartados, execucoes, fontes_bloqueadas=()):
    root = Path(root); root.mkdir(parents=True, exist_ok=True)
    base = len(candidatos) or 1
    etapas = [
        ("registros encontrados", len(candidatos), "coleta das fontes", ""),
        ("registros normalizados", len(candidatos), "modelos Lote", ""),
        ("registros deduplicados", len(grupos), "deduplicar()", "duplicidades consolidadas"),
        ("imóveis em SP", len(mapeados) + len(revisoes), "avaliar()", "fora de SP"),
        ("leilões judiciais", len(mapeados) + len(revisoes), "avaliar()", "extrajudicial/venda direta/natureza fora do escopo"),
        ("valor acima do corte", sum(bool(x[0].ultima_praca and x[0].ultima_praca.minimo and x[0].ultima_praca.minimo >= 2000000) for x in [*mapeados, *revisoes]), "última praça", "mínimo ausente ou abaixo do corte"),
        ("leilões futuros", sum(bool(x[0].ultima_praca and x[0].ultima_praca.data) for x in [*mapeados, *revisoes]), "calendário anunciado", "encerrado/cancelado/vencido"),
        ("imóveis mapeados", len(mapeados), "critérios de seleção do desafio", ""),
        ("processos vinculados", len({x[0].processo for x in mapeados if x[0].processo}), "CNJ/justificativa documentada", "processo ausente"),
        ("processos qualificados integralmente ou parcialmente", len({x[0].processo for x in mapeados if x[0].processo}), "qualificacao.csv", "acesso restrito/migração/limites"),
        ("descartados", len(descartados), "decisão objetiva", "; ".join(sorted({m for _, d in descartados for m in d.motivos}))),
    ]
    fields = ["etapa","total","percentual_sobre_encontrados","fonte","motivo_de_perda","erro_tecnico","limitacao_de_acesso","limite_de_consultas","encaminhados_para_revisao"]
    rows = [{"etapa": n, "total": t, "percentual_sobre_encontrados": round(t*100/base,2), "fonte": f, "motivo_de_perda": m, "erro_tecnico": "", "limitacao_de_acesso": "", "limite_de_consultas": "; ".join(str(e.get("Detalhes", "")) for e in execucoes if e.get("Detalhes"))[:1000], "encaminhados_para_revisao": len(revisoes) if n in ("leilões judiciais", "valor acima do corte", "leilões futuros", "imóveis mapeados") else 0} for n,t,f,m in etapas]
    data = {"etapas": rows, "fontes_bloqueadas": list(fontes_bloqueadas), "status_qualificacao": dict(Counter(status_qualificacao(x[0]) for x in mapeados))}
    (root/"auditoria_classificacao.json").write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    with (root/"auditoria_classificacao.csv").open("w", encoding="utf-8-sig", newline="") as f: csv.DictWriter(f, fieldnames=fields).writeheader(); csv.DictWriter(f, fieldnames=fields).writerows(rows)
    count=len(mapeados)
    (root/"RELATORIO_AUDITORIA.md").write_text(f"# RELATÓRIO DE AUDITORIA\n\nImóveis encontrados: **{len(candidatos)}**. Imóveis mapeados: **{count}**. Meta de 25: **{'atendida' if count >= 25 else 'não atendida nesta execução'}**.\n\nDescartados: **{len(descartados)}**. Em revisão sem contagem: **{len(revisoes)}**.\n\nMapeamento e qualificação processual são estados independentes. CAPTCHA, segredo de justiça, migração para eproc e consulta parcial são registrados como limitações; não impedem a contagem quando os critérios de seleção estão comprovados.\n\nO funil detalhado está em `auditoria_classificacao.csv`. Pendências objetivas remanescentes: critérios sem evidência suficiente, conflitos entre fontes e duplicidades que não puderam ser resolvidas. Nenhuma recomendação de investimento ou conclusão jurídica definitiva é produzida.\n", encoding="utf-8")
