from __future__ import annotations

import re
from datetime import datetime
from decimal import Decimal
from urllib.parse import urljoin

from bs4 import BeautifulSoup

from .base import Fonte
from ..modelos import Lote, Praca


class Zuk(Fonte):
    nome = "Zuk"
    BASE = "https://www.portalzuk.com.br"
    LISTING = f"{BASE}/leilao-de-imoveis/v/leilao-judicial-sao-paulo-tjsp"

    def listar(self):
        if self.limite is not None and self.limite <= 0:
            return []
        # Endpoint oficial exposto no menu: judicial de São Paulo. A paginação
        # é seguida apenas enquanto links novos forem encontrados.
        urls, page, seen_pages = set(), 1, set()
        while page <= self.paginas:
            url = self.LISTING if page == 1 else f"{self.LISTING}?pagina={page}"
            if url in seen_pages:
                break
            seen_pages.add(url)
            try:
                html, _ = self.http.get(url)
            except Exception as exc:
                if not urls:
                    raise
                self.avisos.append(f"Página {page}: {exc}")
                break
            soup = BeautifulSoup(html, "html.parser")
            found = {
                urljoin(self.BASE, a["href"])
                for a in soup.select("a[href]")
                if "/imovel/" in a.get("href", "")
                and re.search(r"\d+-\d+", a.get("href", ""))
            }
            if not found or found.issubset(urls):
                break
            urls.update(found)
            if self.limite is not None and len(urls) >= self.limite:
                break
            page += 1
        if page > self.paginas:
            self.parada = "Teto de páginas atingido"
        return sorted(urls)

    def extrair(self, url):
        html, path = self.http.get(url)
        soup = BeautifulSoup(html, "html.parser")
        text = soup.get_text("\n", strip=True)
        title = soup.title.get_text(" ", strip=True) if soup.title else ""
        vals = []
        for match in re.finditer(
            r"(\dº?\s*leilão|1ª\s*Praça|2ª\s*Praça).*?(R\$\s*[\d.]+,\d{2}).*?(\d{2}/\d{2}/\d{4})",
            text,
            re.I | re.S,
        ):
            d = datetime.strptime(match.group(3), "%d/%m/%Y")
            vals.append(
                Praca(
                    len(vals) + 1,
                    d,
                    Decimal(
                        match.group(2)
                        .replace("R$", "")
                        .replace(".", "")
                        .replace(",", ".")
                        .strip()
                    ),
                )
            )
        code = re.search(r"(\d+-\d+)", url)
        return Lote(
            fonte=self.nome,
            url=url,
            codigo=code.group(1) if code else "",
            imovel=title,
            pracas=vals,
            html_path=path,
            coletado_em=datetime.now(),
            observacoes="Parser inicial; campos sem rótulo inequívoco ficam vazios.",
        )
