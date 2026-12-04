from abc import ABC, abstractmethod

import numpy as np


class Transcritor(ABC):
    """Contrato para qualquer sistema de reconhecimento de fala usado pela IRIS."""

    @abstractmethod
    def transcrever(self, audio: np.ndarray, taxa: int) -> str:
        """Converte áudio em texto. Devolve string vazia se não houver fala."""


class TranscritorComReserva(Transcritor):
    """Usa o transcritor principal e, se ele falhar, tenta o reserva."""

    def __init__(self, principal: Transcritor, reserva: Transcritor | None) -> None:
        self._principal = principal
        self._reserva = reserva

    def transcrever(self, audio: np.ndarray, taxa: int) -> str:
        try:
            return self._principal.transcrever(audio, taxa)
        except Exception:
            if self._reserva is None:
                raise
            print("[transcrição local falhou, usando o Gemini]")
            return self._reserva.transcrever(audio, taxa)