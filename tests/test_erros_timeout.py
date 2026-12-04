import pytest

from iris.core.erros import e_timeout, mensagem_curta
from iris.core.tentativas import com_reserva


class ReadTimeout(Exception):
    """Imita o nome da exceção de timeout da biblioteca de rede."""


class ErroApi(Exception):
    def __init__(self, code):
        super().__init__(f"erro {code}")
        self.code = code


def _sem_espera(segundos):
    pass


def test_detecta_timeout_pelo_nome():
    assert e_timeout(ReadTimeout()) is True
    assert e_timeout(ErroApi(503)) is False


def test_timeout_passa_para_o_reserva_sem_repetir():
    usados = []

    def executar(modelo):
        usados.append(modelo)
        if modelo == "principal":
            raise ReadTimeout()
        return "ok"

    assert com_reserva(executar, ["principal", "reserva"], dormir=_sem_espera) == "ok"
    assert usados == ["principal", "reserva"]


def test_timeout_nos_dois_sobe_o_erro():
    def executar(modelo):
        raise ReadTimeout()

    with pytest.raises(ReadTimeout):
        com_reserva(executar, ["principal", "reserva"], dormir=_sem_espera)


@pytest.mark.parametrize(
    "erro, trecho",
    [
        (ReadTimeout(), "demorou demais"),
        (ErroApi(429), "Limite de uso"),
        (ErroApi(503), "ocupado"),
        (ErroApi(403), "Chave de API"),
        (ErroApi(404), "Modelo não encontrado"),
    ],
)
def test_mensagens_curtas(erro, trecho):
    assert trecho in mensagem_curta(erro)


def test_erro_desconhecido_vira_frase_curta():
    mensagem = mensagem_curta(ValueError("algo estranho\nlinha 2 com muito detalhe técnico"))
    assert mensagem.startswith("Erro inesperado: algo estranho")
    assert "linha 2" not in mensagem