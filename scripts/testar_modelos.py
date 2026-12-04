import sys
import time

from google import genai

from iris.config import Config

modelos = sys.argv[1:]
if not modelos:
    print("Uso: python scripts\\testar_modelos.py modelo1 modelo2 ...")
    sys.exit(1)

cfg = Config()
client = genai.Client(api_key=cfg.gemini_api_key)

for modelo in modelos:
    inicio = time.perf_counter()
    try:
        resposta = client.models.generate_content(model=modelo, contents="Responda apenas: ok")
        tempo = time.perf_counter() - inicio
        print(f"{modelo}: OK em {tempo:.1f}s -> {(resposta.text or '').strip()[:30]}")
    except Exception as erro:
        print(f"{modelo}: FALHOU (código {getattr(erro, 'code', '?')})")