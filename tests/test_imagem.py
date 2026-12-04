import numpy as np
import pytest

from iris.vision.imagem import ImagemError, carregar_imagem, reduzir


def test_reduzir_mantem_proporcao():
    imagem = np.zeros((2000, 4000, 3), dtype=np.uint8)
    reduzida = reduzir(imagem, lado_maximo=1000)
    assert reduzida.shape[:2] == (500, 1000)


def test_reduzir_nao_aumenta_imagem_pequena():
    imagem = np.zeros((100, 200, 3), dtype=np.uint8)
    assert reduzir(imagem, lado_maximo=1000).shape[:2] == (100, 200)


def test_arquivo_inexistente_da_erro_claro(tmp_path):
    with pytest.raises(ImagemError):
        carregar_imagem(tmp_path / "nao_existe.jpg")


def test_arquivo_que_nao_e_imagem_da_erro_claro(tmp_path):
    falso = tmp_path / "falso.jpg"
    falso.write_text("isto não é uma imagem")
    with pytest.raises(ImagemError):
        carregar_imagem(falso)