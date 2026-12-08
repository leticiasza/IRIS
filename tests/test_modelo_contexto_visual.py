from types import SimpleNamespace

from google.genai import types

from iris.core.gemini import ModeloGemini


class _Erro503(Exception):
    code = 503


def _texto(conteudo):
    return "".join(parte.text or "" for parte in conteudo.parts)


class _ChatSimulado:
    def __init__(self, modelo, historico=None):
        self.modelo = modelo
        self.historico = list(historico or [])
        self.pedidos_enviados = []

    def record_history(self, user_input, model_output, is_valid):
        assert is_valid
        self.historico.extend([user_input, *model_output])

    def get_history(self):
        return list(self.historico)

    def send_message(self, texto):
        self.pedidos_enviados.append([*self.historico, types.Content(role="user", parts=[types.Part.from_text(text=texto)])])
        if self.modelo == "principal":
            raise _Erro503("servidor ocupado")
        self.historico.append(types.Content(role="user", parts=[types.Part.from_text(text=texto)]))
        self.historico.append(types.Content(role="model", parts=[types.Part.from_text(text="A caneca é azul.")]))
        return SimpleNamespace(text="A caneca é azul.")


class _ChatsSimulados:
    def __init__(self):
        self.criados = []

    def create(self, model, config, history):
        chat = _ChatSimulado(model, history)
        self.criados.append((model, list(history or []), chat))
        return chat


def test_contexto_visual_usa_historico_sdk_e_chega_ao_modelo_reserva():
    modelo = ModeloGemini.__new__(ModeloGemini)
    modelo._modelos = ["principal", "reserva"]
    modelo._ativo = "principal"
    modelo._config = None
    modelo._client = SimpleNamespace(chats=_ChatsSimulados())
    modelo._chat = _ChatSimulado("principal")

    modelo.registrar_contexto_visual("que cor tem?", "Uma caneca azul.")
    assert modelo._chat.pedidos_enviados == []
    modelo.atualizar_instrucao("instruções com memória")
    resposta = modelo.responder("E qual é a cor dela?")

    assert resposta == "A caneca é azul."
    nome_modelo, historico, chat_reserva = modelo._client.chats.criados[-1]
    assert nome_modelo == "reserva"
    assert [item.role for item in historico] == ["user", "model"]
    assert _texto(historico[0]) == "Pedido sobre a foto mais recente: que cor tem?"
    assert _texto(historico[1]) == "Descrição da foto mais recente: Uma caneca azul."
    recebido = chat_reserva.pedidos_enviados[0]
    assert [item.role for item in recebido] == ["user", "model", "user"]
    assert _texto(recebido[-1]) == "E qual é a cor dela?"

    modelo.reiniciar()
    assert modelo._chat.get_history() == []
