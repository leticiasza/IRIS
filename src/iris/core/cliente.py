from google import genai
from google.genai import types


def criar_cliente(api_key: str, timeout_segundos: float = 15.0) -> genai.Client:
    """Cliente do Gemini com limite de tempo por requisição (o SDK conta em milissegundos)."""
    return genai.Client(
        api_key=api_key,
        http_options=types.HttpOptions(timeout=int(timeout_segundos * 1000)),
    )