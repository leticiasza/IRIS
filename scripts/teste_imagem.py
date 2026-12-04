import sys
from pathlib import Path

from iris.config import Config
from iris.vision.camera import brilho, salvar_jpg
from iris.vision.imagem import carregar_imagem, reduzir

if len(sys.argv) < 2:
    print('Uso: python scripts\\teste_imagem.py "C:\\caminho\\da\\foto.jpg"')
    sys.exit(1)

cfg = Config()
cfg.pasta_dados.mkdir(exist_ok=True)

original = carregar_imagem(Path(sys.argv[1]))
altura, largura = original.shape[:2]
print(f"Original: {largura}x{altura}, brilho médio {brilho(original):.0f}")

reduzida = reduzir(original)
altura_r, largura_r = reduzida.shape[:2]
print(f"Reduzida: {largura_r}x{altura_r}")

destino = cfg.pasta_dados / "teste_imagem.jpg"
salvar_jpg(reduzida, destino)
print(f"Salva em: {destino}")