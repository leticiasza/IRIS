import io
import wave

import numpy as np
import pytest

from iris.voice.microfone import TAXA_AMOSTRAGEM, nivel, para_wav_bytes
from iris.voice.texto import limpar_para_fala


def test_limpar_remove_markdown():
    assert limpar_para_fala("**Olá** _mundo_ # título") == "Olá mundo título"


def test_limpar_normaliza_espacos():
    assert limpar_para_fala("  oi \n  tudo   bem  ") == "oi tudo bem"


def test_limpar_so_simbolos_vira_vazio():
    assert limpar_para_fala("***") == ""


def test_nivel_de_silencio_e_zero():
    assert nivel(np.zeros(1000, dtype=np.int16)) == 0.0


def test_nivel_de_sinal_constante():
    assert nivel(np.full(1000, 500, dtype=np.int16)) == pytest.approx(500)


def test_wav_em_memoria_e_valido():
    audio = np.zeros(TAXA_AMOSTRAGEM, dtype=np.int16)
    with wave.open(io.BytesIO(para_wav_bytes(audio)), "rb") as arquivo:
        assert arquivo.getnchannels() == 1
        assert arquivo.getframerate() == TAXA_AMOSTRAGEM
        assert arquivo.getnframes() == TAXA_AMOSTRAGEM