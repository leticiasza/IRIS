from pathlib import Path

from starlette.requests import Request

from iris.api import MAX_IPS_TOKEN, _LimitadorToken, _ip_cliente
from iris.config import Config, RAIZ


def test_config_container_values_are_environment_driven(monkeypatch, tmp_path):
    monkeypatch.setenv("IRIS_HOST", "0.0.0.0")
    monkeypatch.setenv("PORT", "9123")
    monkeypatch.setenv("IRIS_DATA_DIR", str(tmp_path / "dados"))
    monkeypatch.setenv("IRIS_MODEL_DIR", "/app/modelos")
    monkeypatch.setenv("IRIS_CONFIAR_PROXY", "1")
    monkeypatch.setenv("IRIS_AQUECER_MODELOS", "true")
    monkeypatch.setenv("IRIS_WHISPER_MODELO", "base")

    cfg = Config()

    assert cfg.host == "0.0.0.0"
    assert cfg.port == 9123
    assert cfg.pasta_dados == tmp_path / "dados"
    assert cfg.pasta_modelos == Path("/app/modelos")
    assert cfg.confiar_proxy is True
    assert cfg.aquecer_modelos is True
    assert cfg.modelo_whisper == "base"


def test_config_local_preserva_host_e_modelo_padrao(monkeypatch):
    for nome in (
        "IRIS_HOST", "PORT", "IRIS_DATA_DIR", "IRIS_MODEL_DIR",
        "IRIS_CONFIAR_PROXY", "IRIS_AQUECER_MODELOS", "IRIS_WHISPER_MODELO",
    ):
        monkeypatch.delenv(nome, raising=False)

    cfg = Config()

    assert cfg.host == "127.0.0.1"
    assert cfg.port == 8000
    assert cfg.pasta_dados == RAIZ / "data"
    assert cfg.pasta_modelos == RAIZ / "data" / "models"
    assert cfg.modelo_whisper == "small"


def test_modelos_locais_usam_diretorio_de_dados_configurado(monkeypatch, tmp_path):
    monkeypatch.setenv("IRIS_DATA_DIR", str(tmp_path / "iris-data"))
    monkeypatch.delenv("IRIS_MODEL_DIR", raising=False)

    assert Config().pasta_modelos == tmp_path / "iris-data" / "models"


def test_ip_encaminhado_so_e_usado_com_confianca_explicita():
    request = Request({
        "type": "http",
        "method": "GET",
        "path": "/",
        "headers": [(b"x-real-ip", b"203.0.113.9")],
        "client": ("10.0.0.2", 1234),
        "server": ("127.0.0.1", 8000),
    })

    assert _ip_cliente(request, False) == "10.0.0.2"
    assert _ip_cliente(request, True) == "203.0.113.9"


def test_bloqueio_token_tem_janela_ttl_e_limite_de_memoria():
    limitador = _LimitadorToken(max_ips=2)
    for tentativa in range(9):
        assert limitador.falha("198.51.100.1", float(tentativa)) is False
    assert limitador.falha("198.51.100.1", 9.0) is True
    assert limitador.bloqueado("198.51.100.1", 10.0) is True
    assert limitador.bloqueado("198.51.100.1", 68.9) is True
    assert limitador.bloqueado("198.51.100.1", 69.0) is False

    limitador.falha("198.51.100.2", 71.0)
    limitador.falha("198.51.100.3", 72.0)
    assert len(limitador._itens) <= 2
    assert MAX_IPS_TOKEN == 10_000
