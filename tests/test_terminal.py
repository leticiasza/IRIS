import numpy as np

from iris.interface import terminal
from iris.interface.terminal import _comando_memoria


class _ModeloTeste:
    def __init__(self, falhar_registro=False):
        self.contextos_visuais = []
        self.falhar_registro = falhar_registro
        self.instrucoes = []
        self.contextos_ao_responder = []

    def registrar_contexto_visual(self, pergunta, descricao):
        if self.falhar_registro:
            raise RuntimeError("falha simulada")
        self.contextos_visuais.append((pergunta, descricao))

    def responder(self, texto):
        self.contextos_ao_responder.append(list(self.contextos_visuais))
        return "resposta"

    def reiniciar(self):
        self.contextos_visuais.clear()

    def atualizar_instrucao(self, instrucao):
        self.instrucoes.append(instrucao)


class _FalanteTeste:
    def __init__(self):
        self.textos = []

    def falar(self, texto):
        self.textos.append(texto)


def test_lembrar_guarda_a_memoria(repo):
    assert _comando_memoria("/lembrar teste", repo) is True
    assert [m.texto for m in repo.listar()] == ["teste"]


def test_memorias_singular_e_plural(repo, capsys):
    repo.adicionar("conteudo")
    for comando in ("/memorias", "/memoria"):
        assert _comando_memoria(comando, repo) is True
        assert "conteudo" in capsys.readouterr().out


def test_esquecer_tudo(repo):
    repo.adicionar("a")
    assert _comando_memoria("/esquecer tudo", repo) is True
    assert repo.listar() == []


def test_texto_comum_nao_e_comando(repo):
    assert _comando_memoria("oi, tudo bem?", repo) is False


def test_ver_registra_pergunta_e_descricao_sem_caminho_e_novo_apaga(monkeypatch, repo):
    modelo = _ModeloTeste()
    entradas = iter(['/ver "C:\\privado\\foto.jpg" que cor tem?', "/lembrar café", "pergunta geral", "/novo", "sair"])
    respostas = []
    monkeypatch.setattr("builtins.input", lambda _prompt: next(entradas))
    monkeypatch.setattr(terminal, "_ver", lambda _argumento, _descritor, _avisar: "Uma caneca azul.")
    monkeypatch.setattr(terminal, "_falar", lambda _falante, _ativo, texto: respostas.append(texto))

    terminal.executar(modelo, repo, falante=object())

    assert modelo.contextos_visuais == []
    assert modelo.contextos_ao_responder == [[("que cor tem?", "Uma caneca azul.")]]
    assert modelo.instrucoes
    assert respostas == ["Uma caneca azul.", "resposta"]
    assert repo.listar()[0].texto == "café"


def test_ver_sem_pergunta_registra_pedido_padrao(monkeypatch, repo):
    modelo = _ModeloTeste()
    entradas = iter(["/ver foto.jpg", "sair"])
    monkeypatch.setattr("builtins.input", lambda _prompt: next(entradas))
    monkeypatch.setattr(terminal, "_ver", lambda _argumento, _descritor, _avisar: "Uma caneca azul.")

    terminal.executar(modelo, repo)

    assert modelo.contextos_visuais == [("Descreva a imagem.", "Uma caneca azul.")]


def test_ver_sem_descricao_nao_registra(monkeypatch, repo):
    modelo = _ModeloTeste()
    entradas = iter(["/ver foto.jpg", "/ver foto.jpg", "sair"])
    descricoes = iter(["", ""])
    monkeypatch.setattr("builtins.input", lambda _prompt: next(entradas))
    monkeypatch.setattr(terminal, "_ver", lambda _argumento, _descritor, _avisar: next(descricoes))

    terminal.executar(modelo, repo)

    assert modelo.contextos_visuais == []


def test_ver_com_resposta_apenas_em_branco_nao_registra(monkeypatch, repo):
    modelo = _ModeloTeste()
    entradas = iter(["/ver foto.jpg", "sair"])
    monkeypatch.setattr("builtins.input", lambda _prompt: next(entradas))
    monkeypatch.setattr(terminal, "_ver", lambda _argumento, _descritor, _avisar: "  \n")

    terminal.executar(modelo, repo)

    assert modelo.contextos_visuais == []


def test_ver_com_falha_nao_registra(monkeypatch, repo):
    class _DescritorFalha:
        def descrever(self, _imagem, _pergunta):
            raise RuntimeError("falha simulada")

    modelo = _ModeloTeste()
    entradas = iter(["/ver foto.jpg", "sair"])
    monkeypatch.setattr("builtins.input", lambda _prompt: next(entradas))
    monkeypatch.setattr(terminal, "preparar_para_envio", lambda _caminho: b"foto")

    terminal.executar(modelo, repo, descritor=_DescritorFalha())

    assert modelo.contextos_visuais == []


def test_falha_ao_registrar_nao_impede_mostrar_e_falar(monkeypatch, repo, capsys):
    modelo = _ModeloTeste(falhar_registro=True)
    falante = _FalanteTeste()
    entradas = iter(["/ver foto.jpg", "sair"])
    monkeypatch.setattr("builtins.input", lambda _prompt: next(entradas))
    monkeypatch.setattr(terminal, "_ver", lambda _argumento, _descritor, _avisar: "Uma caneca azul.")

    terminal.executar(modelo, repo, falante=falante)

    assert "Uma caneca azul." in capsys.readouterr().out
    assert falante.textos == ["Uma caneca azul."]


def test_falha_de_download_dos_objetos_informa_e_permite_nova_tentativa(monkeypatch, repo, capsys):
    class _Detector:
        carregado = False

        def __init__(self):
            self.tentativas = 0

        def detectar(self, _imagem):
            self.tentativas += 1
            if self.tentativas == 1:
                raise RuntimeError("Não consegui carregar o modelo YOLO26 nano. Tente novamente.")
            return "1 pessoa, no centro."

    class _Modelo:
        def responder(self, _texto):
            return "resposta"

        def reiniciar(self):
            pass

        def atualizar_instrucao(self, _instrucao):
            pass

    detector = _Detector()
    entradas = iter(["/objetos foto.jpg", "/objetos foto.jpg", "sair"])
    monkeypatch.setattr("builtins.input", lambda _prompt: next(entradas))
    monkeypatch.setattr(terminal, "carregar_imagem", lambda _caminho: np.zeros((10, 10, 3), dtype=np.uint8))

    terminal.executar(_Modelo(), repo, detector_objetos=detector)

    saida = capsys.readouterr().out
    assert "Não consegui carregar o modelo YOLO26 nano" in saida
    assert "1 pessoa, no centro." in saida
    assert detector.tentativas == 2
