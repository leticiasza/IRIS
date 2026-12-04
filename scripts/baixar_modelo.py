import sys

from huggingface_hub import snapshot_download

nome = sys.argv[1] if len(sys.argv) > 1 else "small"
repositorio = f"Systran/faster-whisper-{nome}"

print(f"Baixando {repositorio} (pode levar alguns minutos)...")
caminho = snapshot_download(repositorio)
print(f"Pronto: {caminho}")