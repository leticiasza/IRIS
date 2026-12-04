import os
import sys

from iris.config import Config
from iris.vision.camera import brilho, capturar_frame, salvar_jpg

indice = int(sys.argv[1]) if len(sys.argv) > 1 else 0

cfg = Config()
cfg.pasta_dados.mkdir(exist_ok=True)
caminho = cfg.pasta_dados / "teste_camera.jpg"

print(f"Capturando da câmera {indice}...")
frame = capturar_frame(indice)

altura, largura = frame.shape[:2]
print(f"Imagem capturada: {largura}x{altura}")
print(f"Brilho médio: {brilho(frame):.0f} (de 0 a 255; abaixo de 40 é muito escuro)")

salvar_jpg(frame, caminho)
print(f"Salva em: {caminho}")
os.startfile(caminho)