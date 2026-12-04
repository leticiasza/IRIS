from iris.core.personalidade import PROMPT_SISTEMA, montar_instrucao


def test_sem_memorias_devolve_o_prompt_base():
    assert montar_instrucao([]) == PROMPT_SISTEMA


def test_com_memorias_inclui_todas():
    resultado = montar_instrucao(["gosta de cafe", "estuda engenharia"])
    assert resultado.startswith(PROMPT_SISTEMA)
    assert "- gosta de cafe" in resultado
    assert "- estuda engenharia" in resultado