from abc import ABC, abstractmethod


class Falante(ABC):
    """Contrato para qualquer sistema de texto para fala usado pela IRIS."""

    @abstractmethod
    def falar(self, texto: str) -> None:
        """Fala o texto em voz alta."""