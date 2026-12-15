"""Exporta filas, evidências e fichas por CNJ sem presumir fatos dos autos."""

import csv
import json
from pathlib import Path
from dataclasses import asdict

CAMPOS = {
    "Identificação": [
        "Número CNJ",
        "Classe",
        "Assunto",
        "Foro e vara",
        "Juiz atual",
        "Data de distribuição",
        "Tempo de tramitação",
        "Valor da ação",
        "Status processual",
        "Tramitação prioritária",
        "Processo principal",
        "Apensos e incidentes",
        "Volume do processo",
    ],
    "Partes": [
        "Exequente atual",
        "Exequente original e cessões",
        "Executados",
        "Devedor principal, se diferente",
        "Cônjuge",
        "Terceiros interessados",
        "Outros credores",
        "Advogados",
        "Perito / leiloeiro",
    ],
    "Crédito": [
        "Origem do título",
        "Provisória ou definitiva",
        "Trânsito em julgado",
        "Valor inicial cobrado",
        "Evolução do débito",
        "Último valor homologado",
        "Excesso de execução",
        "Multas e sanções",
        "Honorários fixados",
        "Acordo",
    ],
    "Litígio e defesas": [
        "Citação / intimação para pagamento",
        "Fase processual identificada",
        "Exceção de pré-executividade",
        "Embargos / impugnação",
        "Teses do devedor",
        "Embargos de terceiro",
        "Fraude / pauliana / ineficácia",
        "IDPJ ou inclusão de terceiros no polo",
        "Processos conexos citados",
        "Suspensões e arquivamentos",
        "Prescrição intercorrente",
        "Postura do devedor",
    ],
    "Bens e constrições": [
        "Bacenjud / Sisbajud",
        "Renajud / outros bloqueios",
        "Imóvel penhorado",
        "Descrição do imóvel",
        "Ocupação",
        "Outros bens constritos",
        "Bem de família",
        "Problema registral",
        "Débitos do bem",
    ],
    "Avaliação": [
        "Quem avaliou",
        "Valor homologado",
        "Outras avaliações citadas",
        "Disputa sobre a avaliação",
    ],
    "Leilão": [
        "Leiloeiro / plataforma",
        "Datas de 1ª e 2ª praça",
        "% mínimo da 2ª praça",
        "Proposta parcelada",
        "Leilões anteriores",
        "Arrematação / adjudicação",
        "Suspensão",
    ],
    "Recursos": [
        "Apelação",
        "Agravos",
        "Efeito suspensivo",
        "Tribunais superiores",
        "Recurso pendente",
    ],
    "Situação atual": [
        "Sistema e data da consulta",
        "Link da consulta",
        "Última informação disponível",
        "Último ato relevante",
        "Leilão anunciado x confirmado",
        "Próximo passo esperado",
        "Migração para o eproc",
        "Pendências para os autos",
    ],
}


def csv_write(path, rows, fields):
    with path.open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)


def exportar_operacional(saida, elegiveis, revisoes, descartados, execucoes, manual):
    from .evidencias import agora
    from .dedupe import chave_principal

    root = Path(saida).with_suffix("")
    root.mkdir(parents=True, exist_ok=True)
    lots = [x[0] for x in [*elegiveis, *revisoes, *descartados]]
    (root / "evidencias.json").write_text(
        json.dumps(
            [asdict(l) for l in lots], ensure_ascii=False, indent=2, default=str
        ),
        encoding="utf-8",
    )
    all_evidence = []
    for lot in lots:
        all_evidence.extend(
            {**e, "bem": lot.url, "processo": lot.processo} for e in lot.evidencias
        )
    ev_fields = [
        "id",
        "processo",
        "bem",
        "campo",
        "valor",
        "estado",
        "fonte",
        "url",
        "documento",
        "pagina",
        "trecho",
        "consultado_em",
        "data_ato",
        "tipo_ato",
        "metodo",
        "responsavel",
    ]
    csv_write(
        root / "evidencias_campos.csv",
        [{k: e.get(k, "") for k in ev_fields} for e in all_evidence],
        ev_fields,
    )
    from .prioridade import ordem, proxima_consulta

    queue = []
    for lot, decision, _ in sorted(revisoes, key=lambda item: ordem(item[0])):
        reasons = list(dict.fromkeys([*decision.motivos, *lot.pendencias]))
        for reason in reasons:
            queue.append(
                dict(
                    prioridade=1
                    if lot.ultima_praca
                    and lot.ultima_praca.minimo is not None
                    and lot.ultima_praca.minimo >= 2000000
                    else 2,
                    lote=lot.codigo,
                    processo=lot.processo,
                    pendencia=reason,
                    fonte_tentada=lot.canal_coleta,
                    proxima_consulta=proxima_consulta(lot, reason),
                )
            )
    csv_write(
        root / "fila_revisao.csv",
        queue,
        [
            "prioridade",
            "lote",
            "processo",
            "pendencia",
            "fonte_tentada",
            "proxima_consulta",
        ],
    )
    cases = {}
    for lot in lots:
        if lot.processo:
            cases.setdefault(lot.processo, []).append(lot)
    field_map = {
        "Número CNJ": "processo",
        "Classe": "classe",
        "Foro e vara": "vara",
        "Exequente atual": "autor",
        "Executados": "reu",
    }
    cap_map = {
        "Assunto": "assunto",
        "Juiz atual": "juiz",
        "Data de distribuição": "distribuicao",
        "Valor da ação": "valor_causa",
    }
    alias = {
        "Imóvel penhorado": "Penhora",
        "Valor homologado": "Avaliação citada",
        "Último valor homologado": "Último valor homologado",
        "Exequente original e cessões": "Cessões",
    }
    all_rows = []
    for cnj, bens in cases.items():
        rows = []
        for section, fields in CAMPOS.items():
            for field in fields:
                responses = []
                for lot in bens:
                    wanted = field_map.get(
                        field, "checklist:" + alias.get(field, field)
                    )
                    evidence = [
                        e
                        for e in lot.evidencias
                        if e.get("campo") in {wanted, "checklist:" + field}
                        and e.get("estado") != "Superado por revisão"
                    ]
                    for e in evidence:
                        candidate = (
                            field in alias
                            or field
                            in {"Débitos do bem", "Efeito suspensivo", "Ocupação"}
                        ) and e.get("metodo") != "revisão humana"
                        responses.append(
                            dict(
                                resposta=(
                                    "Trecho candidato; confirmar contexto e data: "
                                    if candidate
                                    else ""
                                )
                                + e["valor"],
                                estado="Pendente" if candidate else e["estado"],
                                fonte=e["fonte"],
                                url=e["url"],
                                pagina=e.get("pagina"),
                                data=e.get("data_ato") or e["consultado_em"],
                                tipo_ato=e["tipo_ato"],
                                evidencia=e["id"],
                            )
                        )
                    query = lot.qualificacao.get("consulta_tjsp", {})
                    if field in cap_map and query.get("campos", {}).get(cap_map[field]):
                        responses.append(
                            dict(
                                resposta=query["campos"][cap_map[field]],
                                estado="Identificado",
                                fonte="TJSP - capa pública",
                                url=query["url"],
                                pagina="",
                                data=query["consultado_em"],
                                tipo_ato="Capa processual",
                                evidencia=query.get("documento", ""),
                            )
                        )
                    value = ""
                    if (
                        field == "Trânsito em julgado"
                        and lot.classe.casefold() == "execução de título extrajudicial"
                        and not evidence
                        and not any(
                            e["campo"] == "classe"
                            and e["estado"] == "Identificado"
                            and e["valor"].casefold() != lot.classe.casefold()
                            for e in lot.evidencias
                        )
                    ):
                        for origem in lot.evidencias:
                            if (
                                origem.get("campo") == "classe"
                                and origem["valor"].casefold() == lot.classe.casefold()
                                and origem["estado"] == "Identificado"
                            ):
                                responses.append(
                                    dict(
                                        resposta="N/A — título executivo extrajudicial",
                                        estado="Não aplicável",
                                        fonte=origem["fonte"],
                                        url=origem["url"],
                                        pagina=origem.get("pagina"),
                                        data=origem["consultado_em"],
                                        tipo_ato=origem["tipo_ato"],
                                        evidencia=origem["id"],
                                    )
                                )
                                break
                    if field == "Sistema e data da consulta" and query:
                        value = query["estado"] + "; " + query["consultado_em"]
                    elif field == "Link da consulta" and query:
                        value = query["url"]
                    elif field == "Última informação disponível" and query.get(
                        "movimentos"
                    ):
                        value = str(query["movimentos"][0])
                    elif field == "Volume do processo" and query:
                        value = (
                            str(len(query.get("movimentos", [])))
                            + " movimentos visíveis; não representa total dos autos"
                        )
                    elif field == "Descrição do imóvel":
                        value = (
                            lot.imovel + "; objeto: " + (lot.objeto or "não confirmado")
                        )
                    elif field == "Leiloeiro / plataforma":
                        value = lot.fonte + "; " + lot.url
                    elif field == "Datas de 1ª e 2ª praça":
                        value = ", ".join(
                            f"{p.numero}ª praça em {p.data:%d/%m/%Y %H:%M}"
                            for p in lot.pracas
                            if p.data
                        )
                    elif field == "Leilão anunciado x confirmado":
                        value = (
                            "Calendário anunciado: "
                            + str(lot.pracas)
                            + "; confirmação judicial depende das evidências"
                        )
                    elif field == "Pendências para os autos":
                        value = "; ".join(lot.pendencias)
                    elif (
                        field == "Migração para o eproc"
                        and query.get("estado") == "Não confirmado após migração"
                    ):
                        value = query["estado"]
                    elif field == "Apensos e incidentes" and query.get("recursos"):
                        value = str(query["recursos"])
                    if value:
                        if field in {
                            "Descrição do imóvel",
                            "Leiloeiro / plataforma",
                            "Leilão anunciado x confirmado",
                            "Datas de 1ª e 2ª praça",
                            "Pendências para os autos",
                        }:
                            query = {}
                        responses.append(
                            dict(
                                resposta=value,
                                estado="Não confirmado após migração"
                                if field == "Migração para o eproc"
                                else "Parcial",
                                fonte="TJSP" if query else lot.fonte,
                                url=query.get("url", lot.url),
                                pagina="",
                                data=query.get("consultado_em", str(lot.coletado_em)),
                                tipo_ato="Consulta/captura parcial",
                                evidencia=query.get("documento", lot.html_path),
                            )
                        )
                unique = {
                    json.dumps(v, sort_keys=True, ensure_ascii=False, default=str): v
                    for v in responses
                }
                if not unique:
                    unique = {
                        "ausente": dict(
                            resposta="Não identificado na fonte consultada",
                            estado="Não identificado",
                            fonte="",
                            url="",
                            pagina="",
                            data="",
                            tipo_ato="Pendente de consulta",
                            evidencia="",
                        )
                    }
                for response in unique.values():
                    rows.append(
                        dict(
                            processo=cnj,
                            secao=section,
                            campo=field,
                            **response,
                            bens="; ".join(l.codigo + ": " + l.url for l in bens),
                        )
                    )
        columns = [
            "processo",
            "secao",
            "campo",
            "resposta",
            "estado",
            "fonte",
            "url",
            "pagina",
            "data",
            "tipo_ato",
            "evidencia",
            "bens",
        ]
        csv_write(root / (cnj + ".csv"), rows, columns)
        all_rows.extend(rows)
    csv_write(
        root / "qualificacao.csv",
        all_rows,
        [
            "processo",
            "secao",
            "campo",
            "resposta",
            "estado",
            "fonte",
            "url",
            "pagina",
            "data",
            "tipo_ato",
            "evidencia",
            "bens",
        ],
    )
    for item in execucoes:
        channel = item["Fonte"]
        item["Imóveis distintos"] = len(
            {
                chave_principal(l)
                for l in lots
                if l.canal_coleta == channel and chave_principal(l)
            }
        )
        item["Sem evidência suficiente"] = sum(
            l.canal_coleta == channel for l, _, _ in revisoes
        )
    count = len(elegiveis)
    report = f"# Entrega {'PARCIAL' if count < 25 else 'com meta de mapeamento atingida'}\n\nExecução: {agora().isoformat()} (São Paulo).\n\n{count} imóveis elegíveis revalidados; déficit para 25: {max(0, 25 - count)}. {len(revisoes)} em revisão; {len(descartados)} descartados.\n\n"
    for item in execucoes:
        report += f"- {item['Fonte']}: {item.get('Situação')}; detalhes {item.get('Lotes lidos', 0)}; erros {item.get('Erros', 0)}; PLP novas {item.get('PLP novas', 0)}; PDP novas {item.get('PDP novas', 0)}; cache API {item.get('Cache API', 0)}. {item.get('Parada', '')} {item.get('Detalhes', '')}\n"
    report += "\nFichas por CNJ seguem o checklist fornecido. Capa/edital e movimentos não substituem a leitura de peças restritas. Trechos candidatos precisam de conferência para conclusões sobre débito, homologação, penhora e efeito suspensivo. Ausência de informação não comprova inexistência.\n"
    (root / "RELATORIO.md").write_text(report, encoding="utf-8")
    (root / "manifesto.json").write_text(
        json.dumps(
            dict(
                executado_em=agora().isoformat(),
                elegiveis=count,
                revisao=len(revisoes),
                descartados=len(descartados),
                processos=len(cases),
                execucoes=execucoes,
            ),
            ensure_ascii=False,
            indent=2,
            default=str,
        ),
        encoding="utf-8",
    )
