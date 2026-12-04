import io
import wave
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import sounddevice as sd

TAXA_AMOSTRAGEM = 16000  # 16 kHz, padrão para reconhecimento de fala

CONTINUAR = "continuar"
FIM = "fim"
DESISTIR = "desistir"


def gravar(segundos: float, taxa: int = TAXA_AMOSTRAGEM) -> np.ndarray:
    """Grava áudio mono do microfone padrão e devolve um array int16."""
    audio = sd.rec(int(segundos * taxa), samplerate=taxa, channels=1, dtype="int16")
    sd.wait()
    return audio


def nivel(audio: np.ndarray) -> float:
    """Volume médio (RMS) do áudio. Perto de 0 significa silêncio."""
    return float(np.sqrt(np.mean(audio.astype(np.float64) ** 2)))


def salvar_wav(audio: np.ndarray, caminho: Path, taxa: int = TAXA_AMOSTRAGEM) -> None:
    with wave.open(str(caminho), "wb") as arquivo:
        arquivo.setnchannels(1)
        arquivo.setsampwidth(2)  # 16 bits
        arquivo.setframerate(taxa)
        arquivo.writeframes(audio.tobytes())


def para_wav_bytes(audio: np.ndarray, taxa: int = TAXA_AMOSTRAGEM) -> bytes:
    """Converte o áudio para WAV em memória, sem gravar arquivo no disco."""
    buffer = io.BytesIO()
    with wave.open(buffer, "wb") as arquivo:
        arquivo.setnchannels(1)
        arquivo.setsampwidth(2)
        arquivo.setframerate(taxa)
        arquivo.writeframes(audio.tobytes())
    return buffer.getvalue()


@dataclass(frozen=True)
class ParametrosEscuta:
    limiar: float = 100.0         # volume mínimo para contar como fala
    silencio_final: float = 1.0   # segundos de silêncio, depois de falar, para encerrar
    espera_maxima: float = 6.0    # segundos esperando a pessoa começar a falar
    duracao_maxima: float = 15.0  # tempo máximo total de gravação


class DetectorDeFala:
    """Decide, bloco a bloco, se a pessoa já terminou de falar.

    Não usa o microfone: recebe só o volume de cada bloco, o que o torna testável.
    """

    def __init__(
        self,
        limiar: float,
        duracao_bloco: float,
        silencio_final: float,
        espera_maxima: float,
        duracao_maxima: float,
    ) -> None:
        self._limiar = limiar
        self._duracao_bloco = duracao_bloco
        self._silencio_final = silencio_final
        self._espera_maxima = espera_maxima
        self._duracao_maxima = duracao_maxima
        self._tempo = 0.0
        self._silencio = 0.0
        self._falou = False

    def processar(self, nivel_bloco: float) -> str:
        self._tempo += self._duracao_bloco
        if nivel_bloco >= self._limiar:
            self._falou = True
            self._silencio = 0.0
        elif self._falou:
            self._silencio += self._duracao_bloco

        if self._falou and self._silencio >= self._silencio_final:
            return FIM
        if self._falou and self._tempo >= self._duracao_maxima:
            return FIM
        if not self._falou and self._tempo >= self._espera_maxima:
            return DESISTIR
        return CONTINUAR


def bip(frequencia: int = 880, duracao_ms: int = 120) -> None:
    """Sinal sonoro (só no Windows). Se não funcionar, segue em silêncio."""
    try:
        import winsound

        winsound.Beep(frequencia, duracao_ms)
    except Exception:
        pass


def gravar_ate_silencio(
    parametros: ParametrosEscuta,
    taxa: int = TAXA_AMOSTRAGEM,
    duracao_bloco: float = 0.1,
    sinais: bool = True,
) -> np.ndarray:
    """Grava até a pessoa terminar de falar. Devolve áudio vazio se ninguém falou."""
    detector = DetectorDeFala(
        parametros.limiar,
        duracao_bloco,
        parametros.silencio_final,
        parametros.espera_maxima,
        parametros.duracao_maxima,
    )
    tamanho = int(taxa * duracao_bloco)
    blocos = []
    if sinais:
        bip(880)
    with sd.InputStream(samplerate=taxa, channels=1, dtype="int16", blocksize=tamanho) as fluxo:
        while True:
            dados, _ = fluxo.read(tamanho)
            blocos.append(dados.copy())
            estado = detector.processar(nivel(dados))
            if estado == FIM:
                break
            if estado == DESISTIR:
                blocos = []
                break
    if sinais:
        bip(440)
    if not blocos:
        return np.zeros((0, 1), dtype=np.int16)
    return np.concatenate(blocos)