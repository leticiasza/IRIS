import numpy as np
import pytest
from collections import deque
from queue import Empty

from iris.voice import microfone
from iris.voice.microfone import CONTINUAR, DESISTIR, FIM, DetectorDeFala, ParametrosEscuta
from iris.interface import terminal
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


class _FilaDeterministica:
    def __init__(self, proximo_bloco):
        self.proximo_bloco = proximo_bloco
        self.queue = deque()
        self.timeouts = []

    def put(self, item):
        self.queue.append(item)

    def get(self, timeout):
        self.timeouts.append(timeout)
        if not self.queue:
            self.proximo_bloco()
            if not self.queue:
                raise Empty
        return self.queue.popleft()


class _FluxoSimulado:
    def __init__(self, callback, blocksize, calibracao, pos_bipe):
        self.callback = callback
        self.blocksize = blocksize
        self.blocos = iter([*calibracao, *pos_bipe])

    def __enter__(self):
        return self

    def __exit__(self, *_):
        return False

    def enviar(self, nivel):
        dados = np.full((self.blocksize, 1), nivel, dtype=np.int16)
        self.callback(dados, self.blocksize, None, None)

    def proximo(self):
        try:
            self.enviar(next(self.blocos))
        except StopIteration:
            return None
        return True


def _gravar_simulado(monkeypatch, calibracao, fala, parametros=None):
    fluxo = None

    def criar_fluxo(**kwargs):
        nonlocal fluxo
        pos_bipe = [20000, *fala]  # Primeiro quadro após o bipe ainda pode conter seu final.
        fluxo = _FluxoSimulado(kwargs["callback"], kwargs["blocksize"], calibracao, pos_bipe)
        return fluxo

    monkeypatch.setattr(microfone.sd, "InputStream", criar_fluxo)
    monkeypatch.setattr(microfone.queue, "Queue", lambda: _FilaDeterministica(lambda: fluxo.proximo()))

    def bip(frequencia, _duracao_ms=120):
        if frequencia == 880:
            fluxo.enviar(20000)  # O som do bipe é descartado pelo callback.

    monkeypatch.setattr(microfone, "bip", bip)
    return microfone.gravar_ate_silencio(
        parametros or ParametrosEscuta(silencio_final=0.2, espera_maxima=1),
        taxa=100,
        duracao_bloco=0.1,
    )


def test_microfone_sem_audio_lanca_erro_claro(monkeypatch):
    monkeypatch.setattr(microfone, "TEMPO_ESPERA_AUDIO", 2.0)
    monkeypatch.setattr(microfone.sd, "InputStream", lambda **kwargs: _FluxoSimulado(kwargs["callback"], kwargs["blocksize"], [], []))
    monkeypatch.setattr(microfone.queue, "Queue", lambda: _FilaDeterministica(lambda: None))
    with pytest.raises(RuntimeError, match="Não chegou áudio do microfone em até 2 segundos"):
        microfone.gravar_ate_silencio(ParametrosEscuta())


def test_interface_mostra_erro_de_microfone_em_portugues(monkeypatch, repo, capsys):
    chamadas = iter(["", "sair"])
    monkeypatch.setattr("builtins.input", lambda _prompt: next(chamadas))
    monkeypatch.setattr(terminal, "gravar_ate_silencio", lambda _escuta: (_ for _ in ()).throw(
        RuntimeError("Não chegou áudio do microfone em até 2 segundos. Verifique o microfone e tente novamente.")
    ))
    terminal.executar(object(), repo, transcritor=object())
    assert "Erro inesperado: Não chegou áudio do microfone em até 2 segundos" in capsys.readouterr().out


def test_calibracao_silenciosa_usa_piso_e_nao_grava_calibracao_ou_bipe(monkeypatch):
    audio, ruido, limiar = _gravar_simulado(monkeypatch, [0] * 5, [600, 0, 0])
    assert ruido == 0
    assert limiar == 300
    assert audio[:, 0].reshape(3, 10)[:, 0].tolist() == [600, 0, 0]


def test_calibracao_ruidosa_eleva_limiar(monkeypatch):
    _, ruido, limiar = _gravar_simulado(monkeypatch, [200] * 5, [700, 0, 0])
    assert ruido == 200
    assert limiar == 600


def test_pico_isolado_na_calibracao_nao_eleva_limite(monkeypatch):
    _, ruido, limiar = _gravar_simulado(monkeypatch, [100, 100, 3000, 100, 100], [600, 0, 0])
    assert ruido == 100
    assert limiar == 300


def test_teto_calibrado_nao_reduz_piso_acima_de_1500(monkeypatch):
    parametros = ParametrosEscuta(limiar=2000, silencio_final=0.2, espera_maxima=1)
    _, _, limiar = _gravar_simulado(monkeypatch, [1000] * 5, [2500, 0, 0], parametros)
    assert limiar == 2000


def test_teto_limita_ruido_calibrado_a_1500(monkeypatch):
    _, ruido, limiar = _gravar_simulado(monkeypatch, [1000] * 5, [1600, 0, 0])
    assert ruido == 1000
    assert limiar == 1500


@pytest.mark.parametrize(
    "ajuste",
    [
        {"limiar": 0},
        {"silencio_final": 0},
        {"espera_maxima": -1},
        {"duracao_maxima": 0},
    ],
)
def test_parametros_de_escuta_invalidos_sao_rejeitados(ajuste):
    with pytest.raises(ValueError, match="deve ser maior que zero"):
        ParametrosEscuta(**(dict(silencio_final=1, espera_maxima=1, duracao_maxima=1) | ajuste))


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
