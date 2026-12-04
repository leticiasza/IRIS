import re


def limpar_para_fala(texto: str) -> str:
    texto = re.sub(r"[*_#`>]+", "", texto)
    texto = re.sub(r"\s+", " ", texto)
    return texto.strip()