import sounddevice as sd

from iris.config import Config
from iris.voice.microfone import TAXA_AMOSTRAGEM, gravar, nivel, salvar_wav

SEGUNDOS = 4

cfg = Config()
cfg.pasta_dados.mkdir(exist_ok=True)
caminho = cfg.pasta_dados / "teste_mic.wav"

print(f"Gravando por {SEGUNDOS} segundos. Fale agora...")
audio = gravar(SEGUNDOS)
print("Gravação concluída.")

print(f"Nível médio: {nivel(audio):.0f} (silêncio fica perto de 0; fala costuma passar de 500)")
salvar_wav(audio, caminho)
print(f"Arquivo salvo em: {caminho}")

print("Reproduzindo o que foi gravado...")
sd.play(audio, TAXA_AMOSTRAGEM)
sd.wait()