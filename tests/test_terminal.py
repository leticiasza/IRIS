from iris.interface.terminal import _comando_memoria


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