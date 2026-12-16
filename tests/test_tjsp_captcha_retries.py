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


def test_captcha_is_preserved_without_retry(tmp_path, monkeypatch):
    checkpoint = tmp_path / "captcha_tjsp_checkpoint.json"
    tjsp = TJSP(object(), checkpoint_path=checkpoint)
    calls = make_consulter(tjsp, [result("Captcha / intervenção manual")])
    lot = Lote("Mega", "https://leiloeiro.example/lote/1", codigo="J10001", processo=CNJ)
    tjsp.enriquecer(lot)
    summary = tjsp.finalizar_captchas()
    saved = json.loads(checkpoint.read_text(encoding="utf-8"))
    assert calls == [(CNJ, False)]
    assert summary["pendentes"] == 1
    assert summary["tentativas_adicionais"] == summary["esperas"] == 0
    assert saved["estado"] == "parcial"
    assert saved["maximo_retentativas"] == 0
    assert saved["consultas"][0]["consultas_totais"] == 1
    assert saved["consultas"][0]["leiloes"][0]["lote"] == "J10001"
    assert any("conferir manualmente" in note for note in lot.pendencias)


def test_shared_cnj_does_not_retry_and_keeps_both_lots(tmp_path):
    checkpoint = tmp_path / "captcha_tjsp_checkpoint.json"
    tjsp = TJSP(object(), checkpoint_path=checkpoint)
    calls = make_consulter(tjsp, [result("Captcha / intervenção manual")])
    first = Lote("Mega", "https://leiloeiro.example/lote/1", codigo="1", processo=CNJ)
    second = Lote("Mega", "https://leiloeiro.example/lote/2", codigo="2", processo=CNJ)
    tjsp.enriquecer(first)
    tjsp.enriquecer(second)
    summary = tjsp.finalizar_captchas()
    saved = json.loads(checkpoint.read_text(encoding="utf-8"))
    assert not any(force for _, force in calls)
    assert summary["pendentes"] == 1
    assert len(saved["consultas"][0]["leiloes"]) == 2
    assert all(any("conferir manualmente" in n for n in lot.pendencias) for lot in (first, second))


def test_no_captcha_means_no_checkpoint(tmp_path):
    checkpoint = tmp_path / "captcha_tjsp_checkpoint.json"
    tjsp = TJSP(object(), checkpoint_path=checkpoint)
    make_consulter(tjsp, [result("Parcial", fields={"classe": "Execução"})])
    tjsp.enriquecer(Lote("Mega", "https://leiloeiro.example/lote/3", processo=CNJ))
    assert tjsp.finalizar_captchas()["captchas_detectados"] == 0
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


def test_captcha_does_not_trigger_unified_fallback():
    class Http:
        def get(self, url, **kwargs):
            return "<html><body>Verify you are human</body></html>", "missing.html"

    tjsp = TJSP(Http())
    def forbidden(*args, **kwargs):
        raise AssertionError("Consulta alternativa após CAPTCHA")
    tjsp.consultar_unificada = forbidden
    assert tjsp.consultar(CNJ)["estado"] == "Captcha / intervenção manual"
