"""Segue somente URLs específicas de lotes publicadas nos editais."""

import re
from urllib.parse import urlsplit, urlunsplit
from .fontes.mega import Mega
from .fontes.zuk import Zuk
from .fontes.grupolance import GrupoLance


def anuncios(publicacoes, existentes, http, limite=100):
    encontrados, avisos = [], []
    vistos = set(existentes)
    tentativas = 0
    for publication in publicacoes:
        for link in publication.get("links", []):
            parts = urlsplit(link)
            if parts.scheme != "https" or parts.username or parts.password:
                continue
            host = (parts.hostname or "").removeprefix("www.")
            adapter = None
            if host == "megaleiloes.com.br" and re.search(r"-j\d+$", parts.path, re.I):
                adapter = Mega
            elif host == "portalzuk.com.br" and parts.path.startswith("/imovel/"):
                adapter = Zuk
            elif host == "grupolance.com.br" and re.search(
                r"/sp/.+/imoveis/.+-\d+$", parts.path
            ):
                adapter = GrupoLance
            if adapter is None:
                continue
            url = urlunsplit((parts.scheme, parts.netloc, parts.path, "", ""))
            if url in vistos:
                continue
            if tentativas >= limite:
                return encontrados, avisos + [
                    "Teto de anúncios vinculados a editais atingido"
                ]
            vistos.add(url)
            tentativas += 1
            try:
                lot = adapter(http).extrair(url)
                lot.canal_coleta = "Anúncios via editais"
                lot.qualificacao["edital_de_origem"] = publication["url"]
                lot.observacoes += (
                    f"\nDescoberto pelo edital público {publication['url']}."
                )
                encontrados.append(lot)
            except Exception as exc:
                avisos.append(f"Anúncio vinculado indisponível {url}: {exc}")
    return encontrados, avisos
