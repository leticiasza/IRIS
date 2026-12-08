from io import BytesIO

from fastapi.testclient import TestClient
from PIL import Image

from iris.api import MAX_FOTO_BYTES, criar_app
from iris.config import Config


class ModeloFalso:
    def __init__(self):
        self.mensagens = []
        self.contextos = []
        self.reinicios = 0

    def responder(self, texto):
        self.mensagens.append(texto)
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


def _cliente(tmp_path):
    modelo = ModeloFalso()
    descritor = DescritorFalso()
    detector = DetectorFalso()
    cfg = Config(api_token="teste-seguro", pasta_dados=tmp_path)
    app = criar_app(cfg, modelo=modelo, descritor=descritor, detector=detector)
    return TestClient(app), modelo, descritor, detector


def _foto(formato="PNG", tamanho=(8, 6)):
    buffer = BytesIO()
    Image.new("RGB", tamanho, color="blue").save(buffer, format=formato)
    return buffer.getvalue()


def _headers():
    return {"Authorization": "Bearer teste-seguro"}


def test_api_exige_token_igual_para_ausente_e_incorreto(tmp_path):
    cliente, *_ = _cliente(tmp_path)
    ausente = cliente.post("/mensagem", json={"texto": "Olá"})
    incorreto = cliente.post(
        "/mensagem", json={"texto": "Olá"}, headers={"Authorization": "Bearer errado"}
    )
    assert ausente.status_code == incorreto.status_code == 401
    assert ausente.json() == incorreto.json() == {"erro": "Token inválido."}


def test_saude_e_pagina_web_nao_exigem_token(tmp_path):
    cliente, *_ = _cliente(tmp_path)
    assert cliente.get("/saude").json() == {"estado": "ok"}
    pagina = cliente.get("/")
    assert pagina.status_code == 200
    assert "IRIS" in pagina.text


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


def test_objetos_recebe_imagem_decodificada_sem_enviar_para_fora(tmp_path):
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
