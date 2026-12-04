from iris.config import Config
from iris.voice.microfone import TAXA_AMOSTRAGEM, gravar, nivel
from iris.voice.transcritor_gemini import TranscritorGemini

SEGUNDOS = 5
NIVEL_MINIMO = 100  # abaixo disso, consideramos silêncio e nem enviamos

cfg = Config()
transcritor = TranscritorGemini(cfg.gemini_api_key, cfg.modelo_gemini)

print(f"Gravando por {SEGUNDOS} segundos. Fale agora...")
audio = gravar(SEGUNDOS)
print("Gravação concluída.")

volume = nivel(audio)
print(f"Nível médio: {volume:.0f}")

if volume < NIVEL_MINIMO:
    print("Muito silencioso, nada foi enviado. Verifique o microfone.")
else:
    print("Transcrevendo...")
    texto = transcritor.transcrever(audio, TAXA_AMOSTRAGEM)
    print(f"Você disse: {texto or '[sem fala]'}")