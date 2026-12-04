from abc import ABC, abstractmethod


class Descritor(ABC):
    """Contrato para qualquer sistema que interpreta imagens para a IRIS."""

    @abstractmethod
    def descrever(self, imagem_jpg: bytes, pergunta: str = "") -> str:
        """Descreve a imagem ou responde a uma pergunta sobre ela."""