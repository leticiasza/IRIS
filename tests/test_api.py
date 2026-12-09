from io import BytesIO
from concurrent.futures import ThreadPoolExecutor
import logging
import wave
from threading import Event

from fastapi.testclient import TestClient
import numpy as np
from PIL import Image
import pytest

from iris.api import MAX_FOTO_BYTES, _problema_qualidade_objetos, criar_app, detectar_pedido_visual
from iris.config import Config


class ModeloFalso:
    def __init__(self):
        self.mensagens = []
        self.contextos = []
        self.reinicios = 0
        self.inicio_resposta = Event()
        self.liberar_resposta = Event()
        self.bloquear_resposta = False

    def responder(self, texto):
        self.mensagens.append(texto)
        if self.bloquear_resposta:
            self.inicio_resposta.set()
            if not self.liberar_resposta.wait(timeout=5):
                raise TimeoutError("tempo de teste excedido")
        return "Resposta simulada."

    def registrar_contexto_visual(self, pergunta, descricao):
        self.contextos.append((pergunta, descricao))

    def reiniciar(self):
        self.reinicios += 1
        self.contextos.clear()

    def atualizar_instrucao(self, instrucao):
        pass


class DescritorFalso:
    def __init__(self):
        self.chamadas = []

    def descrever(self, imagem_jpg, pergunta=""):
        self.chamadas.append((imagem_jpg, pergunta))
        return "Uma caneca azul sobre a mesa."


class DetectorFalso:
    def __init__(self):
        self.chamadas = []

    @property
    def carregado(self):
        return True

    def detectar(self, imagem):
        self.chamadas.append(imagem)
        return "1 caneca, no centro."


class TranscritorFalso:
    def __init__(self, texto="Diga algo para a IRIS."):
        self.texto = texto
        self.chamadas = []

    def transcrever(self, audio, taxa):
        self.chamadas.append((audio.copy(), taxa))
        return self.texto


class VigiaFalso:
    def __init__(self, resultado=None, bloquear=False):
        self.resultado = resultado or {"alerta": True, "mensagem": "Obstáculo perto à frente", "urgencia": "alta"}
        self.bloquear = bloquear
        self.inicio = Event()
        self.liberar = Event()
        self.chamadas = []

    def analisar(self, imagem_jpg):
        self.chamadas.append(imagem_jpg)
        if self.bloquear:
            self.inicio.set()
            if not self.liberar.wait(timeout=5):
                raise TimeoutError("tempo de teste excedido")
        if isinstance(self.resultado, Exception):
            raise self.resultado
        return self.resultado


class ErroGeminiFalso(Exception):
    def __init__(self, codigo):
        super().__init__("erro simulado")
        self.code = codigo


def _cliente(tmp_path, transcritor=None, debug=False, vigia=None):
    modelo = ModeloFalso()
    descritor = DescritorFalso()
    detector = DetectorFalso()
    cfg = Config(api_token="teste-seguro", pasta_dados=tmp_path, modo_debug=debug)
    vigia = vigia or VigiaFalso()
    app = criar_app(
        cfg, modelo=modelo, descritor=descritor, detector=detector,
        transcritor=transcritor, vigia=vigia,
    )
    return TestClient(app), modelo, descritor, detector


def _foto(formato="PNG", tamanho=(8, 6), cor="blue"):
    buffer = BytesIO()
    Image.new("RGB", tamanho, color=cor).save(buffer, format=formato)
    return buffer.getvalue()


def _headers():
    return {"Authorization": "Bearer teste-seguro"}


def _wav(taxa=16000, canais=1, largura=2, quadros=3200):
    buffer = BytesIO()
    with wave.open(buffer, "wb") as arquivo:
        arquivo.setnchannels(canais)
        arquivo.setsampwidth(largura)
        arquivo.setframerate(taxa)
        arquivo.writeframes((b"\x10\x00" * canais * quadros))
    return buffer.getvalue()


def _enviar_audio(cliente, audio, ativacao, headers=None):
    return cliente.post(
        "/audio",
        data={"ativacao": str(ativacao).lower()},
        files={"audio": ("trecho.wav", audio, "audio/wav")},
        headers=headers or _headers(),
    )


def test_api_exige_token_igual_para_ausente_e_incorreto(tmp_path):
    cliente, *_ = _cliente(tmp_path)
    ausente = cliente.post("/mensagem", json={"texto": "Olá"})
    incorreto = cliente.post(
        "/mensagem", json={"texto": "Olá"}, headers={"Authorization": "Bearer errado"}
    )
    assert ausente.status_code == incorreto.status_code == 401
    assert ausente.json() == incorreto.json() == {"erro": "Token inválido."}
    audio_ausente = cliente.post("/audio", data={"ativacao": "true"}, files={"audio": ("a.wav", _wav(), "audio/wav")})
    audio_incorreto = cliente.post("/audio", data={"ativacao": "true"}, files={"audio": ("a.wav", _wav(), "audio/wav")}, headers={"Authorization": "Bearer errado"})
    assert audio_ausente.status_code == audio_incorreto.status_code == 401
    assert audio_ausente.json() == audio_incorreto.json() == {"erro": "Token inválido."}
    vigia_ausente = cliente.post("/vigia", files={"foto": ("a.png", _foto(), "image/png")})
    assert vigia_ausente.status_code == 401


def test_api_bloqueia_ip_apos_dez_falhas_de_token(tmp_path):
    cliente, *_ = _cliente(tmp_path)
    for _ in range(9):
        assert cliente.post("/mensagem", json={"texto": "oi"}, headers={"Authorization": "Bearer errado"}).status_code == 401
    bloqueada = cliente.post("/mensagem", json={"texto": "oi"}, headers={"Authorization": "Bearer errado"})
    correta = cliente.post("/mensagem", json={"texto": "oi"}, headers=_headers())
    assert bloqueada.status_code == correta.status_code == 429
    assert bloqueada.json() == correta.json() == {"erro": "Muitas tentativas. Aguarde antes de tentar novamente."}


def test_saude_fica_disponivel_enquanto_rotas_pesadas_aguardam_aquecimento(tmp_path):
    iniciou = Event()
    liberar = Event()

    class TranscritorBloqueante:
        def transcrever(self, audio, taxa):
            iniciou.set()
            liberar.wait(timeout=5)
            return ""

    cfg = Config(api_token="teste-seguro", pasta_dados=tmp_path, aquecer_modelos=True)
    app = criar_app(
        cfg,
        modelo=ModeloFalso(),
        descritor=DescritorFalso(),
        detector=DetectorFalso(),
        transcritor=TranscritorBloqueante(),
        vigia=VigiaFalso(),
    )
    try:
        with TestClient(app) as cliente:
            assert cliente.get("/saude").status_code == 200
            assert iniciou.wait(timeout=2)
            resposta = cliente.post("/mensagem", json={"texto": "oi"}, headers=_headers())
            assert resposta.status_code == 503
            assert resposta.json() == {"erro": "Iniciando, tente de novo."}
    finally:
        liberar.set()


def test_saude_e_pagina_web_nao_exigem_token(tmp_path):
    cliente, *_ = _cliente(tmp_path)
    assert cliente.get("/saude").json() == {"estado": "ok"}
    pagina = cliente.get("/")
    assert pagina.status_code == 200
    assert "IRIS" in pagina.text
    assert pagina.headers["cache-control"] == "no-cache"
    javascript = cliente.get("/app.js")
    assert javascript.status_code == 200
    assert javascript.headers["cache-control"] == "no-cache"
    css = cliente.get("/estilo.css")
    assert css.status_code == 200
    assert css.headers["cache-control"] == "no-cache"
    worklet = cliente.get("/voice-worklet.js")
    assert worklet.status_code == 200
    assert "registerProcessor" in worklet.text


def test_mensagem_ver_contexto_visual_e_novo(tmp_path):
    cliente, modelo, descritor, _ = _cliente(tmp_path)
    resposta = cliente.post("/mensagem", json={"texto": "Oi"}, headers=_headers())
    assert resposta.json() == {"resposta": "Resposta simulada."}

    resposta = cliente.post(
        "/ver",
        data={"pergunta": "Qual é a cor?"},
        files={"foto": ("foto.png", _foto(), "image/png")},
        headers=_headers(),
    )
    assert resposta.json() == {"descricao": "Uma caneca azul sobre a mesa."}
    assert descritor.chamadas[0][1] == "Qual é a cor?"
    assert modelo.contextos == [("Qual é a cor?", "Uma caneca azul sobre a mesa.")]

    assert cliente.post("/novo", headers=_headers()).status_code == 200
    assert modelo.reinicios == 1
    assert modelo.contextos == []


def test_ver_sem_pergunta_registra_pedido_padrao(tmp_path):
    cliente, modelo, _, _ = _cliente(tmp_path)
    resposta = cliente.post(
        "/ver",
        files={"foto": ("foto.webp", _foto("WEBP"), "image/webp")},
        headers=_headers(),
    )
    assert resposta.status_code == 200
    assert modelo.contextos[0][0] == "Descreva a imagem."


def test_ver_devolve_descricao_mesmo_se_registro_do_contexto_falhar(tmp_path):
    cliente, modelo, _, _ = _cliente(tmp_path)

    def falhar_registro(_pergunta, _descricao):
        raise RuntimeError("falha simulada")

    modelo.registrar_contexto_visual = falhar_registro
    resposta = cliente.post(
        "/ver",
        files={"foto": ("foto.png", _foto(), "image/png")},
        headers=_headers(),
    )
    assert resposta.status_code == 200
    assert resposta.json() == {"descricao": "Uma caneca azul sobre a mesa."}


def test_ver_com_falha_nao_registra_contexto(tmp_path):
    cliente, modelo, descritor, _ = _cliente(tmp_path)

    def falhar(_imagem, _pergunta):
        raise RuntimeError("falha simulada")

    descritor.descrever = falhar
    resposta = cliente.post(
        "/ver",
        data={"pergunta": "O que está na minha frente?"},
        files={"foto": ("foto.png", _foto(), "image/png")},
        headers=_headers(),
    )

    assert resposta.status_code == 502
    assert modelo.contextos == []


def test_objetos_recebe_imagem_decodificada_sem_enviar_para_fora(tmp_path, monkeypatch):
    monkeypatch.setattr("iris.api._problema_qualidade_objetos", lambda _imagem: None)
    cliente, _, _, detector = _cliente(tmp_path)
    resposta = cliente.post(
        "/objetos",
        files={"foto": ("foto.jpg", _foto("JPEG"), "image/jpeg")},
        headers=_headers(),
    )
    assert resposta.json() == {"objetos": "1 caneca, no centro."}
    assert detector.chamadas[0].shape == (6, 8, 3)


def test_rejeita_foto_corrompida_formato_invalido_e_lado_acima_do_limite(tmp_path):
    cliente, *_ = _cliente(tmp_path)
    headers = _headers()
    corrompida = cliente.post(
        "/ver", files={"foto": ("ruim.png", b"nao e imagem", "image/png")}, headers=headers
    )
    gif = cliente.post(
        "/ver", files={"foto": ("foto.gif", _foto("GIF"), "image/gif")}, headers=headers
    )
    gigante = cliente.post(
        "/ver",
        files={"foto": ("grande.png", _foto(tamanho=(8001, 1)), "image/png")},
        headers=headers,
    )
    assert corrompida.status_code == 400
    assert gif.status_code == 415
    assert gigante.status_code == 413


def test_rejeita_foto_maior_que_8_mb_em_fluxo(tmp_path):
    cliente, *_ = _cliente(tmp_path)
    resposta = cliente.post(
        "/ver",
        files={"foto": ("grande.png", b"x" * (MAX_FOTO_BYTES + 1), "image/png")},
        headers=_headers(),
    )
    assert resposta.status_code == 413
    assert resposta.json() == {"erro": "A foto excede o limite de 8 MB."}


def test_app_nao_inicia_sem_token(tmp_path):
    cfg = Config(api_token="", pasta_dados=tmp_path)
    try:
        criar_app(cfg)
    except RuntimeError as erro:
        assert "IRIS_API_TOKEN" in str(erro)
    else:
        raise AssertionError("A API deveria exigir IRIS_API_TOKEN.")


def test_audio_sem_ativacao_envia_transcricao_a_mensagem(tmp_path):
    transcritor = TranscritorFalso("Qual é a previsão do tempo?")
    cliente, modelo, _, _ = _cliente(tmp_path, transcritor)
    resposta = _enviar_audio(cliente, _wav(), False)
    assert resposta.status_code == 200
    assert resposta.json() == {
        "transcricao": "Qual é a previsão do tempo?",
        "resposta": "Resposta simulada.",
    }
    assert modelo.mensagens == ["Qual é a previsão do tempo?"]
    assert transcritor.chamadas[0][1] == 16000
    amostras, _taxa = transcritor.chamadas[0]
    assert len(amostras) == 3200 + 6400
    assert np.all(amostras[-6400:] == 0)


def test_audio_carrega_e_reaproveita_um_unico_transcritor(tmp_path, monkeypatch):
    import iris.voice.transcritor_local as modulo

    instancias = []

    class TranscritorCarregavel(TranscritorFalso):
        def __init__(self, nome_modelo, idioma):
            super().__init__("Pode me ajudar?")
            instancias.append((nome_modelo, idioma, self))

    monkeypatch.setattr(modulo, "TranscritorLocal", TranscritorCarregavel, raising=False)
    cliente, modelo, *_ = _cliente(tmp_path)

    primeira = _enviar_audio(cliente, _wav(), False)
    segunda = _enviar_audio(cliente, _wav(), False)

    assert primeira.status_code == segunda.status_code == 200
    assert len(instancias) == 1
    assert instancias[0][1] == "pt"
    assert len(instancias[0][2].chamadas) == 2
    assert modelo.mensagens == ["Pode me ajudar?", "Pode me ajudar?"]


def test_audio_sem_palavra_de_ativacao_nao_guarda_texto_nem_chama_modelo(tmp_path):
    transcritor = TranscritorFalso("O que há na minha frente?")
    cliente, modelo, _, _ = _cliente(tmp_path, transcritor)
    resposta = _enviar_audio(cliente, _wav(), True)
    assert resposta.json() == {"ativada": False}
    assert modelo.mensagens == []
    assert modelo.contextos == []


def test_detecta_pedido_visual_normalizado_e_evitar_falsos_positivos():
    assert detectar_pedido_visual("O QUE ESTÁ ESCRITO nesta placa?")
    assert detectar_pedido_visual("o que tem à frente!")
    assert detectar_pedido_visual("pode ler isso, por favor")
    assert detectar_pedido_visual("Tem algum obstáculo aqui?")
    assert not detectar_pedido_visual("Descreva")
    assert not detectar_pedido_visual("Não fique na minha frente")
    assert not detectar_pedido_visual("ler antes de sair")
    assert not detectar_pedido_visual("Tem alguma coisa para fazer hoje?")


def test_audio_com_pedido_visual_pede_imagem_sem_chamar_modelo(tmp_path):
    cliente, modelo, _, detector = _cliente(
        tmp_path, TranscritorFalso("Íris, o que está escrito nesta placa?")
    )

    resposta = _enviar_audio(cliente, _wav(), True)

    assert resposta.status_code == 200
    assert resposta.json() == {
        "ativada": True,
        "precisa_imagem": True,
        "pergunta": "o que está escrito nesta placa?",
    }
    assert modelo.mensagens == []
    assert modelo.contextos == []
    assert detector.chamadas == []


@pytest.mark.parametrize(
    "transcricao",
    [
        "Íris, o que tem na minha frente?",
        "iris o que tem na minha frente",
        "Íris, o que tem a minha frente?",
        "Eris, o que está diante de mim?",
        "Airis, o que vejo à frente?",
        "Iriz, o que tem aqui?",
        "Ires, o que você vê?",
        "Irys, descreva a imagem.",
        "Irish, o que está escrito?",
    ],
)
def test_audio_visual_com_variacoes_do_whisper_nao_chama_modelo(tmp_path, transcricao):
    cliente, modelo, _, _ = _cliente(tmp_path, TranscritorFalso(transcricao))

    resposta = _enviar_audio(cliente, _wav(), True)

    assert resposta.status_code == 200
    assert resposta.json()["ativada"] is True
    assert resposta.json()["precisa_imagem"] is True
    assert resposta.json()["pergunta"].lower().startswith(("o que", "descreva"))
    assert modelo.mensagens == []


def test_audio_visual_sem_repetir_ativacao_tambem_pede_imagem(tmp_path):
    cliente, modelo, _, _ = _cliente(tmp_path, TranscritorFalso("O que tem na minha frente?"))

    resposta = _enviar_audio(cliente, _wav(), False)

    assert resposta.status_code == 200
    assert resposta.json() == {
        "ativada": True,
        "precisa_imagem": True,
        "pergunta": "O que tem na minha frente?",
    }
    assert modelo.mensagens == []


def test_audio_com_pedido_nao_visual_segue_para_modelo(tmp_path):
    cliente, modelo, *_ = _cliente(tmp_path, TranscritorFalso("Íris, que horas são?"))

    resposta = _enviar_audio(cliente, _wav(), True)

    assert resposta.json() == {
        "ativada": True,
        "transcricao": "que horas são?",
        "resposta": "Resposta simulada.",
    }
    assert modelo.mensagens == ["que horas são?"]


def test_objetos_informa_imagem_escura_ou_sem_nitidez(tmp_path):
    cliente, _, _, detector = _cliente(tmp_path)
    escura = cliente.post(
        "/objetos",
        files={"foto": ("escura.png", _foto(cor="black"), "image/png")},
        headers=_headers(),
    )
    sem_nitidez = cliente.post(
        "/objetos",
        files={"foto": ("sem-nitidez.png", _foto(tamanho=(64, 64), cor="gray"), "image/png")},
        headers=_headers(),
    )
    assert "imagem está escura" in escura.json()["objetos"].lower()
    assert "sem nitidez" in sem_nitidez.json()["objetos"].lower()
    assert detector.chamadas == []


def _enviar_vigia(cliente, foto=None):
    return cliente.post(
        "/vigia",
        files={"foto": ("vigia.png", foto or _foto(), "image/png")},
        headers=_headers(),
    )


def test_vigia_responde_sem_alterar_historico_ou_salvar_foto(tmp_path):
    vigia = VigiaFalso()
    cliente, modelo, descritor, _ = _cliente(tmp_path, vigia=vigia)

    resposta = _enviar_vigia(cliente)

    assert resposta.status_code == 200
    assert resposta.json() == vigia.resultado
    assert len(vigia.chamadas) == 1
    assert modelo.mensagens == []
    assert modelo.contextos == []
    assert descritor.chamadas == []
    assert list(tmp_path.iterdir()) == []


def test_vigia_limitado_por_tres_segundos_retorna_ocupado(tmp_path):
    vigia = VigiaFalso({"alerta": False, "mensagem": "", "urgencia": "media"})
    cliente, *_ = _cliente(tmp_path, vigia=vigia)

    primeira = _enviar_vigia(cliente)
    segunda = _enviar_vigia(cliente)

    assert primeira.json() == {"alerta": False, "mensagem": "", "urgencia": "media"}
    assert segunda.json() == {"ocupado": True}
    assert len(vigia.chamadas) == 1


def test_vigia_com_lock_ocupado_retorna_imediatamente(tmp_path):
    vigia = VigiaFalso(bloquear=True)
    cliente, *_ = _cliente(tmp_path, vigia=vigia)
    with ThreadPoolExecutor(max_workers=2) as executor:
        primeira = executor.submit(_enviar_vigia, cliente)
        assert vigia.inicio.wait(timeout=5)
        segunda = _enviar_vigia(cliente)
        vigia.liberar.set()
        assert primeira.result(timeout=5).status_code == 200
    assert segunda.json() == {"ocupado": True}
    assert len(vigia.chamadas) == 1


@pytest.mark.parametrize(
    "resultado",
    [
        "{json inválido",
        {"alerta": False, "mensagem": "", "urgencia": "media", "extra": 1},
        {"alerta": "false", "mensagem": "", "urgencia": "media"},
    ],
)
def test_vigia_resposta_invalida_falha_fechado(tmp_path, resultado):
    cliente, *_ = _cliente(tmp_path, vigia=VigiaFalso(resultado))
    assert _enviar_vigia(cliente).json() == {"indisponivel": True, "motivo": "invalido"}


def test_vigia_erro_do_gemini_falha_fechado(tmp_path):
    cliente, *_ = _cliente(tmp_path, vigia=VigiaFalso(RuntimeError("quota")))
    assert _enviar_vigia(cliente).json() == {"indisponivel": True, "motivo": "erro"}


def test_vigia_distingue_cota_429(tmp_path):
    cliente, *_ = _cliente(tmp_path, vigia=VigiaFalso(ErroGeminiFalso(429)))
    assert _enviar_vigia(cliente).json() == {"indisponivel": True, "motivo": "cota"}


def test_vigia_timeout_do_modelo_e_erro_transitorio(tmp_path):
    cliente, *_ = _cliente(tmp_path, vigia=VigiaFalso(TimeoutError("timeout")))
    assert _enviar_vigia(cliente).json() == {"indisponivel": True, "motivo": "erro"}


def test_vigia_saneia_mensagem_limita_oito_palavras_e_preenche_alerta_vazio(tmp_path):
    resultado = {
        "alerta": True,
        "mensagem": "**Obstáculo muito perto à direita, a alguns passos, atenção extra**",
        "urgencia": "alta",
    }
    cliente, *_ = _cliente(tmp_path, vigia=VigiaFalso(resultado))
    mensagem = _enviar_vigia(cliente).json()["mensagem"]
    assert mensagem == "Obstáculo muito perto à direita, a alguns passos"
    assert len(mensagem.split()) == 8

    cliente, *_ = _cliente(tmp_path, vigia=VigiaFalso({"alerta": True, "mensagem": "", "urgencia": "media"}))
    assert _enviar_vigia(cliente).json()["mensagem"] == "Atenção à frente"


def test_audio_aceita_variante_nas_tres_primeiras_palavras_e_processa_pedido(tmp_path):
    transcritor = TranscritorFalso("Por favor, ÍRYS me ajude.")
    cliente, modelo, _, _ = _cliente(tmp_path, transcritor)
    resposta = _enviar_audio(cliente, _wav(), True)
    assert resposta.json() == {
        "ativada": True,
        "transcricao": "me ajude.",
        "resposta": "Resposta simulada.",
    }
    assert modelo.mensagens == ["me ajude."]


def test_audio_so_com_a_palavra_de_ativacao_nao_chama_modelo(tmp_path):
    cliente, modelo, _, _ = _cliente(tmp_path, TranscritorFalso("Íris!"))
    resposta = _enviar_audio(cliente, _wav(), True)
    assert resposta.json() == {"ativada": True, "comando": False}
    assert modelo.mensagens == []


def test_audio_ignora_palavra_de_ativacao_depois_da_terceira(tmp_path):
    cliente, modelo, _, _ = _cliente(tmp_path, TranscritorFalso("um dois três íris ajuda"))
    resposta = _enviar_audio(cliente, _wav(), True)
    assert resposta.json() == {"ativada": False}
    assert modelo.mensagens == []


def test_audio_mudo_ou_ilegivel_retorna_erro_curto(tmp_path):
    cliente, modelo, _, _ = _cliente(tmp_path, TranscritorFalso("   "))
    resposta = _enviar_audio(cliente, _wav(), False)
    assert resposta.status_code == 422
    assert resposta.json() == {"erro": "Não consegui reconhecer fala no áudio."}
    assert modelo.mensagens == []


def test_audio_rejeita_wav_invalido_e_parametros_pcm_incorretos(tmp_path):
    cliente, *_ = _cliente(tmp_path, TranscritorFalso())
    corrompido = _enviar_audio(cliente, b"nao e wav", False)
    taxa_errada = _enviar_audio(cliente, _wav(taxa=44100), False)
    assert corrompido.status_code == 400
    assert taxa_errada.status_code == 415


def test_audio_limita_tamanho_durante_leitura(tmp_path):
    cliente, *_ = _cliente(tmp_path, TranscritorFalso())
    grande = _enviar_audio(cliente, b"x" * (2 * 1024 * 1024 + 1), False)
    assert grande.status_code == 413
    assert grande.json() == {"erro": "O áudio excede o limite de 2 MB."}


def test_audio_em_debug_registra_apenas_duracao(tmp_path, caplog):
    cliente, modelo, _, _ = _cliente(tmp_path, TranscritorFalso("frase que não deve aparecer"), debug=True)
    with caplog.at_level(logging.DEBUG, logger="iris.api"):
        resposta = _enviar_audio(cliente, _wav(), True)
    assert resposta.json() == {"ativada": False}
    assert "Duração do áudio: 0.20 s" in caplog.text
    assert "ativação detectada" not in caplog.text
    assert "frase que não deve aparecer" not in caplog.text
    assert modelo.mensagens == []


def test_audio_debug_registra_ativacao_sem_registrar_transcricao(tmp_path, caplog):
    cliente, _, _, _ = _cliente(tmp_path, TranscritorFalso("Íris, palavra confidencial"), debug=True)
    with caplog.at_level(logging.DEBUG, logger="iris.api"):
        resposta = _enviar_audio(cliente, _wav(), True)
    assert resposta.json()["ativada"] is True
    assert "palavra confidencial" not in caplog.text


def test_audio_ativacao_retorna_ocupado_sem_esperar_lock(tmp_path):
    transcritor = TranscritorFalso("Diga algo para a IRIS.")
    cliente, modelo, *_ = _cliente(tmp_path, transcritor)
    modelo.bloquear_resposta = True
    with ThreadPoolExecutor(max_workers=2) as executor:
        resposta_pendente = executor.submit(
            cliente.post, "/mensagem", json={"texto": "segure o lock"}, headers=_headers()
        )
        assert modelo.inicio_resposta.wait(timeout=5)
        ocupada = _enviar_audio(cliente, _wav(), True)
        modelo.liberar_resposta.set()
        assert resposta_pendente.result(timeout=5).status_code == 200
    assert ocupada.status_code == 200
    assert ocupada.json() == {"ocupado": True}
    assert transcritor.chamadas == []
