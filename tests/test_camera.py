import numpy as np

from iris.vision.camera import brilho, para_jpg_bytes


def test_brilho_de_imagem_preta_e_zero():
    assert brilho(np.zeros((10, 10, 3), dtype=np.uint8)) == 0.0


def test_jpg_em_memoria_tem_assinatura_valida():
    frame = np.full((20, 20, 3), 128, dtype=np.uint8)
    dados = para_jpg_bytes(frame)
    assert dados[:2] == b"\xff\xd8"  # todo JPEG começa com estes bytes