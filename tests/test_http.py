from types import SimpleNamespace

import pytest

from coletor.http import ClienteHTTP, FonteBloqueada


class FakeResponse:
    status_code = 200
    content = b""

    def __init__(self, text=""):
        self.text = text

    def raise_for_status(self):
        return None


class FakeSession:
    def __init__(self, text=""):
        self.headers = {
            "User-Agent": "SimetrioColetor/1.0 (contato via usuário; uso público)"
        }
        self.calls = []
        self.text = text

    def get(self, url, timeout):
        self.calls.append(url)
        return FakeResponse(self.text)


def test_robots_disallow_falha_fechada(tmp_path):
    session = FakeSession("User-agent: *\nDisallow: /private\n")
    client = ClienteHTTP(cache=tmp_path, session=session)
    with pytest.raises(FonteBloqueada):
        client.get("https://example.test/private/lot")
    assert session.calls == ["https://example.test/robots.txt"]


def test_intervalo_minimo_por_dominio(monkeypatch, tmp_path):
    import coletor.http as http_module

    now = [10.0]
    sleeps = []
    monkeypatch.setattr(http_module.time, "monotonic", lambda: now[0])

    def fake_sleep(seconds):
        sleeps.append(seconds)
        now[0] += seconds

    monkeypatch.setattr(http_module.time, "sleep", fake_sleep)
    client = ClienteHTTP(cache=tmp_path)
    client.last["example.test"] = 9.0
    client._wait("example.test")
    assert sleeps == [1.0]
