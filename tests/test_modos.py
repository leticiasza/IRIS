from iris.vision.modos import DETALHADO, GERAL, PERGUNTA, detectar_modo


def test_sem_pergunta_e_geral():
    assert detectar_modo("") == GERAL
    assert detectar_modo("   ") == GERAL


def test_pedido_de_detalhe():
    assert detectar_modo("detalhe a mesa") == DETALHADO
    assert detectar_modo("Descreva em detalhes") == DETALHADO
    assert detectar_modo("quero uma descrição completa") == DETALHADO


def test_pergunta_direta():
    assert detectar_modo("Tem algum texto escrito nessa imagem?") == PERGUNTA
    assert detectar_modo("Qual a cor da toalha?") == PERGUNTA