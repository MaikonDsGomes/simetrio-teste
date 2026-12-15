from urllib.parse import urlencode
import re
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

from bs4 import BeautifulSoup

from .base import Fonte
from ..http import FonteBloqueada
from ..modelos import Lote
from ..atos import registrar_ato
from ..evidencias import registrar


def tipo_ato(texto):
    if re.search(
        r"^\s*(?:suspens[ãa]o|cancelamento) d[oa] (?:leil[ãa]o|pra[çc]a)|\b(?:fica|declaro|determino)\b.{0,60}\b(?:suspens[oa]|suspens[ãa]o|cancelad[oa])\b|\b(?:edital|comunicado|aviso) de (?:suspens[ãa]o|cancelamento)\b|\bsuspend[oa]\s+(?:o\s+)?leil[ãa]o",
        texto,
        re.I,
    ):
        return "Suspensão (conferir objeto)"
    if re.search(r"(?:\bretifica[çc][ãa]o\b|\bretificad[oa]\b)", texto[:300], re.I):
        return "Retificação (conferir objeto)"
    if re.search(r"edital.*leil[ãa]o|leil[ãa]o.*edital", texto, re.I):
        return "Edital de abertura (conferir objeto)"
    return "Outro ato"


ENDPOINT = "https://comunicaapi.pje.jus.br/api/v1/comunicacao"
_DATA = re.compile(r"\b\d{2}/\d{2}/\d{4}\b")
_VALOR = re.compile(r"R\$\s*([\d.]+,\d{2})")


def publicacao(item):
    """Reúne o texto e os links do DJEN sem misturar os metadados com o edital."""
    soup = BeautifulSoup(item.get("texto") or "", "html.parser")
    texto = soup.get_text(" ", strip=True)
    cnj = item.get("numeroprocessocommascara") or ""
    numero = str(item.get("numero_processo") or "")
    if not cnj and re.fullmatch(r"\d{20}", numero):
        cnj = f"{numero[:7]}-{numero[7:9]}.{numero[9:13]}.{numero[13]}.{numero[14:16]}.{numero[16:]}"
    return {
        "url": f"{ENDPOINT}/{item['hash']}/certidao",
        "data": item.get("data_disponibilizacao") or "",
        "processo": cnj,
        "texto": texto,
        "links": [a["href"] for a in soup.select("a[href]")],
        "tipo": tipo_ato(texto),
        "edital": str(item.get("tipoComunicacao") or "").casefold() == "edital",
        "classe": item.get("nomeClasse") or "",
        "vara": item.get("nomeOrgao") or "",
    }


class DJENEditais(Fonte):
    """Descobre pistas de editais. Valores e datas precisam ser associados à praça."""

    nome = "DJEN / Editais"

    def __init__(self, http, limite=None, *, paginas=4, dias=30):
        super().__init__(http, limite)
        self.paginas = paginas
        self.dias = dias
        self.publicacoes = {}
        self.avisos = []

    def listar(self):
        if self.limite == 0:
            return []
        hoje = datetime.now(ZoneInfo("America/Sao_Paulo")).date()
        inicio = hoje - timedelta(days=self.dias)
        seen = set()
        self.metrics = {"Páginas DJEN": 0, "Publicações examinadas": 0}
        for pagina in range(1, self.paginas + 1):
            query = urlencode(
                dict(
                    siglaTribunal="TJSP",
                    texto="leilão",
                    pagina=pagina,
                    itensPorPagina=100,
                    dataDisponibilizacaoInicio=inicio.isoformat(),
                    dataDisponibilizacaoFim=hoje.isoformat(),
                )
            )
            try:
                items = self.http.get_json_api(f"{ENDPOINT}?{query}")["items"]
            except Exception as exc:
                if not self.publicacoes:
                    raise
                self.avisos.append(f"Paginação interrompida na página {pagina}: {exc}")
                break
            signature = tuple(
                str(item.get("hash") or item.get("id") or "") for item in items
            )
            if signature and signature in seen:
                self.parada = f"Página repetida pelo DJEN na página {pagina}"
                break
            seen.add(signature)
            self.metrics["Páginas DJEN"] += 1
            self.metrics["Publicações examinadas"] += len(items)
            for item in items:
                identificador = item.get("hash") or ""
                if not (
                    item.get("ativo") is True
                    and item.get("siglaTribunal") == "TJSP"
                    and item.get("tipoComunicacao") == "Edital"
                    and re.fullmatch(r"[A-Za-z0-9]+", identificador)
                ):
                    continue
                texto = BeautifulSoup(item.get("texto") or "", "html.parser").get_text(
                    " ", strip=True
                )
                if not re.search(r"leil[ãa]o|pra[çc]a", texto, re.I) or not re.search(
                    r"im[óo]vel|matr[íi]cula", texto, re.I
                ):
                    continue
                # Discovery cannot require a literal minimum: some notices
                # announce a percentage and reference an attached appraisal.
                if not any(_futura(d, hoje) for d in _DATA.findall(texto)):
                    continue
                self.publicacoes[f"{ENDPOINT}/{identificador}/certidao"] = item
                if self.limite is not None and len(self.publicacoes) >= self.limite:
                    return list(self.publicacoes)
            if len(items) < 100:
                break
        if pagina >= self.paginas:
            self.parada = "Teto de páginas DJEN atingido"
        return list(self.publicacoes)

    def extrair(self, url):
        item = self.publicacoes[url]
        texto = BeautifulSoup(item.get("texto") or "", "html.parser").get_text(
            " ", strip=True
        )
        return Lote(
            fonte=self.nome,
            url=url,
            codigo=str(item.get("id") or item["hash"]),
            processo=item.get("numeroprocessocommascara") or "",
            classe=item.get("nomeClasse") or "",
            vara=item.get("nomeOrgao") or "",
            processo_url_consulta="https://www.tjsp.jus.br/Processos",
            observacoes=(
                f"Tipo: {tipo_ato(texto)}. Texto da publicação: {texto[:20000]}. Edital disponibilizado no DJEN em {item.get('data_disponibilizacao')}. "
                "Contém referência imobiliária e data futura; preço ainda não validado. "
                "Confirmar objeto, localização, polo ativo e quais valor e data correspondem à última praça."
            ),
        )


def _futura(valor, hoje: date) -> bool:
    try:
        return datetime.strptime(valor, "%d/%m/%Y").date() > hoje
    except ValueError:
        return False


class DJEN:
    """Busca publicações recentes pelo número CNJ no endpoint público."""

    def __init__(self, http):
        self.http = http
        self.resultados = {}
        self.bloqueado = False

    def buscar_codigo(self, codigo):
        if self.bloqueado:
            return []
        query = urlencode(dict(siglaTribunal="TJSP", texto=codigo, itensPorPagina=30))
        try:
            resposta = self.http.get_json_api(f"{ENDPOINT}?{query}")
        except FonteBloqueada:
            self.bloqueado = True
            raise
        return [
            publicacao(item) for item in resposta["items"] if _publicacao_tjsp(item)
        ]

    def enriquecer(self, lote):
        if self.bloqueado:
            return []
        cnj = re.sub(r"\D", "", lote.processo)
        if cnj not in self.resultados:
            url = (
                ENDPOINT
                + "?"
                + urlencode(
                    dict(siglaTribunal="TJSP", numeroProcesso=cnj, itensPorPagina=10)
                )
            )
            try:
                response = self.http.get_json_api(url)
                if not isinstance(response, dict) or not isinstance(
                    response.get("items"), list
                ):
                    raise ValueError("Resposta DJEN sem lista de publicações")
                self.resultados[cnj] = [
                    item
                    for item in response["items"]
                    if _publicacao_tjsp(item)
                    and re.sub(
                        r"\D",
                        "",
                        item.get("numero_processo")
                        or item.get("numeroprocessocommascara")
                        or "",
                    )
                    == cnj
                ]
            except FonteBloqueada:
                self.bloqueado = True
                raise
        items = self.resultados[cnj]
        if not items:
            lote.observacoes += (
                "\nDJEN: nenhuma publicação ativa encontrada na consulta."
            )
            return []
        item = max(items, key=lambda item: item.get("data_disponibilizacao") or "")
        publicacoes = [publicacao(item) for item in items]
        from ..triangulacao import vinculo

        for publication in publicacoes:
            registrar_ato(
                lote,
                texto=publication["texto"],
                url=publication["url"],
                data=publication["data"],
                tipo=publication["tipo"],
                vinculado=bool(vinculo(lote, publication)),
            )
        link = f"{ENDPOINT}/{item['hash']}/certidao"
        classe = item.get("nomeClasse") or ""
        if not lote.classe and classe:
            lote.classe = classe
        if classe:
            registrar(
                lote,
                "classe",
                classe,
                fonte="DJEN",
                url=link,
                tipo_ato="Classe publicada",
                data_ato=item.get("data_disponibilizacao") or "",
            )
        lote.observacoes += (
            f"\nDJEN: {item.get('tipoComunicacao') or 'publicação'} disponibilizada em "
            f"{item.get('data_disponibilizacao') or 'data não identificada'}. Classe publicada: "
            f"{classe or 'não identificada'}. {link}. Conferir vigência e conteúdo nos autos."
        )
        return publicacoes


def _publicacao_tjsp(item):
    return (
        isinstance(item, dict)
        and item.get("ativo") is True
        and item.get("siglaTribunal") == "TJSP"
        and re.fullmatch(r"[A-Za-z0-9]+", item.get("hash") or "")
    )
