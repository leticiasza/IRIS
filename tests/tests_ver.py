from iris.interface.terminal import _separar_caminho_e_pergunta


def test_caminho_simples_sem_pergunta():
    assert _separar_caminho_e_pergunta(r" C:\img\foto.jpg") == (r"C:\img\foto.jpg", "")


def test_caminho_simples_com_pergunta():
    caminho, pergunta = _separar_caminho_e_pergunta(r"C:\img\foto.jpg o que é isso?")
    assert caminho == r"C:\img\foto.jpg"
    assert pergunta == "o que é isso?"


def test_caminho_com_aspas_e_espacos():
    caminho, pergunta = _separar_caminho_e_pergunta(r'"C:\minhas fotos\foto 1.jpg" tem placa?')
    assert caminho == r"C:\minhas fotos\foto 1.jpg"
    assert pergunta == "tem placa?"


def test_argumento_vazio():
    assert _separar_caminho_e_pergunta("   ") == ("", "")