from abc import ABC, abstractmethod
from typing import Any


class Vigia(ABC):
    """Analisa uma foto apenas para alertas de obstáculos e perigos próximos."""

    @abstractmethod
    def analisar(self, imagem_jpg: bytes) -> Any:
        """Retorna o JSON produzido pelo analisador, sem alterar histórico."""
