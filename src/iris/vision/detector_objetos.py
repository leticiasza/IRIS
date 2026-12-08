from abc import ABC, abstractmethod

import numpy as np


class DetectorObjetos(ABC):
    """Contrato de detecção local de objetos em uma imagem BGR."""

    @property
    @abstractmethod
    def carregado(self) -> bool:
        """Indica se o modelo foi carregado e está pronto para inferência."""

    @abstractmethod
    def detectar(self, imagem: np.ndarray) -> str:
        """Devolve uma descrição curta das classes, quantidades e posições."""
