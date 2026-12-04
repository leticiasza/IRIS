import pytest

from iris.memory.repositorio import RepositorioMemoria


@pytest.fixture
def repo(tmp_path):
    """Repositório com banco temporário, que some depois de cada teste."""
    return RepositorioMemoria(tmp_path / "teste.db")