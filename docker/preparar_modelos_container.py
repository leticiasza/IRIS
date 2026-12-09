"""Baixa e aquece os modelos durante a construção da imagem, sem credenciais."""

from __future__ import annotations

import os
from pathlib import Path

import numpy as np

ROOT = Path("/app/modelos")
NOME_WHISPER = os.getenv("IRIS_WHISPER_MODELO", "base")

from iris.voice.transcritor_local import TranscritorLocal
from iris.vision.ultralytics_detector import UltralyticsDetectorObjetos


def main() -> None:
    ROOT.mkdir(parents=True, exist_ok=True)
    whisper = TranscritorLocal(NOME_WHISPER, idioma="pt", pasta_modelos=ROOT / "whisper")
    whisper.transcrever(np.zeros(16_000, dtype=np.float32), 16_000)

    detector = UltralyticsDetectorObjetos(caminho_modelo=ROOT / "yolo26n.pt")
    detector.detectar(np.zeros((640, 640, 3), dtype=np.uint8))


if __name__ == "__main__":
    os.environ.setdefault("YOLO_AUTOINSTALL", "false")
    os.environ.setdefault("YOLO_CONFIG_DIR", "/tmp/ultralytics")
    from ultralytics import settings

    settings.update({"sync": False})
    main()
