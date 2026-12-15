import hashlib
import json
from datetime import datetime
from types import SimpleNamespace

from coletor.evidencias import agora
from coletor.fontes.tjsp import TJSP, parse_esaj
from coletor.http import ClienteHTTP
from coletor.modelos import Lote


CNJ = "1094135-22.2016.8.26.0100"


def result(state, *, fields=None, error=None):
    value = {
        "estado": state,
        "url": "https://esaj.tjsp.jus.br/cpopg/search.do",
        "consultado_em": datetime(2026, 12, 15, 12).isoformat(),
        "campos": fields or {},
        "partes": [],
        "movimentos": [],
        "recursos": [],
    }
    if error:
        value["erro"] = error
    return value


def make_consulter(instance, sequence):
    responses = iter(sequence)
    calls = []

    def consultar(cnj, *, force_refresh=False):
        calls.append((cnj, force_refresh))
        if not force_refresh and cnj in instance.resultados:
            return instance.resultados[cnj]
        value = next(responses)
        instance.resultados[cnj] = value
        return value

    instance.consultar = consultar
    return calls


def test_captcha_resolves_after_first_retry_and_checkpoint_keeps_lot(
    tmp_path, monkeypatch
):
    sleeps = []
    monkeypatch.setattr("coletor.fontes.tjsp.time.sleep", sleeps.append)
    checkpoint = tmp_path / "run" / "captcha_tjsp_checkpoint.json"
    tjsp = TJSP(object(), checkpoint_path=checkpoint)
    calls = make_consulter(
        tjsp,
        [
            result("Captcha / intervenção manual"),
            result(
                "Parcial - capa pública e movimentos disponíveis",
                fields={"classe": "Execução"},
            ),
        ],
    )
    lot = Lote(
        "Mega",
        "https://leiloeiro.example/lote/1",
        codigo="J10001",
        imovel="Casa",
        cidade="São Paulo",
        processo=CNJ,
    )

    tjsp.enriquecer(lot)
    summary = tjsp.repetir_captchas()

    saved = json.loads(checkpoint.read_text(encoding="utf-8"))
    assert sleeps == [60]
    assert sum(force_refresh for _, force_refresh in calls) == 1
    assert summary["resolvidos"] == 1
    assert summary["pendentes"] == 0
    assert saved["estado"] == "concluido"
    assert saved["consultas"][0]["leiloes"][0]["lote"] == "J10001"
    assert lot.qualificacao["consulta_tjsp"]["campos"]["classe"] == "Execução"
    assert "1 repetição(ões)" in lot.observacoes


def test_persistent_captcha_stops_after_two_retries(tmp_path, monkeypatch):
    sleeps = []
    monkeypatch.setattr("coletor.fontes.tjsp.time.sleep", sleeps.append)
    checkpoint = tmp_path / "captcha_tjsp_checkpoint.json"
    tjsp = TJSP(object(), checkpoint_path=checkpoint)
    calls = make_consulter(
        tjsp,
        [result("Captcha / intervenção manual") for _ in range(3)],
    )
    lot = Lote(
        "Mega",
        "https://leiloeiro.example/lote/2",
        codigo="J10002",
        imovel="Apartamento",
        cidade="Campinas",
        processo=CNJ,
    )

    tjsp.enriquecer(lot)
    summary = tjsp.repetir_captchas()

    saved = json.loads(checkpoint.read_text(encoding="utf-8"))
    assert sleeps == [60, 60]
    assert sum(force_refresh for _, force_refresh in calls) == 2
    assert summary["tentativas_adicionais"] == 2
    assert summary["pendentes"] == 1
    assert saved["estado"] == "parcial"
    assert saved["consultas"][0]["consultas_totais"] == 3
    assert "após 2 repetições automáticas" in lot.pendencias[-1]
    assert lot.processo == CNJ and lot.url.endswith("/2")


def test_no_captcha_means_no_wait_or_checkpoint(tmp_path, monkeypatch):
    sleeps = []
    monkeypatch.setattr("coletor.fontes.tjsp.time.sleep", sleeps.append)
    checkpoint = tmp_path / "captcha_tjsp_checkpoint.json"
    tjsp = TJSP(object(), checkpoint_path=checkpoint)
    make_consulter(
        tjsp,
        [
            result(
                "Parcial - capa pública e movimentos disponíveis",
                fields={"classe": "Execução"},
            )
        ],
    )
    lot = Lote("Mega", "https://leiloeiro.example/lote/3", processo=CNJ)

    tjsp.enriquecer(lot)
    summary = tjsp.repetir_captchas()

    assert sleeps == []
    assert summary["captchas_detectados"] == 0
    assert not checkpoint.exists()


def test_esaj_parser_marks_visible_human_challenge():
    parsed = parse_esaj(
        "<html><body>Verify you are human <iframe src='/captcha'></iframe></body></html>",
        CNJ,
        "https://esaj.tjsp.jus.br/cpopg/search.do",
    )
    assert parsed["estado"] == "Captcha / intervenção manual"


def test_forced_retry_bypasses_only_the_requested_http_cache(tmp_path, monkeypatch):
    class Session:
        headers = {"User-Agent": "SimetrioColetor/1.0"}

        def __init__(self):
            self.responses = ["fresh page"]

        def get(self, url, timeout):
            return SimpleNamespace(
                status_code=200,
                text=self.responses.pop(0),
                raise_for_status=lambda: None,
            )

    session = Session()
    client = ClienteHTTP(cache=tmp_path, session=session)
    monkeypatch.setattr(client, "_robots", lambda _url: None)
    url = "https://esaj.tjsp.jus.br/cpopg/search.do?cnj=example"
    day = agora().strftime("%Y-%m-%d")
    cached = tmp_path / day / (hashlib.sha256(url.encode()).hexdigest() + ".html")
    cached.parent.mkdir(parents=True)
    cached.write_text("captcha cached", encoding="utf-8")

    body, _ = client.get(url)
    assert body == "captcha cached"
    body, _ = client.get(url, force_refresh=True)
    assert body == "fresh page"
