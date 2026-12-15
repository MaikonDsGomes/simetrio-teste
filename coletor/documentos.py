"""PDF/OCR com referências por página e extração conservadora de editais."""

import hashlib
import json
import re
from datetime import datetime
from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path
import pymupdf
from .evidencias import registrar
from .modelos import Praca

CNJ = re.compile(r"\b\d{7}-\d{2}\.\d{4}\.\d\.\d{2}\.\d{4}\b")
DATA = r"(\d{2}/\d{2}/\d{4})\s*(?:[àa]s|pelas)\s*(\d{1,2}[:h]\d{2})"
DINHEIRO = r"R\$\s*([\d.]+,\d{2})"
ETAPA = r"\b([1-9])[ºª°oa]?\s*(?:leil[ãa]o|pra[çc]a)\b"
DATA_CALENDARIO = r"(\d{2}/\d{2}/\d{4})\s*,?\s*(?:[àa]s|pelas|a partir das)\s*(\d{1,2})\s*[:h]\s*(\d{2})"


def base_avaliacao(text):
    if re.search(
        r"VALOR DA AVALIAÇÃO (?:DE|DA) (?:[\d,.]+%|FRAÇÃO|PARTE IDEAL)", text, re.I
    ):
        return []
    updated = list(
        re.finditer(
            r"ATUALIZA[ÇC][ÃA]O DO VALOR DA AVALIA[ÇC][ÃA]O (?:DO BEM)?\s*:\s*"
            + DINHEIRO,
            text,
            re.I,
        )
    )
    if len(updated) == 1:
        return updated
    return list(
        re.finditer(
            r"VALOR D[AE] AVALIA[ÇC][ÃA]O\s*(?:DO (?:BEM(?: IMÓVEL)?|IMÓVEL))?\s*:\s*"
            + DINHEIRO,
            text,
            re.I,
        )
    )


def valor_br(value):
    return Decimal(value.replace(".", "").replace(",", "."))


def extrair_pdf(path, *, ocr=True, tessdata=None, max_paginas=150):
    path = Path(path)
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    target = path.with_suffix(".texto.json")
    if target.exists():
        old = json.loads(target.read_text(encoding="utf-8"))
        # An OCR-unavailable result may be retried after language data installation.
        if old.get("sha256") == digest and not any(
            p.get("erro") for p in old["paginas"]
        ):
            return old
    result = {
        "arquivo": str(path),
        "sha256": digest,
        "paginas": [],
        "limite": max_paginas,
    }
    with pymupdf.open(path) as doc:
        if doc.needs_pass:
            raise ValueError("PDF protegido por senha; revisão manual necessária")
        result["total_paginas"] = len(doc)
        for index in range(min(len(doc), max_paginas)):
            page = doc[index]
            text = page.get_text("text", sort=True)
            method, error = "texto", ""
            if len(re.sub(r"\W", "", text)) < 30:
                method = "OCR necessário"
                if ocr:
                    try:
                        tp = page.get_textpage_ocr(
                            language="por+eng", dpi=200, full=True, tessdata=tessdata
                        )
                        text = page.get_text(textpage=tp)
                        method = "OCR"
                    except Exception as exc:
                        error = f"OCR indisponível: {type(exc).__name__}: {exc}"
            result["paginas"].append(
                {"pagina": index + 1, "metodo": method, "texto": text, "erro": error}
            )
        result["truncado"] = len(doc) > max_paginas
    target.write_text(
        json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    return result


def _texto(doc):
    return " ".join(re.sub(r"\s+", " ", p["texto"]) for p in doc["paginas"])


def calendario_explicito(text):
    """Reconhece calendários corridos do DJEN e exige vínculo do preço à etapa."""
    titulacao = re.compile(
        rf"(?:{ETAPA}|\b(?:pra[çc]a|leil[ãa]o) [úu]nic[ao]\b)\s*[,–:-]?\s*"
        r"(?=(?:De\s+)?\d{2}/\d{2}/\d{4}|(?:que\s+)?(?:come[çc]a|ter[áa] in[íi]cio|"
        r"iniciar[áa]|(?:se )?encerr(?:a|ar[áa])\b|imediatamente|ser[áa] realizad[ao]))",
        re.I,
    )
    etapas = list(titulacao.finditer(text))
    if not etapas:
        return []
    numeros = [int(match[1] or 1) for match in etapas]
    if len(set(numeros)) != len(numeros):
        return []
    valores_base = base_avaliacao(text)
    if not valores_base:
        valores_base = list(
            re.finditer(
                r"\bAVALIA[ÇC][ÃA]O TOTAL DO IM[ÓO]VEL(?: ATUALIZADA)?\s*[:\-]?\s*"
                + DINHEIRO,
                text,
                re.I,
            )
        )
    base_requer_atualizacao = re.search(
        r"(?:ser[áa]|dever[áa] ser) atualizad[ao].{0,65}(?:aliena[çc][ãa]o|leil[ãa]o|hasta|pra[çc]a)",
        text,
        re.I,
    )
    etapas_descritas = {int(m[1]) for m in re.finditer(ETAPA, text, re.I)}
    resultado = []
    for index, (match, numero) in enumerate(zip(etapas, numeros)):
        fim = etapas[index + 1].start() if index + 1 < len(etapas) else len(text)
        bloco = text[match.start() : fim][:1600]
        datas = list(re.finditer(DATA_CALENDARIO, bloco, re.I))
        data = None
        trecho_data = ""
        if datas:
            encerramento = re.search(
                r"(?:termina|encerramento|encerrar[áa]|se encerra|encerrando[- ]se|finaliza|at[ée])"
                r"[^.;]{0,55}?" + DATA_CALENDARIO,
                bloco,
                re.I,
            )
            ultima = encerramento or (
                datas[0]
                if len(datas) == 1
                and not re.search(
                    r"\bin[íi]cio|\bcome[çc]a|\biniciar",
                    bloco[: datas[0].start()],
                    re.I,
                )
                else None
            )
            if ultima:
                try:
                    data = datetime.strptime(
                        f"{ultima[1]} {ultima[2]}:{ultima[3]}", "%d/%m/%Y %H:%M"
                    )
                    trecho_data = bloco[: ultima.end()]
                except ValueError:
                    pass
        expresso = re.findall(
            r"(?:lance|valor|pre[çc]o)\s+m[íi]nimo\s*(?:de|:)?\s*"
            r"(?:(?:lance|valor|pre[çc]o)\s+m[íi]nimo\s*:\s*)?" + DINHEIRO,
            bloco,
            re.I,
        )
        minimo = valor_br(expresso[0]) if len(expresso) == 1 else None
        regra = ""
        if minimo is None and not expresso and len(valores_base) == 1:
            percentual = r"(?:igual ou superior a|igual ou acima de|m[íi]nimo de|n[ãa]o inferior a)\s*([\d,]+)\s*%\s*(?:do valor d[ae]|da)\s*avalia[çc][ãa]o"
            # Conditions may follow the whole calendar. In that case require the round in the condition.
            regra_rotulada = re.findall(
                percentual
                + rf"\s*(?:\(|em\s+|na\s+){numero}[ºª°oa]?\s*(?:pra[çc]a|leil[ãa]o)\b",
                text,
                re.I,
            )
            regra_local = re.findall(
                percentual,
                re.split(
                    r"CONDI[ÇC][ÕO]ES\s+DE\s+VENDA", bloco, maxsplit=1, flags=re.I
                )[0],
                re.I,
            )
            valores = set(regra_rotulada + regra_local)
            if (
                len(valores) == 1
                and not base_requer_atualizacao
                and not re.search(r"avalia[çc][ãa]o atualizada", bloco, re.I)
            ):
                percent = Decimal(next(iter(valores)).replace(",", "."))
                if 0 < percent <= 100:
                    base = valor_br(valores_base[0][1])
                    minimo = (base * percent / 100).quantize(
                        Decimal("0.01"), rounding=ROUND_HALF_UP
                    )
                    regra = f"{valores_base[0][0]}; {percent}% = R$ {minimo}"
        resultado.append(
            (
                Praca(numero, data, minimo),
                trecho_data or bloco,
                bloco if expresso else regra,
            )
        )
    # Preserve subsequent rounds even when the text lacks a clear schedule for them.
    for numero in sorted(n for n in etapas_descritas if n > max(numeros)):
        resultado.append((Praca(numero), "", ""))
    return resultado


def aplicar_calendario(lote, calendario, evidence):
    anterior = lote.ultima_praca
    novas = [praca for praca, _, _ in calendario]
    declaradas = {praca.numero for praca in novas}
    for praca in lote.pracas:
        if praca.numero not in declaradas:
            novas.append(
                Praca(praca.numero) if praca.numero > max(declaradas) else praca
            )
            lote.pendencias.append(
                f"Praça {praca.numero} do anúncio não localizada no edital; confirmar etapas"
            )
    ultima = max(novas, key=lambda p: p.numero)
    if (
        anterior
        and anterior.numero == ultima.numero
        and (
            (
                anterior.minimo is not None
                and ultima.minimo is not None
                and anterior.minimo != ultima.minimo
            )
            or (anterior.data and ultima.data and anterior.data != ultima.data)
        )
    ):
        lote.divergencia_critica = True
        lote.pendencias.append("Divergência de última praça entre edital e anúncio")
    lote.pracas = novas
    for praca, trecho_data, trecho_minimo in calendario:
        evidence(
            f"praca:{praca.numero}",
            str(praca),
            f"{trecho_data} {trecho_minimo}".strip(),
        )
        if praca is ultima:
            if praca.minimo is not None:
                evidence("minimo_ultima", praca.minimo, trecho_minimo)
            if praca.data:
                evidence("data_ultima", praca.data.isoformat(), trecho_data)


def analisar_edital_texto(lote, texto, url, *, fonte, data_ato="", consultado_em=None):
    doc = {
        "arquivo": "",
        "paginas": [{"pagina": None, "metodo": "texto da publicação", "texto": texto}],
    }
    analisar_edital(
        lote, doc, url, fonte=fonte, data_ato=data_ato, consultado_em=consultado_em
    )


def analisar_edital(lote, doc, url, *, fonte=None, data_ato="", consultado_em=None):
    """Aplica campos inequívocos; múltiplos bens/valores exigem conferência."""
    text = _texto(doc).translate(str.maketrans("‐‑‒–−", "-----"))
    text = re.sub(r"(\d{7}-)\s+(\d{2}\.)", r"\1\2", text)
    if any(p["metodo"] == "OCR" for p in doc["paginas"]):
        lote.pendencias.append(
            "Documento lido por OCR: confirmar valores e campos antes de aplicar"
        )
        for page in doc["paginas"]:
            registrar(
                lote,
                "checklist:Leitura OCR",
                page["texto"],
                url=url,
                documento=doc["arquivo"],
                pagina=page["pagina"],
                metodo="OCR",
                tipo_ato="Edital",
                estado="Pendente",
                trecho=page["texto"][:2000],
            )
        return
    cnjs = list(dict.fromkeys(CNJ.findall(text)))
    lotes = set(re.findall(r"\bLOTE\s*(?:N[º°.]?\s*)?(\d+[A-Z]?)\s*[:)\-]", text, re.I))
    if len(lotes) > 1:
        lote.pendencias.append(
            "Edital com vários lotes: associar manualmente os campos ao bem"
        )
        return
    if lote.processo and cnjs and lote.processo not in cnjs:
        lote.divergencia_critica = True
        lote.pendencias.append("CNJ do edital difere do anúncio")
        return
    if not lote.processo and len(cnjs) == 1:
        lote.processo = cnjs[0]

    def evidence(campo, value, snippet):
        page = next(
            (
                p
                for p in doc["paginas"]
                if re.sub(r"\s+", " ", snippet[:50]).casefold()
                in re.sub(r"\s+", " ", p["texto"]).casefold()
            ),
            None,
        )
        registrar(
            lote,
            campo,
            value,
            fonte=fonte,
            url=url,
            trecho=snippet,
            pagina=page["pagina"] if page else None,
            documento=doc["arquivo"],
            tipo_ato="Edital",
            data_ato=data_ato,
            metodo=page["metodo"] if page else "texto multipágina",
            estado="Pendente"
            if any(p["metodo"] == "OCR" for p in doc["paginas"])
            else "Identificado",
            consultado_em=consultado_em
            or (
                datetime.fromtimestamp(Path(doc["arquivo"]).stat().st_mtime).isoformat()
                if doc["arquivo"]
                else None
            ),
        )

    if lote.processo and lote.processo in cnjs:
        evidence("processo", lote.processo, lote.processo)
    classes = re.findall(
        r"(?:A[çc][ãa]o(?: de)?\s*[:\s]\s*|classe(?:/assunto)?\s*[:\s]\s*|expedido n[oa]\s+)(Execu[çc][ãa]o (?:de T[íi]tulo Extrajudicial|Fiscal)|Cumprimento(?: Provis[óo]rio| Definitivo)? de Senten[çc]a)",
        text,
        re.I,
    )
    if len(set(c.casefold() for c in classes)) == 1:
        lote.classe = classes[0]
        evidence("classe", lote.classe, lote.classe)
    polo = re.search(
        r"(?:\b(?:EXEQUENTE|REQUERENTE|AUTOR)\s*:\s*|\bmovid[ao] por\s+)"
        r"([^:;]{3,220}?)(?=\s+(?:em face de|contra|executad[oa]s?|requerid[oa]s?|r[ée]u|processo|CPF|CNPJ)\b)",
        text,
        re.I,
    )
    if polo and polo[1].strip(" ,.(.-"):
        nome = polo[1].strip(" ,.(.-")
        if not lote.autor:
            lote.autor = nome
        evidence("autor", nome, polo[0])
    if re.search(r"ALIENA[ÇC][ÃA]O FIDUCI[ÁA]RIA|leil[ãa]o extrajudicial", text, re.I):
        # Mere legal citations are not enough to establish the auction regime.
        lote.pendencias.append(
            "Referência fiduciária/extrajudicial no edital: confirmar natureza"
        )
    elif re.search(
        r"por este Ju[íi]zo|Ju[íi]zo Comitente|leil[ãa]o judicial|pra[çc]a judicial",
        text,
        re.I,
    ):
        lote.natureza = "Judicial"
        evidence(
            "natureza",
            lote.natureza,
            re.search(
                r".{0,30}(?:por este Ju[íi]zo|Ju[íi]zo Comitente|leil[ãa]o judicial|pra[çc]a judicial).{0,60}",
                text,
                re.I,
            )[0],
        )

    registrations = list(
        re.finditer(
            r"Matriculad[oa]\s+no\s+((?:\d+[º°]?\s*)?CRI de\s+[^.;]{2,70}?)\s+sob\s+o\s+n[º°.]?\s*([\d.]+)",
            text,
            re.I,
        )
    )
    if len(registrations) == 1:
        match = registrations[0]
        lote.cartorio, lote.matricula = match[1].strip(), match[2].rstrip(".")
        evidence("matricula", lote.matricula, match[0])
        evidence("cartorio", lote.cartorio, match[0])
    elif not lote.matricula:
        registro = list(
            re.finditer(
                r"\bmatr[íi]cula(?:\(S\))?\s*:?\s*(?:n[º°.]?\s*)?([\d.]+)\s+(?:d[oa]|n[oa])\s+((?:\d+[º°]?\s*)?CRI\s+de\s+[\wÀ-ÿ -]+?(?:/\s*[A-Z]{2}|(?=[,.;])))",
                text,
                re.I,
            )
        )
        if len(registro) == 1:
            match = registro[0]
            lote.matricula, lote.cartorio = match[1].rstrip("."), match[2].strip()
            evidence("matricula", lote.matricula, match[0])
            evidence("cartorio", lote.cartorio, match[0])
        mats = list(
            dict.fromkeys(
                re.findall(r"Matr[íi]cula\s*(?:n[º°.]?\s*)?([\d.]+)", text, re.I)
            )
        )
        if not lote.matricula and len(mats) == 1:
            lote.matricula = mats[0].rstrip(".")
            evidence("matricula", lote.matricula, "Matrícula " + mats[0])

    obj = re.search(
        r"(?:objeto (?:do leil[ãa]o|ofertado)|aliena[çc][ãa]o d[eo])\s*[:\-]?\s*(im[óo]vel inteiro|totalidade do im[óo]vel|fra[çc][ãa]o ideal de [\d,.]+%|direitos (?:aquisitivos|sobre [^.;]{3,100}))",
        text,
        re.I,
    )
    if obj:
        lote.objeto = obj[1]
        evidence("objeto", lote.objeto, obj[0])
    else:
        explicit = re.search(
            r"DESCRI[ÇC][ÃA]O\s*:\s*((?:OS\s+)?DIREITOS (?:AQUISITIVOS|SOBRE)[^.;]{3,180}|(?:A\s+)?PARTE IDEAL DE [\d,.]+\s*%[^.;]{0,150})",
            text,
            re.I,
        )
        if explicit:
            lote.objeto = explicit[1].strip()
            evidence("objeto", lote.objeto, explicit[0])
        else:
            commercial = re.search(
                r"DESCRIÇÃO COMERCIAL\s*:\s*(.{5,600}?)(?=\s+(?:DO LOCAL|LOCALIZAÇÃO|VALOR|MATRÍCULA|ÔNUS|DÉBITOS)\b)",
                text,
                re.I,
            )
            if commercial:
                lote.objeto = commercial[1].strip()
                evidence("objeto", lote.objeto, commercial[0])
    municipality = re.search(
        r"Município(?: e Comarca)? de ([\wÀ-ÿ -]+?)\s*[-/]\s*SP\b", text, re.I
    )
    if municipality:
        lote.cidade = municipality[1].strip() + "/SP"
        evidence("cidade", lote.cidade, municipality[0])
    if not lote.objeto:
        bem = re.search(
            r"\bBEM\s*:\s*(.{10,1800}?)(?=\s+(?:Matr[íi]cula|Contribuinte|Valor de avalia[çc][ãa]o|Obs\.:))",
            text,
            re.I,
        )
        if bem:
            lote.objeto = bem[1].strip()
            evidence("objeto", lote.objeto, bem[0])

    # Qualifying facts are retained as excerpts, never treated as legal conclusions.
    patterns = {
        "Penhora": r".{0,80}\bpenhora\b.{0,250}",
        "Avaliação citada": r".{0,40}(?:valor da avalia[çc][ãa]o|avalia[çc][ãa]o homologada).{0,220}",
        "Débitos do bem": r".{0,40}(?:d[ée]bitos? de IPTU|d[ée]bitos? condominiais).{0,200}",
        "Ocupação": r".{0,30}im[óo]vel ocupado.{0,140}",
        "Efeito suspensivo": r".{0,60}efeito suspensivo.{0,220}",
        "Último valor homologado": r".{0,80}(?:homolog[oa][^.;]{0,60}(?:c[áa]lculo|d[ée]bito)|(?:d[ée]bito|c[áa]lculo)[^.;]{0,60}homologad).{0,220}",
        "Cessões": r".{0,70}(?:cess[ãa]o de cr[ée]dito|cession[áa]ri[oa]).{0,220}",
    }
    for field, pattern in patterns.items():
        for match in list(re.finditer(pattern, text, re.I))[:5]:
            evidence("checklist:" + field, match[0], match[0])

    stages = list(
        re.finditer(r"\b([123])[ºª°oa]?\s*(?:Leil[ãa]o|Pra[çc]a)", text, re.I)
    )
    # Only use the DO LEILÃO section, bounded before payment boilerplate.
    sec = re.search(
        r"DO LEIL[ÃA]O\s*:\s*(.+?)(?=DOS PAGAMENTOS|CONDI[ÇC][ÕO]ES DE VENDA|DO CONDUTOR|$)",
        text,
        re.I,
    )
    if not sec:
        single = re.search(
            r"DA\s+ALIENA[ÇC][ÃA]O POR INICIATIVA PARTICULAR\s*:\s*(.+?)(?=CONDI[ÇC][ÕO]ES DE VENDA|DO CONDUTOR|$)",
            text,
            re.I,
        )
        valuations = base_avaliacao(text)
        if single and len(valuations) == 1:
            dates = re.findall(DATA, single[1], re.I)
            percent = re.search(
                r"pre[çc]o m[íi]nimo.{0,50}?(\d+(?:,\d+)?)%\s*da\s*avalia[çc][ãa]o",
                single[1],
                re.I,
            )
            if dates and percent:
                base = valor_br(valuations[0][1])
                minimum = (base * Decimal(percent[1].replace(",", ".")) / 100).quantize(
                    Decimal("0.01"), rounding=ROUND_HALF_UP
                )
                date = datetime.strptime(
                    dates[-1][0] + " " + dates[-1][1].replace("h", ":"),
                    "%d/%m/%Y %H:%M",
                )
                lote.pracas = [Praca(1, date, minimum)]
                calculation = f"{base} x {percent[1]}% = {minimum}; {valuations[0][0]}; {single[0]}"
                evidence("minimo_ultima", minimum, calculation)
                evidence("data_ultima", date.isoformat(), single[0])
                lote.qualificacao["calculo_minimo"] = calculation
                return
        calendario = calendario_explicito(text)
        if calendario:
            aplicar_calendario(lote, calendario, evidence)
            return
        lote.pendencias.append(
            "Etapa única/proposta judicial: confirmar mínimo e encerramento no edital"
        )
        return
    section = sec[1]
    stage_matches = list(
        re.finditer(r"\b([123])[ºª°oa]?\s*(?:Leil[ãa]o|Pra[çc]a)", section, re.I)
    )
    if not stage_matches and stages:
        # Some notices put the actual schedule under a separate heading.
        schedule = re.search(
            r"\b1[ºª°oa]?\s*(?:Leilão|Praça)\s+(?:terá início|que terá início).+?(?=CONDIÇÕES DE VENDA|DOS PAGAMENTOS|$)",
            text,
            re.I,
        )
        if schedule:
            section = schedule[0]
            stage_matches = list(
                re.finditer(r"\b([123])[ºª°oa]?\s*(?:Leilão|Praça)", section, re.I)
            )
    if not stage_matches:
        calendario = calendario_explicito(text)
        if calendario:
            aplicar_calendario(lote, calendario, evidence)
            return
        lote.pendencias.append(
            "Edital sem praças numeradas: preencher etapa única com evidência"
        )
        return
    valuations = base_avaliacao(text)
    new_rounds = []
    for i, match in enumerate(stage_matches):
        number = int(match[1])
        block = section[
            match.start() : stage_matches[i + 1].start()
            if i + 1 < len(stage_matches)
            else len(section)
        ]
        clock_block = re.sub(
            r"\b(\d{1,2})h\s+e\s+(\d{1,2})min\b",
            lambda m: f"{m[1]}:{int(m[2]):02}",
            block,
            flags=re.I,
        )
        dates = re.findall(DATA, clock_block, re.I)
        date = (
            datetime.strptime(
                dates[-1][0] + " " + dates[-1][1].replace("h", ":"), "%d/%m/%Y %H:%M"
            )
            if dates
            else None
        )
        if date is None:
            lote.pendencias.append(
                f"Data da praça {number} não determinada inequivocamente"
            )
        amounts = re.findall(DINHEIRO, block)
        minimum = valor_br(amounts[0]) if len(amounts) == 1 else None
        calculation = ""
        if minimum is None and len(valuations) == 1:
            if number == 1 and re.search(
                r"igual ao (?:valor de |da )avalia[çc][ãa]o", block, re.I
            ):
                minimum = valor_br(valuations[0][1])
                calculation = valuations[0][0]
            elif number > 1:
                percent = re.search(
                    r"(?:igual ou acima de|m[íi]nimo de|não inferior a)\s*(\d+(?:,\d+)?)%\s*(?:do valor d[ae] |da )?avalia[çc][ãa]o",
                    block,
                    re.I,
                )
                if percent and (
                    "atualizada" not in block.casefold()
                    or "ATUALIZA" in valuations[0][0].upper()
                ):
                    base = valor_br(valuations[0][1])
                    factor = Decimal(percent[1].replace(",", ".")) / 100
                    minimum = (base * factor).quantize(
                        Decimal("0.01"), rounding=ROUND_HALF_UP
                    )
                    calculation = f"{base} x {factor} = {minimum}. Base: {valuations[0][0]}. Regra: {percent[0]}"
        if minimum is None:
            lote.pendencias.append(
                f"Mínimo da praça {number} não determinado inequivocamente"
            )
        new_rounds.append(Praca(number, date, minimum))
        evidence("praca:" + str(number), str(new_rounds[-1]), block + " " + calculation)
    if new_rounds and len({p.numero for p in new_rounds}) == len(new_rounds):
        declared = {p.numero for p in new_rounds}
        for old in lote.pracas:
            if old.numero not in declared:
                # Preserve the stage, but never attribute its old values to an
                # edict that does not describe it. A later missing stage blocks
                # selection until the discrepancy is confirmed.
                new_rounds.append(
                    Praca(old.numero) if old.numero > max(declared) else old
                )
                lote.pendencias.append(
                    f"Praça {old.numero} do anúncio não localizada no edital; confirmar etapas"
                )
        previous = lote.ultima_praca
        last = max(new_rounds, key=lambda p: p.numero)
        if (
            previous
            and previous.numero == last.numero
            and (
                previous.minimo is not None
                and last.minimo is not None
                and previous.minimo != last.minimo
                or previous.data
                and last.data
                and previous.data != last.data
            )
        ):
            lote.divergencia_critica = True
            lote.pendencias.append("Divergência de última praça entre edital e anúncio")
        lote.pracas = new_rounds
        proof = next(
            (
                e["trecho"]
                for e in reversed(lote.evidencias)
                if e["campo"] == f"praca:{last.numero}"
            ),
            section,
        )
        evidence("minimo_ultima", last.minimo, proof)
        if last.data:
            evidence("data_ultima", last.data.isoformat(), proof)
