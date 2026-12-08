from google.genai import types

from iris.core.cliente import criar_cliente
from iris.core.modelo import ModeloIA
from iris.core.tentativas import com_reserva


class ModeloGemini(ModeloIA):
    def __init__(
        self,
        api_key: str,
        modelos: list[str],
        instrucao_sistema: str,
        timeout_segundos: float = 15.0,
    ) -> None:
        if not api_key:
            raise ValueError("GEMINI_API_KEY não encontrada. Verifique o arquivo .env.")
        if not modelos:
            raise ValueError("Nenhum modelo configurado.")
        self._client = criar_cliente(api_key, timeout_segundos)
        self._modelos = modelos
        self._ativo = modelos[0]
        self._config = types.GenerateContentConfig(system_instruction=instrucao_sistema)
        self._chat = self._criar_chat(self._ativo)

    def _criar_chat(self, modelo: str, historico=None):
        return self._client.chats.create(
            model=modelo,
            config=self._config,
            history=historico,
        )

    def _usar_modelo(self, modelo: str) -> None:
        """Passa a conversa para outro modelo, levando o histórico junto."""
        if modelo == self._ativo:
            return
        historico = self._chat.get_history()
        self._ativo = modelo
        self._chat = self._criar_chat(modelo, historico)

    def responder(self, texto: str) -> str:
        # O modelo que funcionou por último vem primeiro, para não repetir falhas à toa.
        ordem = [self._ativo] + [m for m in self._modelos if m != self._ativo]

        def enviar(modelo: str):
            self._usar_modelo(modelo)
            return self._chat.send_message(texto)

        resposta = com_reserva(enviar, ordem)
        return (resposta.text or "").strip()

    def registrar_contexto_visual(self, pergunta: str, descricao: str) -> None:
        self._chat.record_history(
            user_input=types.Content(
                role="user",
                parts=[types.Part.from_text(text=f"Pedido sobre a foto mais recente: {pergunta}")],
            ),
            model_output=[
                types.Content(
                    role="model",
                    parts=[types.Part.from_text(text=f"Descrição da foto mais recente: {descricao}")],
                )
            ],
            is_valid=True,
        )

    def reiniciar(self) -> None:
        self._chat = self._criar_chat(self._ativo)

    def atualizar_instrucao(self, instrucao: str) -> None:
        historico = self._chat.get_history()
        self._config = types.GenerateContentConfig(system_instruction=instrucao)
        self._chat = self._criar_chat(self._ativo, historico)
