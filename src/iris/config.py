import os
from dataclasses import dataclass, field
from pathlib import Path

from dotenv import load_dotenv

RAIZ = Path(__file__).resolve().parents[2]
load_dotenv(RAIZ / ".env")


@dataclass(frozen=True)
class Config:
    nome: str = "IRIS"
    versao: str = "0.1.0"
    idioma: str = "pt-BR"
    pasta_dados: Path = field(default_factory=lambda: Path(os.getenv("IRIS_DATA_DIR", str(RAIZ / "data"))))
    pasta_modelos: Path = field(default_factory=lambda: Path(os.getenv(
        "IRIS_MODEL_DIR",
        str(Path(os.getenv("IRIS_DATA_DIR", str(RAIZ / "data"))) / "models"),
    )))
    host: str = field(default_factory=lambda: os.getenv("IRIS_HOST", "127.0.0.1"))
    port: int = field(default_factory=lambda: int(os.getenv("PORT", "8000")))
    confiar_proxy: bool = field(default_factory=lambda: os.getenv("IRIS_CONFIAR_PROXY", "0").lower() in {"1", "true", "yes"})
    aquecer_modelos: bool = field(default_factory=lambda: os.getenv("IRIS_AQUECER_MODELOS", "false").lower() == "true")
    modo_debug: bool = os.getenv("IRIS_DEBUG", "false").lower() == "true"
    gemini_api_key: str = os.getenv("GEMINI_API_KEY", "")
    modelo_gemini: str = os.getenv("IRIS_MODELO", "gemini-3.5-flash")
    modelo_reserva: str = os.getenv("IRIS_MODELO_RESERVA", "gemini-3.5-flash")
    timeout_segundos: float = float(os.getenv("IRIS_TIMEOUT_SEGUNDOS", "15"))
    voz_ativa: bool = os.getenv("IRIS_VOZ", "true").lower() == "true"
    voz_velocidade: int = int(os.getenv("IRIS_VOZ_VELOCIDADE", "180"))
    transcricao: str = os.getenv("IRIS_TRANSCRICAO", "local")
    modelo_whisper: str = field(default_factory=lambda: os.getenv("IRIS_WHISPER_MODELO", "small"))
    nivel_minimo_mic: int = int(os.getenv("IRIS_NIVEL_MINIMO", "300"))
    silencio_final_segundos: float = float(os.getenv("IRIS_SILENCIO_FINAL", "1.0"))
    espera_fala_segundos: float = float(os.getenv("IRIS_ESPERA_FALA", "6"))
    fala_maxima_segundos: float = float(os.getenv("IRIS_FALA_MAXIMA", "15"))
    api_token: str = field(default_factory=lambda: os.getenv("IRIS_API_TOKEN", ""), repr=False)

    def modelos(self) -> list[str]:
        """Principal primeiro, reserva depois, sem repetir nem aceitar vazio."""
        lista = []
        for modelo in (self.modelo_gemini, self.modelo_reserva):
            if modelo and modelo not in lista:
                lista.append(modelo)
        return lista
