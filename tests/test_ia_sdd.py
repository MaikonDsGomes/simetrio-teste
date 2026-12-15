import copy
import json
from decimal import Decimal
from types import SimpleNamespace
from urllib.parse import parse_qs, urlsplit

import pymupdf
import pytest
from openpyxl import Workbook, load_workbook

from coletor.fontes.zuk_site import ZukSite
from coletor.ia.cliente import ClienteAnalise
from coletor.ia.contrato import DESCONHECIDO, esperados, validar
from coletor.ia.dossies import montar
from coletor.ia.execucao import executar
from coletor.ia.modelos import Analise
from coletor.pipeline import Configuracao, main

CNJ = "1002406-51.2020.8.26.0268"


@pytest.fixture
def dossier():
    return {
        "id": CNJ,
        "processo": CNJ,
        "hash": "hash-original",
        "data_referencia": "2026-12-14",
        "imoveis": [{"id": "a", "url": "https://exemplo.br/a", "grupo": "mapeados"}],
        "limitacoes": [],
        "qualificacao": [],
        "evidencias": {
            "e1": {
                "valor": "Valor R$ 2.100.000,00",
                "trecho": "Valor R$ 2.100.000,00",
                "bem": "https://exemplo.br/a",
                "campo": "minimo_ultima",
            }
        },
    }


def analysis(d):
    return {
        "caso_id": d["id"],
        "resumo": [],
        "controversias": [],
        "pendencias": [],
        "diligencias": [],
        "checklist": [
            dict(
                **k,
                resposta=DESCONHECIDO,
                estado=DESCONHECIDO,
                evidencias=[],
                trechos=[],
                justificativa_na=None,
            )
            for k in esperados(d)
        ],
    }


def fake_client(value=None, status="completed", error=None, usage=None):
    class Responses:
        calls = 0

        def generate_content(self, **kwargs):
            self.calls += 1
            assert kwargs["config"].response_mime_type == "application/json"
            assert kwargs["config"].response_json_schema == Analise.model_json_schema()
            assert kwargs["config"].tools == []
            if error:
                raise error
            return SimpleNamespace(
                candidates=[
                    SimpleNamespace(
                        finish_reason="STOP" if status == "completed" else "MAX_TOKENS"
                    )
                ],
                text=value.model_dump_json() if value else None,
                usage_metadata=usage,
            )

    models = Responses()
    return SimpleNamespace(models=models, responses=models)


def config(**kwargs):
    return dict(
        modelo="modelo-teste",
        precos_usd_milhao={"entrada": 1, "saida": 1},
        limite_usd=2,
        max_tokens_saida=2000,
        retentativas=0,
        **kwargs,
    )


def test_chave_ausente_nao_chama_api(monkeypatch, tmp_path, dossier):
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    c = ClienteAnalise(config(), tmp_path)
    assert c.analisar(dossier)["estado"] == "pendente_chave"
    assert c.ledger["tentativas"] == 0
    assert (tmp_path / "analises_ia/consumo.json").exists()


def test_cache_validado_e_retomada_sem_segunda_chamada(tmp_path, dossier):
    fake = fake_client(Analise.model_validate(analysis(dossier)))
    c = ClienteAnalise(config(), tmp_path, fake)
    result = c.analisar(dossier)
    assert result["estado"] == "concluida", result["mensagem"]
    resumed = ClienteAnalise(config(), tmp_path, fake)
    assert resumed.analisar(dossier)["cache"] is True
    assert fake.responses.calls == 1


def test_orcamento_zero_impede_chamada(tmp_path, dossier):
    fake = fake_client()
    cfg = config()
    cfg["limite_usd"] = 0
    assert (
        ClienteAnalise(cfg, tmp_path, fake).analisar(dossier)["estado"]
        == "pendente_orcamento"
    )
    assert fake.responses.calls == 0


def test_falha_reserva_custo_e_preserva_limite_na_retomada(tmp_path, dossier):
    fake = fake_client(error=RuntimeError("segredo-nao-deve-ser-publicado"))
    cfg = config(max_requisicoes=1)
    c = ClienteAnalise(cfg, tmp_path, fake)
    result = c.analisar(dossier)
    assert result["estado"] == "erro_api"
    assert "segredo" not in result["mensagem"]
    assert Decimal(c.ledger["reservado_usd"]) > 0
    assert (
        ClienteAnalise(cfg, tmp_path, fake).analisar(dossier)["estado"]
        == "pendente_orcamento"
    )
    assert fake.responses.calls == 1


@pytest.mark.parametrize("status", ["incomplete", "completed"])
def test_recusa_ou_incompleta_nao_publicada(status, tmp_path, dossier):
    fake = fake_client(status=status)
    assert (
        ClienteAnalise(config(), tmp_path, fake).analisar(dossier)["estado"]
        == "resposta_incompleta_ou_recusada"
    )


@pytest.mark.parametrize(
    "defect",
    [
        "referencia",
        "valor",
        "trecho",
        "outro_bem",
        "duplicado",
        "faltante",
        "outro_caso",
        "na",
    ],
)
def test_rejeita_respostas_sem_suporte(dossier, defect):
    a = analysis(dossier)
    r = next(x for x in a["checklist"] if x["bem_id"])
    r.update(
        resposta="R$ 2.100.000,00",
        estado="Identificado",
        evidencias=["e1"],
        trechos=["Valor R$ 2.100.000,00"],
    )
    if defect == "referencia":
        r["evidencias"] = ["inexistente"]
    if defect == "valor":
        r["resposta"] = "R$ 9.000.000,00"
    if defect == "trecho":
        r["trechos"] = ["Informação inventada"]
    if defect == "outro_bem":
        dossier["evidencias"]["e1"]["bem"] = "https://exemplo.br/b"
    if defect == "duplicado":
        a["checklist"].append(copy.deepcopy(r))
    if defect == "faltante":
        a["checklist"].pop()
    if defect == "outro_caso":
        a["caso_id"] = "outro"
    if defect == "na":
        r.update(estado="N/A", resposta="N/A", justificativa_na=None)
    with pytest.raises(ValueError):
        validar(a, dossier)


def fixture_book(tmp_path):
    headers = [
        "Link do lote",
        "Processo (CNJ)",
        "Lote",
        "Imóvel",
        "Lance mínimo da última praça (R$)",
        "Motivo da revisão",
    ]
    wb = Workbook()
    wb.active.title = "Mapeamento"
    wb.active.append(headers)
    wb.active.append(
        ["https://exemplo.br/a", CNJ, "MAPEADO-A", "Casa mapeada", 2000000, ""]
    )
    ws = wb.create_sheet("Revisar")
    ws.append(headers)
    for code, price in [
        ("REVISAO-B", 2100000),
        ("IGUAL-C", 2000000),
        ("SEM-PRECO-D", 9000000),
    ]:
        ws.append(
            [f"https://exemplo.br/{code}", CNJ, code, code, price, "Confirmar natureza"]
        )
    path = tmp_path / "entrada.xlsx"
    wb.save(path)
    raw = [
        {"url": f"https://exemplo.br/{code}", "pracas": stages, "evidencias": []}
        for code, stages in [
            ("a", [{"numero": 1, "minimo": "2000000", "data": "2027-01-10"}]),
            ("REVISAO-B", [{"numero": 1, "minimo": "2100000", "data": "2027-01-10"}]),
            ("IGUAL-C", [{"numero": 1, "minimo": "2000000"}]),
            (
                "SEM-PRECO-D",
                [{"numero": 1, "minimo": "9000000"}, {"numero": 2, "minimo": None}],
            ),
        ]
    ]
    (tmp_path / "evidencias.json").write_text(json.dumps(raw), encoding="utf8")
    return path


def test_recorte_por_ultima_etapa_sem_recuo_e_agrupamento(tmp_path):
    path = fixture_book(tmp_path)
    ds = montar(path, tmp_path)
    assert len(ds) == 1
    assert [a["codigo"] for a in ds[CNJ]["imoveis"]] == ["MAPEADO-A", "REVISAO-B"]


def test_fluxo_pendente_preserva_selecao_e_separa_pdfs(tmp_path, monkeypatch):
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    path = fixture_book(tmp_path)
    result = executar(path, tmp_path, tmp_path / "saida", config())
    assert result["consumo"]["tentativas"] == 0
    assert result["estados"] == {"pendente_chave": 1}
    wb = load_workbook(path)
    assert wb["Mapeamento"].max_row == 2
    assert wb["Revisar"].max_row == 4
    wb.close()
    texts = []
    for name in ["analise_preliminar_mapeados.pdf", "triagem_preliminar_revisao.pdf"]:
        with pymupdf.open(tmp_path / "saida" / name) as pdf:
            texts.append(" ".join(p.get_text() for p in pdf))
    assert "MAPEADO-A" in texts[0] and "REVISAO-B" not in texts[0]
    assert "REVISAO-B" in texts[1] and "MAPEADO-A" not in texts[1]
    assert "IGUAL-C" not in texts[1] and "SEM-PRECO-D" not in texts[1]
    assert "ANÁLISE IA PENDENTE" in texts[0]


def test_config_invalida_e_saida_existente_nao_sobrescrita(tmp_path):
    with pytest.raises(ValueError):
        Configuracao.model_validate({"ia": {"limite_usd": float("nan")}})
    (tmp_path / "arquivo.txt").write_text("preservar")
    with pytest.raises(SystemExit):
        main(["--saida", str(tmp_path)])
    assert (tmp_path / "arquivo.txt").read_text() == "preservar"


def test_zuk_filtro_remove_teto_e_rejeita_host():
    query = parse_qs(
        urlsplit(
            ZukSite.preparar_busca(
                "http://portalzuk.com.br/imoveis?precoInicio=3&precoFim=5"
            )
        ).query
    )
    assert query == {"precoInicio": ["2000000"]}
    with pytest.raises(ValueError):
        ZukSite.preparar_busca("https://outro.br/")


@pytest.mark.parametrize("price", ["R$ 2.300.000,00", "A confirmar"])
def test_zuk_etapa_posterior_preservada_sem_avaliacao(price):
    html = f"""<main><h1>Casa</h1><dl><dt>Processo</dt><dd>{CNJ}</dd>
    <dt>Natureza</dt><dd>Judicial</dd><dt>Status</dt><dd>Aberto para lances</dd></dl>
    <div class="auction-rounds"><p>1ª Praça: 01/02/2027 às 14:00</p><p>R$ 4.000.000,00</p>
    <p>2ª Praça: 15/02/2027 às 14:00</p><p>{price}</p></div>
    <p>Avaliação R$ 5.000.000,00</p><a href="/edital.pdf">Edital</a></main>"""
    lot = ZukSite.parse(
        html, "https://www.portalzuk.com.br/imovel/sp/sao-paulo/casa/123-456"
    )
    assert lot.processo == CNJ and lot.natureza == "Judicial"
    assert lot.ultima_praca.numero == 2
    assert lot.ultima_praca.minimo == (
        Decimal(2300000) if price.startswith("R$") else None
    )
    assert lot.pdfs == ["https://www.portalzuk.com.br/edital.pdf"]


def test_zuk_paginacao_publicada_preserva_minimo(tmp_path):
    class HTTP:
        offline = True
        cache = tmp_path
        force_refresh = True

        def __init__(self):
            self.urls = []

        def get(self, url):
            self.urls.append(url)
            n = len(self.urls)
            html = f'<a href="/imovel/sp/cotia/casa/123-{n}">Lote</a>'
            return html + (
                '<a rel="next" href="?page=2">Próxima</a>' if n == 1 else ""
            ), ""

    http = HTTP()
    assert len(ZukSite(http).listar()) == 2
    assert parse_qs(urlsplit(http.urls[1]).query)["precoInicio"] == ["2000000"]


def test_sem_cnj_preserva_triagem_por_lote(tmp_path):
    path = fixture_book(tmp_path)
    wb = load_workbook(path)
    wb["Revisar"].cell(2, 2).value = ""
    wb.save(path)
    ds = montar(path, tmp_path)
    unidentified = [d for d in ds.values() if not d["processo"]]
    assert len(unidentified) == 1
    assert unidentified[0]["imoveis"][0]["codigo"] == "REVISAO-B"


def test_pipeline_sinaliza_falha_de_fonte_e_preserva_excel(tmp_path, monkeypatch):
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    path = fixture_book(tmp_path)
    raw = path.with_suffix("")
    raw.mkdir()
    (raw / "evidencias.json").write_text(
        (tmp_path / "evidencias.json").read_text(encoding="utf8"), encoding="utf8"
    )
    (raw / "manifesto.json").write_text(
        json.dumps(
            {
                "execucoes": [
                    {
                        "Fonte": "Zuk / Site",
                        "Erros": 1,
                        "Situação": "Falha",
                        "Detalhes": "HTTP 403",
                    }
                ]
            }
        ),
        encoding="utf8",
    )
    out = tmp_path / "execucao"
    assert main(["--somente-analise", str(path), "--saida", str(out)]) == 2
    manifest = json.loads((out / "pipeline_manifesto.json").read_text(encoding="utf8"))
    assert manifest["fontes_com_falhas"][0]["detalhes"] == "HTTP 403"
    assert (out / "mapeamento.xlsx").exists()


def test_pdf_documental_omite_representacao_interna(dossier):
    from coletor.ia.contrato import base_documental

    dossier["qualificacao"] = [
        {
            "secao": "Situação atual",
            "campo": "Leilão anunciado x confirmado",
            "resposta": "Praca(numero=1, minimo=9000000)",
        }
    ]
    assert all("Praca(" not in row["resposta"] for row in base_documental(dossier))


def test_referencia_a_url_e_data_iso_sao_fontes_validas(dossier):
    dossier["evidencias"]["e1"].update(
        url="https://exemplo.br/a",
        fonte="Mega",
        valor="2027-03-09T15:30:00",
        trecho="2027-03-09T15:30:00",
    )
    a = analysis(dossier)
    r = next(x for x in a["checklist"] if x["campo"] == "Link da consulta")
    r.update(
        resposta="https://exemplo.br/a",
        estado="Identificado",
        evidencias=["e1"],
        trechos=["https://exemplo.br/a"],
    )
    r = next(x for x in a["checklist"] if x["campo"] == "Datas de 1ª e 2ª praça")
    r.update(
        resposta="09/03/2027 às 15:30",
        estado="Identificado",
        evidencias=["e1"],
        trechos=["2027-03-09 15:30:00"],
    )
    validar(a, dossier)
    r["resposta"] = "10/03/2027 às 15:30"
    with pytest.raises(ValueError):
        validar(a, dossier)


def test_titulo_incluido_como_anuncio_sem_presumir_penhora(tmp_path):
    path = fixture_book(tmp_path)
    ds = montar(path, tmp_path)
    sources = [e for e in ds[CNJ]["evidencias"].values() if e["campo"] == "imovel"]
    assert any(
        e["valor"] == "Casa mapeada" and e["bem"] == "https://exemplo.br/a"
        for e in sources
    )
    assert all("não comprova penhora" in e["tipo_ato"] for e in sources)


def test_campo_sem_suporte_vira_ausencia_sem_perder_validos(dossier):
    from coletor.ia.contrato import validar_com_ressalvas

    a = analysis(dossier)
    fields = [r for r in a["checklist"] if r["bem_id"]]
    fields[0].update(
        resposta="R$ 2.100.000,00",
        estado="Identificado",
        evidencias=["e1"],
        trechos=["Valor R$ 2.100.000,00"],
    )
    fields[1].update(
        resposta="Dado inventado",
        estado="Identificado",
        evidencias=["e1"],
        trechos=["Trecho inexistente"],
    )
    fixed, warnings = validar_com_ressalvas(a, dossier)
    assert (
        fixed.checklist[a["checklist"].index(fields[0])].resposta == "R$ 2.100.000,00"
    )
    assert fixed.checklist[a["checklist"].index(fields[1])].resposta == DESCONHECIDO
    assert len(warnings) == 1 and warnings[0]["campo"] == fields[1]["campo"]
    validar(fixed, dossier)


def test_sintese_com_preco_exige_bem_id(dossier):
    from coletor.ia.contrato import validar_com_ressalvas

    a = analysis(dossier)
    a["resumo"] = [
        {
            "texto": "Mínimo anunciado R$ 2.100.000,00",
            "evidencias": ["e1"],
            "bem_id": None,
        }
    ]
    with pytest.raises(ValueError):
        validar(a, dossier)
    fixed, warnings = validar_com_ressalvas(a, dossier)
    assert fixed.resumo[0].bem_id == "a" and len(warnings) == 1
    a["resumo"][0]["bem_id"] = "a"
    validar(a, dossier)


def test_sintese_de_varios_imoveis_nao_recebe_escopo_por_supocisao(dossier):
    from coletor.ia.contrato import validar_com_ressalvas

    dossier["imoveis"].append(
        {"id": "b", "url": "https://exemplo.br/b", "grupo": "revisao"}
    )
    dossier["evidencias"]["e2"] = {
        **dossier["evidencias"]["e1"],
        "bem": "https://exemplo.br/b",
    }
    a = analysis(dossier)
    a["resumo"] = [
        {
            "texto": "Mínimos anunciados R$ 2.100.000,00",
            "evidencias": ["e1", "e2"],
            "bem_id": None,
        }
    ]
    fixed, warnings = validar_com_ressalvas(a, dossier)
    assert not fixed.resumo
    assert warnings[0]["motivo"] == "Fato imobiliário sem identificação do bem"
