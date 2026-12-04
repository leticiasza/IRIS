import time

from iris.config import Config
from iris.voice.microfone import TAXA_AMOSTRAGEM, gravar, nivel
from iris.voice.transcritor_local import TranscritorLocal

SEGUNDOS = 5

cfg = Config()

print(f"Carregando o modelo '{cfg.modelo_whisper}' (na primeira vez ele é baixado)...")
inicio = time.perf_counter()
transcritor = TranscritorLocal(cfg.modelo_whisper)
print(f"Modelo pronto em {time.perf_counter() - inicio:.1f}s\n")

while True:
    resposta = input(f"Enter para gravar {SEGUNDOS}s (ou 'sair'): ").strip().lower()
    if resposta == "sair":
        break

    print("Fale agora...")
    audio = gravar(SEGUNDOS)
    print(f"Nível médio: {nivel(audio):.0f}")

    inicio = time.perf_counter()
    texto = transcritor.transcrever(audio, TAXA_AMOSTRAGEM)
    print(f"Transcrito em {time.perf_counter() - inicio:.1f}s")
    print(f"Você disse: {texto or '[sem fala]'}\n")