def codigo(erro: Exception):
    """Código HTTP do erro, quando existir."""
    return getattr(erro, "code", None)


def _nomes_da_classe(erro: Exception) -> list[str]:
    return [classe.__name__.lower() for classe in type(erro).__mro__]


def e_timeout(erro: Exception) -> bool:
    return any("timeout" in nome for nome in _nomes_da_classe(erro))


def mensagem_curta(erro: Exception) -> str:
    """Traduz um erro técnico em uma frase curta, boa para ler e para ouvir."""
    if e_timeout(erro):
        return "A resposta demorou demais. Tente de novo."
    if any("connect" in nome for nome in _nomes_da_classe(erro)):
        return "Não consegui conectar. Verifique a internet."

    cod = codigo(erro)
    if cod == 429:
        return "Limite de uso do modelo atingido. Tente mais tarde ou troque o modelo no arquivo .env."
    if cod in {500, 502, 503, 504}:
        return "O servidor do Google está ocupado. Tente de novo em instantes."
    if cod in {401, 403}:
        return "Chave de API inválida ou sem permissão. Verifique o arquivo .env."
    if cod == 404:
        return "Modelo não encontrado. Verifique IRIS_MODELO no arquivo .env."

    texto = str(erro).strip().splitlines()[0] if str(erro).strip() else type(erro).__name__
    return f"Erro inesperado: {texto[:120]}"