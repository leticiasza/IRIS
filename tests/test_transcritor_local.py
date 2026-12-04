import numpy as np

from iris.voice.transcritor_local import para_float32


def test_converte_para_float32_normalizado():
    audio = np.array([[0], [16384], [-32768]], dtype=np.int16)
    resultado = para_float32(audio)
    assert resultado.dtype == np.float32
    assert resultado.shape == (3,)
    assert resultado[0] == 0.0
    assert resultado[1] == 0.5
    assert resultado[2] == -1.0