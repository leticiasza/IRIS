import numpy as np
import sys
from types import SimpleNamespace

from iris.voice.transcritor_local import para_float32
from iris.voice.transcritor_local import TranscritorLocal


def test_converte_para_float32_normalizado():
    audio = np.array([[0], [16384], [-32768]], dtype=np.int16)
    resultado = para_float32(audio)
    assert resultado.dtype == np.float32
    assert resultado.shape == (3,)
    assert resultado[0] == 0.0
    assert resultado[1] == 0.5
    assert resultado[2] == -1.0


def test_whisper_usa_pt_beam_baixo_e_descarta_alucinacao_em_silencio(monkeypatch):
    chamada = {}

    class ModeloFalso:
        def transcribe(self, audio, **opcoes):
            chamada["audio"] = audio
            chamada.update(opcoes)
            return iter([
                SimpleNamespace(text="  fala reconhecida ", no_speech_prob=0.1),
                SimpleNamespace(text="texto alucinado", no_speech_prob=0.9),
                SimpleNamespace(text="  ", no_speech_prob=0.1),
            ]), None

    class WhisperFalso:
        def __init__(self, nome, **opcoes):
            chamada["nome"] = nome
            chamada["modelo_opcoes"] = opcoes

        def transcribe(self, audio, **opcoes):
            return ModeloFalso().transcribe(audio, **opcoes)

    monkeypatch.setitem(sys.modules, "faster_whisper", SimpleNamespace(WhisperModel=WhisperFalso))
    transcritor = TranscritorLocal("small", idioma="pt")
    resultado = transcritor.transcrever(np.zeros(16000, dtype=np.int16), 16000)

    assert resultado == "fala reconhecida"
    assert chamada["nome"] == "small"
    assert chamada["modelo_opcoes"] == {"device": "cpu", "compute_type": "int8"}
    assert chamada["language"] == "pt"
    assert chamada["beam_size"] == 1
    assert chamada["initial_prompt"] == "Íris"
    assert chamada["vad_filter"] is True
    assert chamada["vad_parameters"] == {"min_speech_duration_ms": 100}
    assert chamada["no_speech_threshold"] == 0.6
    assert chamada["condition_on_previous_text"] is False
