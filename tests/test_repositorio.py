import pytest

from iris.memory.repositorio import RepositorioMemoria


def test_adicionar_e_listar(repo):
    memoria = repo.adicionar("Prefiro respostas curtas")
    assert memoria.id == 1
    assert [m.texto for m in repo.listar()] == ["Prefiro respostas curtas"]


def test_memoria_vazia_e_rejeitada(repo):
    with pytest.raises(ValueError):
        repo.adicionar("   ")


def test_apagar_existente_e_inexistente(repo):
    memoria = repo.adicionar("a")
    assert repo.apagar(memoria.id) is True
    assert repo.apagar(999) is False
    assert repo.listar() == []


def test_apagar_tudo_zera_numeracao(repo):
    repo.adicionar("a")
    repo.adicionar("b")
    assert repo.apagar_tudo() == 2
    assert repo.adicionar("c").id == 1


def test_persistencia_entre_aberturas(tmp_path):
    caminho = tmp_path / "persistente.db"
    RepositorioMemoria(caminho).adicionar("fica salvo")
    assert [m.texto for m in RepositorioMemoria(caminho).listar()] == ["fica salvo"]