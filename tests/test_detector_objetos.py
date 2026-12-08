from pathlib import Path
from types import SimpleNamespace
import os
import sys

import numpy as np

from iris.interface import terminal
from iris.vision.ultralytics_detector import UltralyticsDetectorObjetos, formatar_deteccoes


def test_formatacao_portugues_quantidade_posicao_e_confianca():
    resultado = formatar_deteccoes(
        [(0, 0.9, 10), (0, 0.8, 50), (2, 0.9, 90), (1, 0.2, 50)],
        largura=120,
        confianca=0.45,
    )
    assert resultado == "2 pessoas, à esquerda e no centro; 1 carro, à direita."


def test_sem_deteccoes_nao_afirma_que_local_esta_seguro():
    assert formatar_deteccoes([], largura=120, confianca=0.45) == "Não reconheci objetos nesta imagem."


class _TensorEscalar:
    def __init__(self, valor):
        self.valor = valor

    def item(self):
        return self.valor


class _Caixa:
    def __init__(self, classe, confianca, x1, x2):
        self.cls = _TensorEscalar(classe)
        self.conf = _TensorEscalar(confianca)
        self.xyxy = np.array([[x1, 0, x2, 10]])


class _ModeloSimulado:
    def __init__(self):
        self.chamadas = []

    def predict(self, imagem, **opcoes):
        self.chamadas.append((imagem, opcoes))
        return [SimpleNamespace(boxes=[_Caixa(0, 0.9, 0, 20), _Caixa(0, 0.8, 35, 55)])]


class _DetectorSimulado(UltralyticsDetectorObjetos):
    def __init__(self, caminho_modelo):
        super().__init__(caminho_modelo)
        self.criacoes = 0
        self.modelo_simulado = _ModeloSimulado()

    def _criar_modelo(self):
        self.criacoes += 1
        return self.modelo_simulado


def test_modelo_e_lazy_e_inferencia_eh_local_em_cpu(tmp_path):
    detector = _DetectorSimulado(tmp_path / "yolo26n.pt")
    imagem = np.zeros((40, 90, 3), dtype=np.uint8)

    assert not detector.carregado
    assert detector.criacoes == 0
    assert detector.detectar(imagem) == "2 pessoas, à esquerda e no centro."
    detector.detectar(imagem)

    assert detector.criacoes == 1
    assert os.environ["YOLO_AUTOINSTALL"] == "false"
    imagem_recebida, opcoes = detector.modelo_simulado.chamadas[0]
    assert imagem_recebida is imagem
    assert opcoes["device"] == "cpu"


def test_criacao_desativa_telemetria_sem_instalar_pacotes(monkeypatch, tmp_path):
    chamadas = []
    settings = SimpleNamespace(update=lambda valores: chamadas.append(valores))
    ultralytics_fake = SimpleNamespace(YOLO=lambda caminho, **opcoes: (caminho, opcoes), settings=settings)
    monkeypatch.setitem(sys.modules, "ultralytics", ultralytics_fake)
    detector = UltralyticsDetectorObjetos(tmp_path / "yolo26n.pt")

    detector._carregar()

    assert chamadas == [{"sync": False}]
    assert detector._modelo == (str(tmp_path / "yolo26n.pt"), {"task": "detect"})
    assert os.environ["YOLO_AUTOINSTALL"] == "false"


def test_falha_de_carregamento_mantem_possibilidade_de_nova_tentativa(tmp_path):
    class _FalhaUmaVez(_DetectorSimulado):
        def _criar_modelo(self):
            self.criacoes += 1
            if self.criacoes == 1:
                raise OSError("download interrompido")
            return self.modelo_simulado

    detector = _FalhaUmaVez(tmp_path / "yolo26n.pt")
    imagem = np.zeros((40, 90, 3), dtype=np.uint8)

    try:
        detector.detectar(imagem)
    except RuntimeError as erro:
        assert "conexão para baixar" in str(erro)
    else:
        raise AssertionError("a falha inicial de carregamento deveria ser informada")

    assert not detector.carregado
    assert detector.detectar(imagem) == "2 pessoas, à esquerda e no centro."
    assert detector.criacoes == 2


def test_nomes_com_plural_irregular_em_portugues():
    assert formatar_deteccoes([(4, 0.9, 80), (4, 0.9, 90)], 120, 0.45) == "2 aviões, à direita."


def test_comando_reusa_leitura_de_imagem_com_caminho_acentuado(monkeypatch, repo, capsys):
    class _Modelo:
        def responder(self, _texto):
            return "resposta"

        def reiniciar(self):
            pass

        def atualizar_instrucao(self, _instrucao):
            pass

    class _Detector:
        carregado = False

        def detectar(self, imagem):
            assert imagem is imagem_esperada
            return "1 pessoa, no centro."

    class _Falante:
        def __init__(self):
            self.textos = []

        def falar(self, texto):
            self.textos.append(texto)

    imagem_esperada = np.zeros((10, 10, 3), dtype=np.uint8)
    caminhos = []
    falante = _Falante()
    entradas = iter(['/objetos "foto com café.jpg"', "sair"])
    monkeypatch.setattr("builtins.input", lambda _prompt: next(entradas))
    monkeypatch.setattr(terminal, "carregar_imagem", lambda caminho: caminhos.append(caminho) or imagem_esperada)

    terminal.executar(_Modelo(), repo, falante=falante, detector_objetos=_Detector())

    assert caminhos == [Path("foto com café.jpg")]
    saida = capsys.readouterr().out
    assert "carregando modelo local de objetos" in saida
    assert "1 pessoa, no centro." in saida
    assert falante.textos == ["1 pessoa, no centro."]
