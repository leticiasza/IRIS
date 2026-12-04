import numpy as np

from iris.voice.microfone import CONTINUAR, DESISTIR, FIM, DetectorDeFala
from iris.voice.transcritor import Transcritor, TranscritorComReserva


def _detector(**ajustes):
    base = dict(limiar=100, duracao_bloco=0.5, silencio_final=1.0, espera_maxima=2.0, duracao_maxima=5.0)
    base.update(ajustes)
    return DetectorDeFala(**base)


def _rodar(detector, niveis):
    for nivel in niveis:
        estado = detector.processar(nivel)
        if estado != CONTINUAR:
            return estado
    return CONTINUAR


def test_so_silencio_desiste():
    assert _rodar(_detector(), [0] * 10) == DESISTIR


def test_ruido_baixo_nao_conta_como_fala():
    assert _rodar(_detector(), [50] * 10) == DESISTIR


def test_fala_seguida_de_silencio_termina():
    assert _rodar(_detector(), [500, 500, 0, 0]) == FIM


def test_pausa_curta_nao_encerra():
    assert _rodar(_detector(), [500, 0, 500, 0, 500]) == CONTINUAR


def test_fala_sem_parar_corta_no_limite():
    assert _rodar(_detector(), [500] * 20) == FIM


class _Falha(Transcritor):
    def transcrever(self, audio, taxa):
        raise RuntimeError("falhou")


class _Ok(Transcritor):
    def transcrever(self, audio, taxa):
        return "ok"


def test_transcritor_usa_reserva_quando_o_principal_falha():
    audio = np.zeros((10, 1), dtype=np.int16)
    assert TranscritorComReserva(_Falha(), _Ok()).transcrever(audio, 16000) == "ok"


def test_transcritor_sem_reserva_propaga_o_erro():
    audio = np.zeros((10, 1), dtype=np.int16)
    try:
        TranscritorComReserva(_Falha(), None).transcrever(audio, 16000)
    except RuntimeError:
        return
    raise AssertionError("era esperado um erro")