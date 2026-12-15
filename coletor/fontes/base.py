from abc import ABC, abstractmethod


class Fonte(ABC):
    nome = ""

    def __init__(self, http, limite=None, *, paginas=100):
        self.http = http
        self.limite = limite
        self.paginas = paginas
        self.avisos = []
        self.parada = ""

    @abstractmethod
    def listar(self) -> list[str]: ...

    @abstractmethod
    def extrair(self, url): ...
