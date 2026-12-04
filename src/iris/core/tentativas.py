import time

from iris.core.erros import codigo, e_timeout

CODIGOS_TEMPORARIOS = {500, 502, 503, 504}
# Erros em que vale tentar outro modelo: servidor ocupado ou cota esgotada (a cota é por modelo).
CODIGOS_FALHA_DE_MODELO = CODIGOS_TEMPORARIOS | {429}


def com_tentativas(funcao, tentativas: int = 3, espera_inicial: float = 1.0, dormir=time.sleep):
    """Executa a função e repete se o servidor estiver temporariamente indisponível.

    Timeout, cota e outros erros sobem na hora, sem repetir no mesmo modelo.
    """
    espera = espera_inicial
    for numero in range(1, tentativas + 1):
        try:
            return funcao()
        except Exception as erro:
            if codigo(erro) not in CODIGOS_TEMPORARIOS or numero == tentativas:
                raise
            print(f"[servidor ocupado, tentando de novo ({numero}/{tentativas - 1})...]")
            dormir(espera)
            espera *= 2


def com_reserva(executar, modelos: list[str], tentativas: int = 2, dormir=time.sleep):
    """Tenta cada modelo na ordem. Passa para o próximo se o atual estiver ocupado,
    sem cota ou demorando demais.

    `executar` recebe o nome do modelo e faz a chamada. Erros de outro tipo
    (chave inválida, pedido malformado) sobem na hora, pois outro modelo não resolveria.
    """
    ultimo = len(modelos) - 1
    for posicao, modelo in enumerate(modelos):
        try:
            return com_tentativas(lambda: executar(modelo), tentativas=tentativas, dormir=dormir)
        except Exception as erro:
            trocar = codigo(erro) in CODIGOS_FALHA_DE_MODELO or e_timeout(erro)
            if not trocar or posicao == ultimo:
                raise
            print(f"[{modelo} indisponível, tentando {modelos[posicao + 1]}]")