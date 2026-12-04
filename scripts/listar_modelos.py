from google import genai

from iris.config import Config

cfg = Config()
client = genai.Client(api_key=cfg.gemini_api_key)

nomes = []
for modelo in client.models.list():
    acoes = getattr(modelo, "supported_actions", None)
    if acoes is not None and "generateContent" not in acoes:
        continue
    nome = (modelo.name or "").removeprefix("models/")
    if nome.startswith("gemini"):
        nomes.append(nome)

for nome in sorted(nomes):
    print(nome)