import unicodedata

GERAL = "geral"
PERGUNTA = "pergunta"
DETALHADO = "detalhado"

# Trechos que indicam que a pessoa quer uma descrição rica (já sem acentos).
PALAVRAS_DETALHE = ("detalh", "descreva", "descricao", "minucios", "em profundidade")


def _normalizar(texto: str) -> str:
    sem_acentos = unicodedata.normalize("NFKD", texto)
    sem_acentos = "".join(c for c in sem_acentos if not unicodedata.combining(c))
    return sem_acentos.lower().strip()


def detectar_modo(pergunta: str) -> str:
    """Decide o nível de detalhe a partir do que a pessoa escreveu."""
    texto = _normalizar(pergunta)
    if not texto:
        return GERAL
    if any(palavra in texto for palavra in PALAVRAS_DETALHE):
        return DETALHADO
    return PERGUNTA