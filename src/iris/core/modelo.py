from abc import ABC, abstractmethod


class ModeloIA(ABC):
    """Contrato que qualquer modelo de IA precisa cumprir para ser usado pela IRIS."""

    @abstractmethod
    def responder(self, texto: str) -> str:
        """Recebe uma mensagem do usuário e devolve a resposta."""

    @abstractmethod
    def registrar_contexto_visual(self, pergunta: str, descricao: str) -> None:
        """Registra localmente a pergunta e descrição da foto no histórico."""

    @abstractmethod
    def reiniciar(self) -> None:
        """Apaga o histórico da conversa atual, mantendo as instruções."""

    @abstractmethod
    def atualizar_instrucao(self, instrucao: str) -> None:
        """Troca as instruções do sistema preservando o histórico da conversa."""
