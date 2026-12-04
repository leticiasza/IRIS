import pyttsx3

from iris.voice.falante import Falante
from iris.voice.texto import limpar_para_fala


class FalantePyttsx3(Falante):
    def __init__(self, velocidade: int = 180, volume: float = 1.0) -> None:
        self._velocidade = velocidade
        self._volume = volume
        self._voz_id = self._escolher_voz_ptbr()

    @staticmethod
    def _escolher_voz_ptbr() -> str | None:
        engine = pyttsx3.init()
        try:
            for voz in engine.getProperty("voices"):
                id_voz = voz.id.lower()
                nome = voz.name.lower()
                if "pt-br" in id_voz or "portuguese" in nome or "brazil" in nome:
                    return voz.id
        finally:
            engine.stop()
        return None

    def falar(self, texto: str) -> None:
        texto = limpar_para_fala(texto)
        if not texto:
            return
        # Um engine novo a cada fala evita um bug conhecido do pyttsx3 no Windows,
        # em que a voz para de funcionar depois da primeira frase.
        engine = pyttsx3.init()
        engine.setProperty("rate", self._velocidade)
        engine.setProperty("volume", self._volume)
        if self._voz_id:
            engine.setProperty("voice", self._voz_id)
        engine.say(texto)
        engine.runAndWait()
        engine.stop()