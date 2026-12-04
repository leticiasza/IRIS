from pathlib import Path

import cv2
import numpy as np

from iris.vision.camera import para_jpg_bytes


class ImagemError(Exception):
    """Falha ao carregar ou processar uma imagem."""


def carregar_imagem(caminho: Path) -> np.ndarray:
    """Lê uma imagem do disco e devolve no formato BGR do OpenCV.

    Usamos fromfile + imdecode porque o cv2.imread falha no Windows
    quando o caminho tem acentos ou caracteres especiais.
    """
    caminho = Path(caminho)
    if not caminho.is_file():
        raise ImagemError(f"Arquivo não encontrado: {caminho}")
    dados = np.fromfile(str(caminho), dtype=np.uint8)
    imagem = cv2.imdecode(dados, cv2.IMREAD_COLOR)
    if imagem is None:
        raise ImagemError(f"Não consegui ler como imagem: {caminho}")
    return imagem


def reduzir(imagem: np.ndarray, lado_maximo: int = 1280) -> np.ndarray:
    """Diminui a imagem se ela for muito grande, mantendo a proporção.

    Fotos de celular têm milhões de pixels. Reduzir deixa o envio mais rápido
    e barato, sem perder o que importa para descrever a cena.
    """
    altura, largura = imagem.shape[:2]
    maior = max(altura, largura)
    if maior <= lado_maximo:
        return imagem
    escala = lado_maximo / maior
    nova_dimensao = (int(largura * escala), int(altura * escala))
    return cv2.resize(imagem, nova_dimensao, interpolation=cv2.INTER_AREA)


def preparar_para_envio(caminho: Path, lado_maximo: int = 1280) -> bytes:
    """Carrega, reduz e converte para JPEG em memória, pronto para enviar ao modelo."""
    return para_jpg_bytes(reduzir(carregar_imagem(caminho), lado_maximo))