import io
import queue
import threading
import wave
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import sounddevice as sd

TAXA_AMOSTRAGEM = 16000  # 16 kHz, padrão para reconhecimento de fala

CONTINUAR = "continuar"
FIM = "fim"
DESISTIR = "desistir"
TEMPO_ESPERA_AUDIO = 2.0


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
    limiar: float = 300.0         # piso do volume mínimo para contar como fala
    silencio_final: float = 1.0   # segundos de silêncio, depois de falar, para encerrar
    espera_maxima: float = 6.0    # segundos esperando a pessoa começar a falar
    duracao_maxima: float = 15.0  # tempo máximo total de gravação

    def __post_init__(self) -> None:
        for nome in ("limiar", "silencio_final", "espera_maxima", "duracao_maxima"):
            if getattr(self, nome) <= 0:
                raise ValueError(f"{nome} deve ser maior que zero")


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
) -> tuple[np.ndarray, float, float]:
    """Calibra o ruído e grava até o fim da fala; retorna áudio, ruído e limiar."""
    if taxa <= 0:
        raise ValueError("taxa deve ser maior que zero")
    if duracao_bloco <= 0:
        raise ValueError("duracao_bloco deve ser maior que zero")
    if parametros.limiar <= 0:
        raise ValueError("limiar deve ser maior que zero")

    tamanho = int(taxa * duracao_bloco)
    if tamanho <= 0:
        raise ValueError("taxa e duracao_bloco devem gerar blocos com pelo menos uma amostra")
    blocos_calibracao = max(1, round(0.5 / duracao_bloco))
    blocos: list[np.ndarray] = []
    fila: queue.Queue[np.ndarray] = queue.Queue()
    descartar = threading.Event()
    trava_fila = threading.Lock()

    def callback(dados, _quadros, _tempo, _status) -> None:
        with trava_fila:
            if not descartar.is_set():
                fila.put(dados.copy())

    with sd.InputStream(
        samplerate=taxa, channels=1, dtype="int16", blocksize=tamanho, callback=callback
    ):
        try:
            niveis_ruido = [nivel(fila.get(timeout=TEMPO_ESPERA_AUDIO)) for _ in range(blocos_calibracao)]
        except queue.Empty as erro:
            raise RuntimeError("Não chegou áudio do microfone em até 2 segundos. Verifique o microfone e tente novamente.") from erro
        ruido = float(np.median(niveis_ruido))
        limiar = max(parametros.limiar, min(1500.0, ruido * 3))

        # O callback descarta os quadros enquanto o bipe toca, sem descartar
        # os primeiros quadros capturados depois que ele termina.
        with trava_fila:
            fila.queue.clear()
            descartar.set()
        if sinais:
            bip(880)
        with trava_fila:
            fila.queue.clear()
            descartar.clear()

        if sinais:
            try:
                fila.get(timeout=TEMPO_ESPERA_AUDIO)  # Descarta o final do bipe.
            except queue.Empty as erro:
                raise RuntimeError("Não chegou áudio do microfone em até 2 segundos. Verifique o microfone e tente novamente.") from erro

        detector = DetectorDeFala(
            limiar,
            duracao_bloco,
            parametros.silencio_final,
            parametros.espera_maxima,
            parametros.duracao_maxima,
        )
        while True:
            try:
                dados = fila.get(timeout=TEMPO_ESPERA_AUDIO)
            except queue.Empty as erro:
                raise RuntimeError("Não chegou áudio do microfone em até 2 segundos. Verifique o microfone e tente novamente.") from erro
            blocos.append(dados)
            estado = detector.processar(nivel(dados))
            if estado in (FIM, DESISTIR):
                if estado == DESISTIR:
                    blocos = []
                break

    if sinais:
        bip(440)
    audio = np.concatenate(blocos) if blocos else np.zeros((0, 1), dtype=np.int16)
    return audio, ruido, limiar
