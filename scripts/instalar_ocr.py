"""Instala apenas dados de idioma públicos, usados pelo OCR local do PyMuPDF."""

import hashlib
import json
from pathlib import Path
import requests

root = Path(__file__).resolve().parents[1] / ".tools" / "tessdata"
root.mkdir(parents=True, exist_ok=True)
manifest = {}
for lang in ("por", "eng"):
    url = f"https://raw.githubusercontent.com/tesseract-ocr/tessdata_fast/main/{lang}.traineddata"
    path = root / (lang + ".traineddata")
    if not path.exists():
        response = requests.get(url, timeout=60)
        response.raise_for_status()
        path.write_bytes(response.content)
    manifest[lang] = {
        "url": url,
        "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
        "bytes": path.stat().st_size,
    }
    print(lang, "instalado")
(root / "manifesto.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
