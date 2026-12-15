from __future__ import annotations

import re
import unicodedata
from datetime import datetime
from decimal import Decimal
from zoneinfo import ZoneInfo

from .base import Fonte
from .geckoapi import GeckoAPIClient, GeckoAPIError, GeckoAPIStopped
from ..http import FonteBloqueada
from ..filtros import CORTE
from ..modelos import Lote, Praca


def _money(value):
    try:
        parsed = Decimal(str(value)) if value is not None else None
        return (
            parsed
            if parsed is not None and parsed.is_finite() and parsed >= 0
            else None
        )
    except Exception:
        return None


def _date(value):
    if not value:
        return None
    try:
        parsed = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
        if parsed.tzinfo:
            parsed = parsed.astimezone(ZoneInfo("America/Sao_Paulo")).replace(
                tzinfo=None
            )
        return parsed
    except ValueError:
        return None


def _feature_map(details):
    result = {}
    for feature in details.get("features", []) or []:
        label = unicodedata.normalize(
            "NFKD", str(feature.get("label", "")).strip().casefold()
        )
        label = label.encode("ascii", "ignore").decode("ascii")
        label = re.sub(r"[^a-z0-9]+", " ", label).strip()
        value = str(feature.get("value", "")).strip()
        if label and value:
            result[label] = value
    return result


def _feature_value(features, *labels):
    for label in labels:
        key = (
            unicodedata.normalize("NFKD", label.casefold())
            .encode("ascii", "ignore")
            .decode("ascii")
        )
        key = re.sub(r"[^a-z0-9]+", " ", key).strip()
        if features.get(key):
            return features[key]
    return ""


class ZukGecko(Fonte):
    """GeckoAPI-backed Zuk adapter; calls stay opt-in and API keys stay local."""

    nome = "Zuk"
    LISTING = "https://www.portalzuk.com.br/leilao-de-imoveis/v/leilao-judicial-sao-paulo-tjsp/u/todos-imoveis/sp"

    def __init__(
        self,
        http,
        limite=None,
        *,
        api_client=None,
        include_details=False,
        max_calls=0,
        force_refresh=False,
        paginas=100,
    ):
        super().__init__(http, limite)
        self.api = api_client or GeckoAPIClient(
            cache=http.cache / "geckoapi",
            offline=http.offline,
            max_calls=max_calls,
            force_refresh=force_refresh,
        )
        self.include_details = include_details
        self.avisos = []
        self.paginas = paginas
        self.parada = ""
        self.items = {}
        self.details = {}

    @staticmethod
    def _data(response):
        data = response.get("data") if isinstance(response, dict) else None
        return data if isinstance(data, dict) else {}

    def listar(self):
        if self.limite is not None and self.limite <= 0:
            return []
        urls = []
        page = 1
        legacy = False
        while page <= self.paginas:
            payload = {
                "target": "portalzuk.com.br",
                "type": "plp",
                "url": self.LISTING,
                "page": page,
            }
            filtered = dict(target="portalzuk.com.br", type="plp", state="SP",
                            priceMin=int(CORTE), page=page)
            try:
                try:
                    response = self.api.extract(payload if legacy else filtered)
                except FileNotFoundError:
                    # Older offline captures predate the price filter.
                    if page != 1:
                        raise
                    legacy = True
                    response = self.api.extract(payload)
            except Exception as exc:
                if not urls:
                    raise
                self.avisos.append(str(exc))
                self.parada = str(exc)
                break
            data = self._data(response)
            items = data.get("items", []) or []
            if not items:
                break
            for item in items:
                item["_capturado_em"] = data.get("extractedAt")
                url = item.get("url")
                if url and url not in self.items:
                    self.items[url] = item
                    urls.append(url)
            if self.limite is not None and len(urls) >= self.limite:
                break
            next_page = data.get("nextPage")
            if not next_page or int(next_page) <= page:
                break
            page = int(next_page)
        if page >= self.paginas:
            self.parada = "Teto de páginas atingido"
        return urls[: self.limite] if self.limite is not None else urls

    def _needs_detail(self, item):
        metadata = item.get("metadata") or {}
        if metadata.get("judicial") is not True:
            return False
        rounds = item.get("auctionRounds", []) or []
        if not rounds:
            return True

        def round_key(pair):
            index, auction_round = pair
            match = re.search(r"\d+", str(auction_round.get("label", "")))
            return int(match.group()) if match else index + 1

        _, latest_round = max(enumerate(rounds), key=round_key)
        price = _money(latest_round.get("price"))
        if price is not None and price < CORTE:
            return False
        latest_date = _date(latest_round.get("date"))
        # Same-day future auctions still need PDP; date-less later rounds also
        # need details so their process data is not silently skipped.
        now = datetime.now(ZoneInfo("America/Sao_Paulo")).replace(tzinfo=None)
        return latest_date is None or latest_date > now

    def _get_details(self, url):
        if (
            self.include_details
            and url not in self.details
            and self._needs_detail(self.items[url])
        ):
            try:
                response = self.api.extract(
                    {"target": "portalzuk.com.br", "type": "pdp", "url": url}
                )
            except Exception as exc:
                self.avisos.append(f"PDP pendente {url}: {exc}")
                self.parada = str(exc)
                return {}
            self.details[url] = self._data(response)
        return self.details.get(url, {})

    def extrair(self, url):
        item = self.items[url]
        before = len(self.avisos)
        detail = self._get_details(url)
        captured = detail.get("extractedAt") or item.get("_capturado_em")
        pending = "; ".join(self.avisos[before:])
        metadata = item.get("metadata") or {}
        address = detail.get("address") or item.get("address") or {}
        features = _feature_map(detail)
        rounds_data = detail.get("auctionRounds") or item.get("auctionRounds") or []
        rounds = []
        for index, auction_round in enumerate(rounds_data, 1):
            label = str(auction_round.get("label", ""))
            number = re.search(r"\d+", label)
            rounds.append(
                Praca(
                    int(number.group()) if number else index,
                    _date(auction_round.get("date")),
                    _money(auction_round.get("price")),
                )
            )

        judicial = metadata.get("judicial")
        auction_type = str(detail.get("auctionType", ""))
        if judicial is False or any(
            x in auction_type.casefold() for x in ("extrajudicial", "fiduci")
        ):
            nature = "Extrajudicial"
        elif judicial is True or "judicial" in auction_type.casefold():
            nature = "Judicial"
        else:
            nature = ""

        documents = [
            d.get("url")
            for d in detail.get("documents", []) or []
            if d.get("url") and not d.get("requiresLogin", False)
        ]
        registration = str(detail.get("registration", ""))
        mat_match = re.search(
            r"matr[ií]cula\s*(?:n[º°.]?\s*)?([\d.]+)", registration, re.I
        )
        court_match = re.search(
            r"(?:CRI|cart[oó]rio)\s*(?:de\s*)?([^,;\n]+)", registration, re.I
        )
        description = detail.get("description") or ""
        registro = re.fullmatch(r"(\d[\d.]*)\s+do\s+(\d+[º°]?\s+CRI\s*-\s*[^\n]+?)(?:\s+-\s+N[º°].*)?", registration.strip(), re.I)
        objeto = _feature_value(features, "objeto do leilão", "objeto")
        if not objeto and description:
            scope_text = " ".join(str(value or "") for value in (detail.get("title"), item.get("title"), detail.get("observations")))
            scopes = re.findall(r"\b(?:direitos aquisitivos|direitos sobre|fração ideal|parte ideal|nua propriedade)\b", scope_text, re.I)
            if all(scope.casefold() in description.casefold() for scope in scopes):
                objeto = description.strip()
        multiple = re.search(r"matrículas\s+([\d.]+)\s+e\s+([\d.]+)", description, re.I)
        joint = multiple and re.search(r"alienados conjuntamente,? em lote único", detail.get("observations") or "", re.I)
        if joint:
            objeto = description + " — alienação conjunta em lote único."
        # A building address alone cannot distinguish apartments in it.
        location = str(address.get("formatted") or "")
        unit = re.search(r"\b(?:apartamento|unidade|sala|lote)\s+(?:n[º°.]?\s*)?(\d+[A-Za-z]?)\b", description, re.I)
        identidade = f"{location}, {unit[0]}" if unit and location and re.search(r"\d", location) else ""
        observations = "\n".join(
            x for x in (detail.get("observations", ""), description, pending) if x
        )
        detail_notes = []
        for label, key in (("Endereço", "formatted"),):
            value = address.get(key)
            if value:
                detail_notes.append(f"{label}: {value}.")
        if registration:
            detail_notes.append(f"Registro informado no anúncio: {registration}.")
        if detail.get("occupancyStatus"):
            detail_notes.append(f"Ocupação informada: {detail['occupancyStatus']}.")
        elif detail.get("occupied") is not None:
            detail_notes.append(
                f"Imóvel ocupado segundo o anúncio: {detail['occupied']}."
            )
        if detail.get("visitation"):
            detail_notes.append(f"Visitação: {detail['visitation']}.")
        for label, key in (
            ("Comissão", "commissionPercent"),
            ("Lance atual", "currentBid"),
            ("Incremento mínimo", "minimumIncrement"),
            ("Desconto anunciado", "discountPercent"),
        ):
            if detail.get(key) is not None:
                detail_notes.append(f"{label} informado: {detail[key]}.")

        return Lote(
            fonte=self.nome,
            url=url,
            codigo=str(detail.get("zukCode") or item.get("lotId") or ""),
            imovel=str(detail.get("title") or item.get("title") or ""),
            cidade=str(address.get("city") or ""),
            categoria=str(detail.get("propertyType") or item.get("propertyType") or ""),
            objeto=objeto,
            identidade=identidade,
            divergencia_critica=bool(multiple and not joint),
            natureza=nature,
            status=str(detail.get("closingLabel") or ""),
            processo=str(detail.get("lawsuitNumber") or ""),
            classe=_feature_value(features, "classe processual", "classe"),
            vara=_feature_value(features, "vara", "juízo"),
            autor=_feature_value(
                features, "exequente", "exequente/autor", "autor", "credor"
            ),
            reu=_feature_value(
                features, "executado", "executado(s)/réu(s)", "réu", "reu"
            ),
            tipo_credor=_feature_value(features, "tipo de credor"),
            matricula=" e ".join(multiple.groups()) if joint else registro[1] if registro else mat_match[1] if mat_match else "",
            cartorio=registro[2] if registro else court_match[1].strip() if court_match else "",
            pracas=rounds,
            pdfs=documents,
            observacoes="\n".join(
                x
                for x in (
                    observations,
                    *detail_notes,
                    f"Link processual indicado no anúncio: {detail.get('lawsuitUrl')}"
                    if detail.get("lawsuitUrl")
                    else "",
                    "Documentos do anúncio: " + "; ".join(documents)
                    if documents
                    else "",
                )
                if x
            ),
            documentos=[
                {
                    "url": d["url"],
                    "tipo": d.get("label") or d.get("name") or "Edital a confirmar",
                }
                for d in detail.get("documents", []) or []
                if d.get("url") and not d.get("requiresLogin", False)
            ],
            qualificacao={
                "capturado_em": _date(captured).isoformat() if _date(captured) else None
            },
            coletado_em=datetime.now(),
            html_path="",
        )
