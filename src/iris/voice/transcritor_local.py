from pathlib import Path

import numpy as np

from iris.voice.transcritor import Transcritor

TAXA_ESPERADA = 16000


def para_float32(audio: np.ndarray) -> np.ndarray:
    """Converte o áudio do microfone (int16) para o formato do Whisper (float32, de -1 a 1)."""
    return audio.reshape(-1).astype(np.float32) / 32768.0


class TranscritorLocal(Transcritor):
    """Reconhecimento de fala que roda no próprio computador, sem internet e sem cota."""

    def __init__(self, nome_modelo: str = "small", idioma: str = "pt", pasta_modelos: Path | None = None) -> None:
        # Importado aqui para que o resto do projeto (e os testes) não carregue
        # a biblioteca pesada se ela não for usada.
        from faster_whisper import WhisperModel

        self._idioma = idioma
        opcoes = {"download_root": str(pasta_modelos)} if pasta_modelos is not None else {}
        self._modelo = WhisperModel(nome_modelo, device="cpu", compute_type="int8", **opcoes)

    def transcrever(self, audio: np.ndarray, taxa: int) -> str:
        if taxa != TAXA_ESPERADA:
            raise ValueError(f"O Whisper espera {TAXA_ESPERADA} Hz, mas recebeu {taxa} Hz.")
        segmentos, _ = self._modelo.transcribe(
            para_float32(audio),
            language=self._idioma,
            beam_size=1,       # mais rápido, com perda mínima de precisão
            initial_prompt="Íris",
            vad_filter=True,   # ignora trechos de silêncio, o que evita o Whisper "inventar" falas
            vad_parameters={"min_speech_duration_ms": 100},
            no_speech_threshold=0.6,
            condition_on_previous_text=False,
        )
        return " ".join(
            segmento.text.strip()
            for segmento in segmentos
            if segmento.no_speech_prob <= 0.6 and segmento.text.strip()
        ).strip()
