import sqlite3
from contextlib import closing
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path


@dataclass(frozen=True)
class Memoria:
    id: int
    texto: str
    criada_em: str


class RepositorioMemoria:
    """Memória permanente da IRIS, guardada localmente em SQLite."""

    def __init__(self, caminho: Path) -> None:
        self._caminho = caminho
        self._criar_tabela()

    def _conectar(self) -> sqlite3.Connection:
        return sqlite3.connect(self._caminho)

    def _criar_tabela(self) -> None:
        with closing(self._conectar()) as con, con:
            con.execute(
                """
                CREATE TABLE IF NOT EXISTS memorias (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    texto TEXT NOT NULL,
                    criada_em TEXT NOT NULL
                )
                """
            )

    def adicionar(self, texto: str) -> Memoria:
        texto = texto.strip()
        if not texto:
            raise ValueError("A memória não pode ser vazia.")
        criada_em = datetime.now().strftime("%Y-%m-%d %H:%M")
        with closing(self._conectar()) as con, con:
            cursor = con.execute(
                "INSERT INTO memorias (texto, criada_em) VALUES (?, ?)",
                (texto, criada_em),
            )
            return Memoria(cursor.lastrowid, texto, criada_em)

    def listar(self) -> list[Memoria]:
        with closing(self._conectar()) as con:
            linhas = con.execute(
                "SELECT id, texto, criada_em FROM memorias ORDER BY id"
            ).fetchall()
        return [Memoria(*linha) for linha in linhas]

    def apagar(self, id_memoria: int) -> bool:
        with closing(self._conectar()) as con, con:
            cursor = con.execute("DELETE FROM memorias WHERE id = ?", (id_memoria,))
            return cursor.rowcount > 0

    def apagar_tudo(self) -> int:
        with closing(self._conectar()) as con, con:
            cursor = con.execute("DELETE FROM memorias")
            con.execute("DELETE FROM sqlite_sequence WHERE name = 'memorias'")
            return cursor.rowcount