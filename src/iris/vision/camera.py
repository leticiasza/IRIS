from pathlib import Path

import cv2
import numpy as np


class CameraError(Exception):
    """Falha ao abrir ou ler a câmera."""


def capturar_frame(indice: int = 0, aquecimento: int = 10) -> np.ndarray:
    """Abre a câmera, descarta os primeiros quadros e devolve uma imagem BGR.

    Os primeiros quadros costumam sair escuros enquanto a câmera ajusta a exposição,
    por isso lemos vários e ficamos com o último. A câmera é fechada logo em seguida,
    então ela não fica ligada sem necessidade.
    """
    camera = cv2.VideoCapture(indice, cv2.CAP_DSHOW)
    try:
        if not camera.isOpened():
            raise CameraError(
                f"Não consegui abrir a câmera {indice}. "
                "Verifique a permissão do Windows e se outro programa está usando a câmera."
            )
        frame = None
        for _ in range(aquecimento):
            lido_ok, lido = camera.read()
            if lido_ok:
                frame = lido
        if frame is None:
            raise CameraError("A câmera abriu, mas não entregou nenhuma imagem.")
        return frame
    finally:
        camera.release()


def para_jpg_bytes(frame: np.ndarray, qualidade: int = 85) -> bytes:
    """Converte a imagem para JPEG em memória, sem gravar arquivo no disco."""
    ok, buffer = cv2.imencode(".jpg", frame, [cv2.IMWRITE_JPEG_QUALITY, qualidade])
    if not ok:
        raise CameraError("Não consegui converter a imagem para JPEG.")
    return buffer.tobytes()


def salvar_jpg(frame: np.ndarray, caminho: Path) -> None:
    caminho.write_bytes(para_jpg_bytes(frame))


def brilho(frame: np.ndarray) -> float:
    """Brilho médio de 0 (preto) a 255 (branco). Serve para detectar imagem escura."""
    return float(frame.mean())