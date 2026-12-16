from __future__ import annotations
import argparse
import re
from pathlib import Path
from .logs import event
from datetime import datetime
from .evidencias import agora, evidenciar_anuncio, revalidar
from .dedupe import consolidar, deduplicar
from .filtros import CORTE, Decisao, avaliar, cnj_valido
from .fontes import FONTES
from .http import ClienteHTTP
from .planilha import criar_planilha
from .processo import carregar_revisao, criar_modelo_revisao
from .revisao import carregar, aplicar, aplicar_legado
from .triangulacao import codigo_mega, cruzar_editais
from .historico_decisoes import (
    aplicar as aplicar_historico,
    carregar as carregar_historico,
    salvar as salvar_historico,
)


def parser():
    ap = argparse.ArgumentParser(
        description="Originação auditável de leilões judiciais em SP"
    )
    ap.add_argument(
        "--fonte",
        choices=[
            *FONTES,
            "zuk_site",
            "zuk_apify",
            "mega_apify",
            "entrada",
            "djen",
            "todas",
        ],
        default="todas",
    )
    ap.add_argument(
        "--sem-fonte",
        action="append",
        choices=[*FONTES, "zuk_site", "zuk_apify", "mega_apify", "entrada", "djen"],
        default=[],
    )
    ap.add_argument("--entrada", type=Path)
    ap.add_argument("--descobrir-djen", action="store_true")
    ap.add_argument("--djen", action="store_true")
    ap.add_argument(
        "--triangular",
        action="store_true",
        help="Combina descoberta de editais no DJEN e consultas públicas DJEN/TJSP antes da exportação",
    )
    ap.add_argument(
        "--djen-max-buscas-lote",
        type=int,
        default=25,
        help="Teto de buscas DJEN pelo código Mega quando o CNJ está ausente",
    )
    ap.add_argument("--djen-paginas", type=int, default=4)
    ap.add_argument("--djen-dias", type=int, default=30)
    ap.add_argument("--anuncios-via-editais-max", type=int, default=100)
    ap.add_argument("--paginas", type=int, default=6)
    ap.add_argument("--zuk-api", action="store_true")
    ap.add_argument(
        "--zuk-apify",
        action="store_true",
        help="Executa o Actor Zuk da conta Apify conectada",
    )
    ap.add_argument("--zuk-apify-max-resultados", type=int, default=800)
    ap.add_argument("--zuk-apify-teto-usd", type=float, default=2.0)
    ap.add_argument(
        "--zuk-apify-dataset",
        type=Path,
        help="Reprocessa um dataset Zuk Apify salvo sem custo",
    )
    ap.add_argument("--zuk-pdp", action="store_true")
    ap.add_argument(
        "--zuk-site",
        action="store_true",
        help="Adiciona Zuk direta por navegador, independente da Gecko",
    )
    ap.add_argument(
        "--leje-navegador",
        action="store_true",
        help="Usa Chromium normal no catálogo LEJE",
    )
    ap.add_argument(
        "--d1lance-navegador",
        action="store_true",
        help="Usa Chromium normal no catálogo D1Lance",
    )
    ap.add_argument("--zuk-url", help="Busca pública Zuk com mínimo de R$ 2 milhões")
    ap.add_argument(
        "--leilaoimovel", action="store_true", help="Adiciona o agregador Leilão Imóvel"
    )
    ap.add_argument(
        "--leilaoimovel-navegador",
        action="store_true",
        help="Coleta Leilão Imóvel em navegador público normal",
    )
    ap.add_argument("--leilaoimovel-url", help="Catálogo público Leilão Imóvel em SP")
    ap.add_argument(
        "--mega-url", help="Busca pública Mega; mínimo normalizado para R$ 2 milhões"
    )
    ap.add_argument(
        "--mega-navegador",
        action="store_true",
        help="Coleta Mega com navegador Chromium normal, sem API",
    )
    ap.add_argument(
        "--mega-apify",
        action="store_true",
        help="Usa o Actor Apify da Mega (chamadas pagas, opt-in)",
    )
    ap.add_argument("--mega-apify-max-resultados", type=int, default=200)
    ap.add_argument(
        "--mega-apify-actor", help="Actor Apify alternativo, no formato autor/nome"
    )
    ap.add_argument(
        "--mega-apify-input",
        type=Path,
        help="Input JSON conforme o schema do Actor escolhido",
    )
    ap.add_argument("--mega-apify-teto-usd", type=float, default=1.0)
    ap.add_argument("--mega-apify-preco-minimo", type=float, default=float(CORTE))
    ap.add_argument(
        "--mega-apify-dataset",
        type=Path,
        help="Reprocessa um dataset JSON salvo sem chamar ou cobrar a Apify",
    )
    ap.add_argument(
        "--gecko-max-chamadas",
        type=int,
        default=0,
        help="Teto de tentativas novas PLP+PDP; padrão 0, somente cache",
    )
    ap.add_argument(
        "--gecko-sem-cache",
        action="store_true",
        help="Ignora respostas Gecko em cache e consulta a API novamente",
    )
    ap.add_argument("--datajud", action="store_true", help="Desativado neste fluxo")
    ap.add_argument(
        "--tjsp",
        action="store_true",
        help="Consulta pública de capa e movimentos por CNJ",
    )
    ap.add_argument(
        "--segundo-grau",
        action="store_true",
        help="Consulta até 3 links públicos de recursos identificados por processo",
    )
    ap.add_argument("--tjsp-max-processos", type=int, default=10)
    ap.add_argument("--tjsp-max-relacionados", type=int, default=0)
    ap.add_argument("--sem-pdf", action="store_true")
    ap.add_argument(
        "--pdf-max",
        type=int,
        default=10,
        help="Teto de documentos por execução; nenhum custo de API",
    )
    ap.add_argument("--sem-ocr", action="store_true")
    ap.add_argument("--tessdata", default=str(Path(".tools/tessdata").resolve()))
    ap.add_argument("--revisao-campos", default="revisao_campos.csv")
    ap.add_argument("--revisao-manual", default="revisao_manual.csv")
    ap.add_argument("--limite", type=int)
    ap.add_argument(
        "--meta-imoveis",
        type=int,
        default=0,
        help="Meta de imóveis elegíveis únicos; retorno parcial se não for atingida",
    )
    ap.add_argument("--offline", action="store_true")
    ap.add_argument(
        "--sem-cache",
        action="store_true",
        help="Refaz as consultas HTTP públicas sem reutilizar respostas em cache",
    )
    ap.add_argument("--cache", default="cache")
    ap.add_argument("--saida", default="mapeamento.xlsx")
    ap.add_argument(
        "--historico",
        type=Path,
        help="Planilha anterior a reavaliar; permite gravar a nova saída em outro caminho",
    )
    ap.add_argument(
        "--sem-checklist-pdf",
        action="store_true",
        help="Gera apenas a planilha e os artefatos de auditoria, sem checklist PDF",
    )
    ap.add_argument(
        "--sdd",
        action="store_true",
        help="Compatibilidade; seleção e qualificação já são independentes por padrão",
    )
    template = (
        Path(__file__).parents[1]
        / "templates"
        / "Mapeamento de leiloes judiciais SP - exemplo.xlsx"
    )
    ap.add_argument("--template", default=str(template) if template.exists() else None)
    return ap


def _enriquecer(lot, http, args, services, counters, publicacoes):
    # Only downloaded PDFs labelled as edict are parsed automatically. The
    # complete list of public documents remains available for assisted review.
    if not args.sem_pdf:
        docs = lot.documentos or [
            {"url": u, "tipo": "Edital a confirmar"} for u in lot.pdfs
        ]
        if not lot.documentos and docs:
            lot.documentos.extend(docs)
        for doc in list(docs):
            if "edital" not in doc.get("tipo", "").casefold():
                continue
            if (
                doc.get("requiresLogin")
                or doc.get("texto_publico")
                or doc.get("tipo") == "Edital publicado no DJEN"
            ):
                continue
            downloads = services.setdefault("documentos_pdf", {})
            document_url = doc["url"]
            if document_url not in downloads:
                if args.pdf_max >= 0 and counters["PDF"] >= args.pdf_max:
                    lot.pendencias.append("Teto de PDFs atingido; documento na fila")
                    continue
                counters["PDF"] += 1
                try:
                    from .documentos import extrair_pdf

                    path = http.download(document_url)
                    result = extrair_pdf(
                        path, ocr=not args.sem_ocr, tessdata=args.tessdata
                    )
                    downloads[document_url] = {"path": path, "result": result}
                except Exception as exc:
                    downloads[document_url] = {"erro": str(exc)}
                    counters["PDF erros"] += 1
            entry = downloads[document_url]
            if "erro" in entry:
                message = str(entry["erro"])
                http_status = re.search(r"HTTP\s*(\d{3})", message, re.I)
                blocked = (
                    bool(http_status and http_status[1] in {"401", "403", "429"})
                    or "bloqueio" in message.casefold()
                )
                doc["status"] = (
                    f"Bloqueado HTTP {http_status[1]}"
                    if http_status and blocked
                    else "Bloqueado após negativa anterior do mesmo host"
                    if blocked
                    else "Indisponível"
                )
                doc["erro"] = message
                lot.pendencias.append(
                    f"{doc['status']}: {document_url}. Dados da página pública preservados; documento não baixado."
                )
                from .evidencias import registrar

                registrar(
                    lot,
                    "status_documento_edital",
                    doc["status"],
                    url=lot.url,
                    documento=document_url,
                    trecho=message,
                    tipo_ato="Documento público anunciado",
                    estado="Pendente",
                    metodo="http",
                )
                continue
            from .documentos import analisar_edital

            result, path = entry["result"], entry["path"]
            try:
                doc["status"] = "Baixado e extraído"
                doc["arquivo"] = path
                doc["sha256"] = result["sha256"]
                doc["paginas"] = result["total_paginas"]
                lot.documentos.append(
                    {
                        "url": document_url,
                        "arquivo": path,
                        "sha256": result["sha256"],
                        "paginas": result["total_paginas"],
                        "tipo": "Texto arquivado",
                    }
                )
                analisar_edital(lot, result, document_url)
                for page in result["paginas"]:
                    if page["erro"]:
                        lot.pendencias.append(page["erro"])
                if result["truncado"]:
                    lot.pendencias.append(
                        "PDF excede teto de páginas; leitura incompleta"
                    )
            except Exception as exc:
                lot.pendencias.append(
                    f"Falha ao interpretar edital {document_url}: {exc}"
                )
                counters["PDF erros"] += 1
    if publicacoes:
        cruzar_editais(lot, publicacoes)
    djen = services.get("djen")
    candidate = (
        not lot.ultima_praca
        or lot.ultima_praca.minimo is None
        or lot.ultima_praca.minimo >= CORTE
    )
    if (
        djen
        and candidate
        and not cnj_valido(lot.processo)
        and (codigo := codigo_mega(lot))
    ):
        buscas = services["buscas_por_lote"]
        try:
            if (
                codigo not in buscas
                and len(buscas) < args.djen_max_buscas_lote
                and not djen.bloqueado
            ):
                buscas[codigo] = []
                buscas[codigo] = djen.buscar_codigo(codigo)
            if codigo in buscas:
                cruzar_editais(lot, buscas[codigo])
            elif len(buscas) >= args.djen_max_buscas_lote and args.djen_max_buscas_lote:
                lot.pendencias.append(
                    "Teto de buscas DJEN pelo código do lote atingido"
                )
        except Exception as exc:
            lot.pendencias.append(f"DJEN por código do lote: {exc}")
            counters["DJEN erros"] += 1
    valid = cnj_valido(lot.processo) and ".8.26." in lot.processo
    if lot.processo and not lot.processo_url_consulta:
        lot.processo_url_consulta = "https://www.tjsp.jus.br/Processos"
    if valid and candidate and djen:
        try:
            atos_do_processo = djen.enriquecer(lot)
            cruzar_editais(lot, [*publicacoes, *(atos_do_processo or [])])
            counters["DJEN"] += 1
        except Exception as exc:
            lot.pendencias.append(f"DJEN: {exc}")
            counters["DJEN erros"] += 1
    candidate = (
        not lot.ultima_praca
        or lot.ultima_praca.minimo is None
        or lot.ultima_praca.minimo >= CORTE
    )
    tjsp = services.get("tjsp")
    if valid and candidate and tjsp:
        if (
            lot.processo in tjsp.resultados
            or args.tjsp_max_processos < 0
            or len(tjsp.resultados) < args.tjsp_max_processos
        ):
            result = tjsp.enriquecer(lot)
            counters["TJSP"] = len(tjsp.resultados)
            if result.get("erro"):
                counters["TJSP erros"] += 1
        else:
            lot.pendencias.append("Teto de processos TJSP atingido; consulta na fila")


def main(argv=None):
    ap = parser()
    args = ap.parse_args(argv)
    if args.triangular:
        args.descobrir_djen = args.djen = args.tjsp = True
    if args.datajud:
        ap.error("DataJud desativado neste fluxo de originação conforme SDD")
    if args.zuk_pdp and not args.zuk_api:
        ap.error("--zuk-pdp exige --zuk-api")
    if args.mega_apify and args.fonte not in {"todas", "mega"}:
        ap.error("--mega-apify só pode ser usado com --fonte mega ou --fonte todas")
    if args.mega_apify and args.offline and not args.mega_apify_dataset:
        ap.error("--mega-apify exige rede, exceto ao reprocessar --mega-apify-dataset")
    if args.mega_navegador and args.offline:
        ap.error("--mega-navegador exige modo online")
    if args.fonte == "entrada" and not args.entrada:
        ap.error("--fonte entrada exige --entrada")
    if args.segundo_grau and not args.tjsp:
        ap.error("--segundo-grau exige --tjsp")
    if any(
        n < 0
        for n in [
            args.gecko_max_chamadas,
            args.tjsp_max_relacionados,
            args.djen_max_buscas_lote,
            args.anuncios_via_editais_max,
        ]
    ) or (args.limite is not None and args.limite < 0) or args.meta_imoveis < 0 or args.pdf_max < -1 or args.tjsp_max_processos < -1:
        ap.error("Limites inválidos")
    if args.mega_apify and (
        args.mega_apify_max_resultados < 1
        or args.mega_apify_teto_usd <= 0
        or args.mega_apify_preco_minimo < 0
    ):
        ap.error("Limite do Actor Mega precisa ser positivo")
    if args.zuk_apify and (
        args.zuk_apify_max_resultados < 1
        or args.zuk_apify_max_resultados > 3000
        or args.zuk_apify_teto_usd <= 0
    ):
        ap.error(
            "Limite do Actor Zuk precisa estar entre 1 e 3000 e custo acima de zero"
        )
    if args.paginas < -1 or args.djen_paginas < -1 or args.djen_dias < 1 or args.paginas == 0 or args.djen_paginas == 0:
        ap.error("Páginas/dias precisam ser positivos")
    if args.paginas == -1:
        args.paginas = 2_147_483_647
    if args.djen_paginas == -1:
        args.djen_paginas = 2_147_483_647
    try:
        exclusoes_anteriores, revogacoes_anteriores, arquivo_historico = (
            carregar_historico(args.saida, args.historico)
        )
    except Exception as exc:
        ap.error(f"Não foi possível ler o histórico de decisões: {exc}")
    manual = carregar_revisao(args.revisao_manual)
    criar_modelo_revisao(args.revisao_manual)
    try:
        revisions = carregar(args.revisao_campos)
    except (ValueError, KeyError) as exc:
        ap.error(str(exc))
    if args.offline and args.sem_cache:
        ap.error("--sem-cache não pode ser usado com --offline")
    http = ClienteHTTP(
        cache=args.cache, offline=args.offline, force_refresh=args.sem_cache
    )
    sources = {
        n: (adapter, {})
        for n, adapter in FONTES.items()
        if n != "leilaoimovel"
        or args.leilaoimovel
        or args.leilaoimovel_navegador
        or args.fonte == "leilaoimovel"
    }
    if "leilaoimovel" in sources:
        sources["leilaoimovel"] = (
            FONTES["leilaoimovel"],
            {
                "url_busca": args.leilaoimovel_url,
                "navegador": args.leilaoimovel_navegador,
            },
        )
    if args.zuk_site or args.fonte == "zuk_site":
        from .fontes.zuk_site import ZukSite

        sources["zuk_site"] = (ZukSite, {"url_busca": args.zuk_url})
    if args.leje_navegador or args.fonte == "leje":
        from .fontes.leje import Leje

        sources["leje"] = (Leje, {"navegador": args.leje_navegador})
    if args.d1lance_navegador or args.fonte == "d1lance":
        from .fontes.d1lance import D1Lance

        sources["d1lance"] = (D1Lance, {"navegador": args.d1lance_navegador})
    if args.mega_url or args.mega_navegador:
        sources["mega"] = (
            FONTES["mega"],
            {"url_busca": args.mega_url, "navegador": args.mega_navegador},
        )
    if args.mega_apify:
        from .fontes.mega_apify import MegaApify

        sources["mega_apify"] = (
            MegaApify,
            {
                "max_resultados": args.mega_apify_max_resultados,
                "teto_usd": args.mega_apify_teto_usd,
                "preco_minimo": args.mega_apify_preco_minimo,
                "dataset_path": args.mega_apify_dataset,
                "actor_id": args.mega_apify_actor,
                "input_path": args.mega_apify_input,
            },
        )
    if args.zuk_apify:
        from .fontes.zuk_apify import ZukApify

        sources["zuk_apify"] = (
            ZukApify,
            {
                "max_resultados": args.zuk_apify_max_resultados,
                "teto_usd": args.zuk_apify_teto_usd,
                "dataset_path": args.zuk_apify_dataset,
            },
        )
    if args.descobrir_djen or args.fonte == "djen":
        from .fontes.djen import DJENEditais

        sources["djen"] = (
            DJENEditais,
            {"paginas": args.djen_paginas, "dias": args.djen_dias},
        )
    if args.entrada:
        from .fontes.entrada import Entrada

        sources["entrada"] = (Entrada, {"caminho": args.entrada})
    if args.zuk_api:
        from .fontes.zuk_gecko import ZukGecko

        sources["zuk"] = (
            ZukGecko,
            {
                "include_details": args.zuk_pdp,
                "max_calls": args.gecko_max_chamadas,
                "force_refresh": args.gecko_sem_cache or args.sem_cache,
                "paginas": args.paginas,
            },
        )
    services = {}
    if args.djen:
        from .fontes.djen import DJEN

        services["djen"] = DJEN(http)
        services["buscas_por_lote"] = {}
    if args.tjsp:
        from .fontes.tjsp import TJSP

        services["tjsp"] = TJSP(
            http,
            segundo_grau=args.segundo_grau,
            max_relacionados=args.tjsp_max_relacionados,
            limite_processos=(
                None if args.tjsp_max_processos == -1 else args.tjsp_max_processos
            ),
            checkpoint_path=Path(args.saida).with_suffix("")
            / "captcha_tjsp_checkpoint.json",
        )
    candidates = []
    publicacoes = []
    executions = []
    names = list(sources) if args.fonte == "todas" else [args.fonte]
    if args.triangular and "djen" not in names:
        names.append("djen")
    for name in names:
        event("source.collection.started", source=name, outcome="started")
        source_type, options = sources[name]
        channel = (
            "Zuk / GeckoAPI" if name == "zuk" and args.zuk_api else source_type.nome
        )
        started = agora()
        before = dict(http.metrics)
        if name in args.sem_fonte:
            executions.append({"Fonte": channel, "Situação": "Desativada", "Erros": 0})
            continue
        source = None
        urls = []
        read = []
        errors = []
        try:
            source = source_type(
                http,
                limite=args.limite,
                **(
                    {**options, "paginas": args.paginas}
                    if name
                    in {
                        "grupolance",
                        "mega",
                        "zuk",
                        "publicjud",
                        "zuk_site",
                        "leje",
                        "d1lance",
                        "leilaoimovel",
                    }
                    else options
                ),
            )
            urls = source.listar()
            if args.limite is not None:
                urls = urls[: args.limite]
        except Exception as exc:
            errors.append(f"Listagem: {exc}")
        if name == "djen" and getattr(source, "publicacoes", None):
            from .fontes.djen import publicacao

            publicacoes.extend(publicacao(item) for item in source.publicacoes.values())
        for url in urls:
            try:
                lot = source.extrair(url)
                lot.canal_coleta = channel
                if name != "entrada":
                    # Source cache timestamps must survive reprocessing.
                    stamp = None
                    if lot.html_path and Path(lot.html_path).exists():
                        stamp = datetime.fromtimestamp(
                            Path(lot.html_path).stat().st_mtime
                        ).isoformat()
                    if name == "zuk" and args.zuk_api:
                        stamp = lot.qualificacao.get("capturado_em") or stamp
                    if name == "mega_apify" and args.mega_apify_dataset:
                        stamp = lot.coletado_em.isoformat()
                    evidenciar_anuncio(lot, consultado_em=stamp)
                else:
                    evidenciar_anuncio(lot, consultado_em=lot.coletado_em.isoformat())
                    for ev in lot.evidencias:
                        ev["estado"] = "Pendente"
                    lot.pendencias.append(
                        "Captura importada: conferir evidências por campo e vigência"
                    )
                read.append(lot)
                if name == "publicjud" and lot.qualificacao.get("publicacao_edital"):
                    publicacoes.append(lot.qualificacao["publicacao_edital"])
            except Exception as exc:
                errors.append(f"Detalhe {url}: {exc}")
        warnings = list(dict.fromkeys(getattr(source, "avisos", [])))
        pending = [w for w in warnings if "Teto" in w or "cache" in w.casefold()]
        errors.extend(w for w in warnings if w not in pending)
        candidates.extend(read)
        if source is not None and hasattr(source, "close"):
            try:
                source.close()
            except Exception as exc:
                errors.append(f"Encerramento do navegador: {exc}")
        state = (
            "Parcial"
            if read and (errors or pending)
            else "Falha"
            if errors
            else "Concluída"
            if read
            else "Concluída sem resultados"
        )
        executions.append(
            {
                "Fonte": channel,
                "URLs encontradas": len(urls),
                "Lotes lidos": len(read),
                "Erros": len(errors),
                "Início": started,
                "Fim": agora(),
                "Situação": state,
                "Detalhes": "\n".join(errors + pending),
                "Pendências": len(pending),
                "Parada": getattr(source, "parada", ""),
                **getattr(getattr(source, "api", None), "metrics", {}),
                **getattr(source, "metrics", {}),
                **{k: http.metrics[k] - before[k] for k in http.metrics},
            }
        )
        event(
            "source.collection.finished",
            source=name,
            count=len(read),
            outcome="partial" if errors or pending else "success",
            level="WARNING" if errors else "INFO",
        )
        print(
            f"[{channel}] {state}: {len(read)} detalhes, {len(errors)} erros, {len(pending)} pendências"
        )
    if args.triangular and args.anuncios_via_editais_max:
        from .descoberta import anuncios

        extra, avisos = anuncios(
            publicacoes,
            [l.url for l in candidates],
            http,
            args.anuncios_via_editais_max,
        )
        for lot in extra:
            evidenciar_anuncio(lot)
        candidates.extend(extra)
        executions.append(
            {
                "Fonte": "Anúncios via editais",
                "Lotes lidos": len(extra),
                "Erros": len(avisos),
                "Detalhes": "\n".join(avisos),
                "Situação": "Parcial" if avisos else "Concluída",
            }
        )
    counters = {
        k: 0 for k in ("PDF", "PDF erros", "DJEN", "DJEN erros", "TJSP", "TJSP erros")
    }
    started = agora()
    from .prioridade import ordem

    candidates.sort(key=ordem)
    for index, lot in enumerate(candidates):
        _enriquecer(lot, http, args, services, counters, publicacoes)
        if (index + 1) % 10 == 0:
            print(
                f"[Qualificação] {index + 1}/{len(candidates)} candidatos processados"
            )
    tjsp_retry_summary = {}
    if args.tjsp and services.get("tjsp"):
        tjsp_retry_summary = services["tjsp"].finalizar_captchas()
    for key in ("PDF", "DJEN", "TJSP"):
        if (
            key == "PDF"
            and args.sem_pdf
            or key == "DJEN"
            and not args.djen
            or key == "TJSP"
            and not args.tjsp
        ):
            continue
        retry_detail = ""
        retry_pendencias = 0
        retry_erros = 0
        if key == "TJSP" and tjsp_retry_summary:
            retry_pendencias = tjsp_retry_summary["pendentes"]
            retry_erros = tjsp_retry_summary["falhas_apos_captcha"]
            retry_detail = (
                f"TJSP: {tjsp_retry_summary['captchas_detectados']} CAPTCHAs detectados; "
                f"{retry_pendencias} pendentes de conferência manual, sem repetição automática."
            )
        executions.append(
            {
                "Fonte": key,
                "Lotes lidos": counters[key],
                "Erros": counters[key + " erros"] + retry_erros,
                "Detalhes": retry_detail
                or (
                    f"Buscas por código Mega no DJEN: {len(services.get('buscas_por_lote', {}))}"
                    if key == "DJEN" and services.get("buscas_por_lote")
                    else ""
                ),
                "Pendências": retry_pendencias,
                "Início": started,
                "Fim": agora(),
                "Situação": "Parcial"
                if counters[key + " erros"] or retry_pendencias or retry_erros
                else "Concluída"
                if counters[key]
                else "Concluída sem resultados",
            }
        )
    for lot in candidates:
        aplicar_legado(lot, manual.get(lot.processo))
        aplicar(lot, revisions)
    explicit_links = {l.edital_conferido for l in candidates if l.edital_conferido}
    candidates = [
        l
        for l in candidates
        if not (l.canal_coleta == "DJEN / Editais" and l.url in explicit_links)
    ]
    groups, uncertain = deduplicar(candidates)
    eligible = []
    review = []
    discarded = []
    for group, is_uncertain in [(g, False) for g in groups] + [
        ([l], True) for l in uncertain
    ]:
        lot = consolidar(group)
        record = manual.get(lot.processo)
        aplicar_legado(lot, record)
        aplicar(lot, revisions)
        from .reconciliacao import reconciliar

        reconciliar(lot, agora())
        decision = avaliar(lot, hoje=agora().date())
        decision = revalidar(lot, decision)
        if is_uncertain and decision.status != "Descartado":
            decision = Decisao(
                "Revisar",
                list(
                    dict.fromkeys(
                        [
                            *decision.motivos,
                            "Identidade do bem não confirmada para deduplicação",
                        ]
                    )
                ),
            )
        if not is_uncertain:
            aplicar_historico(
                lot, decision, exclusoes_anteriores, revogacoes_anteriores
            )
        if decision.status == "Elegível":
            eligible.append((lot, decision, record))
        elif decision.status == "Revisar":
            review.append((lot, decision, record))
        else:
            discarded.append((lot, decision))
    salvar_historico(arquivo_historico, revogacoes_anteriores)
    for item in executions:
        item.update(
            {
                "Elegíveis": sum(
                    l.canal_coleta == item["Fonte"] for l, _, _ in eligible
                ),
                "Revisão": sum(l.canal_coleta == item["Fonte"] for l, _, _ in review),
                "Descartados": sum(
                    l.canal_coleta == item["Fonte"] for l, _ in discarded
                ),
            }
        )
    from .qualificacao import exportar_operacional

    exportar_operacional(args.saida, eligible, review, discarded, executions, manual)
    from .auditoria import gerar_auditoria

    gerar_auditoria(
        Path(args.saida).with_suffix(""),
        candidatos=candidates,
        grupos=groups,
        mapeados=eligible,
        revisoes=review,
        descartados=discarded,
        execucoes=executions,
    )
    criar_planilha(
        args.saida, eligible, review, discarded, executions, template=args.template
    )
    if not args.sem_checklist_pdf:
        from scripts.gerar_checklists_pdf import generate as gerar_checklists_pdf

        pdf_path = Path(args.saida).with_suffix("") / "checklists_preliminares.pdf"
        cases_count, pdf_pages = gerar_checklists_pdf(
            Path(args.saida), Path(args.saida).with_suffix(""), pdf_path
        )
        print(
            f"Checklists PDF: {pdf_path.resolve()} | processos: {cases_count} | páginas: {pdf_pages}"
        )
    print(f"Planilha: {Path(args.saida).resolve()}")
    print(
        f"Elegíveis: {len(eligible)} | Revisão: {len(review)} | Descartados: {len(discarded)} | Erros: {sum(e['Erros'] for e in executions)}"
    )
    if args.meta_imoveis and len(eligible) < args.meta_imoveis:
        print(
            f"Meta não atingida: {len(eligible)}/{args.meta_imoveis} imóveis elegíveis; "
            "consulte a fila e as fontes com falha."
        )
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
