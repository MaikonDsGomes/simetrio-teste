"""Diagnóstico sem exibir credenciais ou consumir créditos."""

import argparse
import importlib.metadata
import json
import os
from pathlib import Path
import socket
import sys


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--rede", action="store_true")
    args = ap.parse_args()
    result = {
        "python": sys.version.split()[0],
        "dependencias": {},
        "gecko_key_configurada": bool(os.getenv("GECKO_API_KEY")),
        "apify_token_configurado": bool(os.getenv("APIFY_API_TOKEN")),
        "datajud_key_configurada": bool(os.getenv("DATAJUD_API_KEY")),
        "gemini_key_configurada": bool(os.getenv("GEMINI_API_KEY")),
        "datajud": "desativado neste fluxo",
        "ocr": {},
    }
    for name in ("requests", "PyMuPDF", "beautifulsoup4", "openpyxl", "pytest"):
        try:
            result["dependencias"][name] = importlib.metadata.version(name)
        except importlib.metadata.PackageNotFoundError:
            result["dependencias"][name] = "ausente"
    for lang in ("por", "eng"):
        result["ocr"][lang] = (
            Path(".tools/tessdata") / (lang + ".traineddata")
        ).exists()
    if args.rede:
        result["dns"] = {}
        for host in (
            "api.geckoapi.com.br",
            "api.apify.com",
            "esaj.tjsp.jus.br",
            "eproc1g.tjsp.jus.br",
            "comunicaapi.pje.jus.br",
            "www.grupolance.com.br",
        ):
            try:
                result["dns"][host] = sorted(
                    {a[4][0] for a in socket.getaddrinfo(host, 443)}
                )
            except OSError as exc:
                result["dns"][host] = {"erro": str(exc)}
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
