from iris.config import Config
from iris.core.gemini import ModeloGemini
from iris.core.personalidade import montar_instrucao
from iris.interface import terminal
from iris.memory.repositorio import RepositorioMemoria
from iris.vision.descritor_gemini import DescritorGemini
from iris.vision.ultralytics_detector import UltralyticsDetectorObjetos
from iris.voice.microfone import ParametrosEscuta
from iris.voice.pyttsx import FalantePyttsx3
from iris.voice.transcritor import Transcritor, TranscritorComReserva
from iris.voice.transcritor_gemini import TranscritorGemini


def criar_transcritor(cfg: Config, modelos: list[str]) -> Transcritor | None:
    gemini = None
    try:
        gemini = TranscritorGemini(cfg.gemini_api_key, modelos, cfg.timeout_segundos)
    except Exception as erro:
        print(f"[aviso] Transcrição pelo Gemini indisponível: {erro}")

    if cfg.transcricao != "local":
        return gemini

    try:
        print(f"[carregando transcrição local '{cfg.modelo_whisper}'...]")
        from iris.voice.transcritor_local import TranscritorLocal

        local = TranscritorLocal(cfg.modelo_whisper, pasta_modelos=cfg.pasta_modelos / "whisper")
    except Exception as erro:
        print(f"[aviso] Transcrição local indisponível: {erro}")
        return gemini

    return TranscritorComReserva(local, gemini)


def main() -> None:
    cfg = Config()
    cfg.pasta_dados.mkdir(exist_ok=True)
    modelos = cfg.modelos()
    limite = cfg.timeout_segundos

    if len(modelos) > 1:
        print(f"[modelos] principal: {modelos[0]} | reserva: {modelos[1]}")
    else:
        print(f"[modelos] principal: {modelos[0]} | sem reserva configurada")

    repositorio = RepositorioMemoria(cfg.pasta_dados / "iris.db")
    instrucao = montar_instrucao([m.texto for m in repositorio.listar()])

    modelo = ModeloGemini(
        api_key=cfg.gemini_api_key,
        modelos=modelos,
        instrucao_sistema=instrucao,
        timeout_segundos=limite,
    )

    falante = None
    if cfg.voz_ativa:
        try:
            falante = FalantePyttsx3(velocidade=cfg.voz_velocidade)
        except Exception as erro:
            print(f"[aviso] Voz indisponível: {erro}")

    transcritor = criar_transcritor(cfg, modelos)

    descritor = None
    try:
        descritor = DescritorGemini(cfg.gemini_api_key, modelos, limite)
    except Exception as erro:
        print(f"[aviso] Visão indisponível: {erro}")

    detector_objetos = UltralyticsDetectorObjetos(caminho_modelo=cfg.pasta_modelos / "yolo26n.pt")

    escuta = ParametrosEscuta(
        limiar=cfg.nivel_minimo_mic,
        silencio_final=cfg.silencio_final_segundos,
        espera_maxima=cfg.espera_fala_segundos,
        duracao_maxima=cfg.fala_maxima_segundos,
    )

    terminal.executar(
        modelo,
        repositorio,
        falante=falante,
        transcritor=transcritor,
        descritor=descritor,
        detector_objetos=detector_objetos,
        nome=cfg.nome,
        escuta=escuta,
        debug=cfg.modo_debug,
    )


if __name__ == "__main__":
    main()
