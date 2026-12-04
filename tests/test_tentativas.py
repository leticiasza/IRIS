import pytest

from iris.core.tentativas import com_reserva, com_tentativas


class ErroFalso(Exception):
    def __init__(self, code):
        super().__init__(f"erro {code}")
        self.code = code


def _sem_espera(segundos):
    pass


def test_sucesso_direto():
    assert com_tentativas(lambda: "ok", dormir=_sem_espera) == "ok"


def test_repete_em_503_e_depois_funciona():
    chamadas = []

    def funcao():
        chamadas.append(1)
        if len(chamadas) < 3:
            raise ErroFalso(503)
        return "ok"

    assert com_tentativas(funcao, tentativas=3, dormir=_sem_espera) == "ok"
    assert len(chamadas) == 3


def test_desiste_depois_do_limite():
    chamadas = []

    def funcao():
        chamadas.append(1)
        raise ErroFalso(503)

    with pytest.raises(ErroFalso):
        com_tentativas(funcao, tentativas=3, dormir=_sem_espera)
    assert len(chamadas) == 3


def test_nao_repete_erro_de_cota():
    chamadas = []

    def funcao():
        chamadas.append(1)
        raise ErroFalso(429)

    with pytest.raises(ErroFalso):
        com_tentativas(funcao, tentativas=3, dormir=_sem_espera)
    assert len(chamadas) == 1


def test_reserva_assume_quando_o_principal_esta_ocupado():
    usados = []

    def executar(modelo):
        usados.append(modelo)
        if modelo == "principal":
            raise ErroFalso(503)
        return f"resposta de {modelo}"

    resultado = com_reserva(executar, ["principal", "reserva"], tentativas=2, dormir=_sem_espera)
    assert resultado == "resposta de reserva"
    assert usados == ["principal", "principal", "reserva"]


def test_reserva_assume_quando_a_cota_acaba():
    usados = []

    def executar(modelo):
        usados.append(modelo)
        if modelo == "principal":
            raise ErroFalso(429)
        return "ok"

    assert com_reserva(executar, ["principal", "reserva"], dormir=_sem_espera) == "ok"
    assert usados == ["principal", "reserva"]


def test_erro_de_pedido_nao_troca_de_modelo():
    usados = []

    def executar(modelo):
        usados.append(modelo)
        raise ErroFalso(400)

    with pytest.raises(ErroFalso):
        com_reserva(executar, ["principal", "reserva"], dormir=_sem_espera)
    assert usados == ["principal"]


def test_falha_nos_dois_modelos_sobe_o_erro():
    usados = []

    def executar(modelo):
        usados.append(modelo)
        raise ErroFalso(503)

    with pytest.raises(ErroFalso):
        com_reserva(executar, ["principal", "reserva"], tentativas=2, dormir=_sem_espera)
    assert usados == ["principal", "principal", "reserva", "reserva"]