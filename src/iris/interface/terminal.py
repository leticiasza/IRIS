import time
from pathlib import Path

from iris.core.erros import mensagem_curta
from iris.core.modelo import ModeloIA
from iris.core.personalidade import montar_instrucao
from iris.memory.repositorio import RepositorioMemoria
from iris.vision.descritor import Descritor
from iris.vision.detector_objetos import DetectorObjetos
from iris.vision.imagem import ImagemError, carregar_imagem, preparar_para_envio
from iris.voice.falante import Falante
from iris.voice.microfone import TAXA_AMOSTRAGEM, ParametrosEscuta, gravar_ate_silencio
from iris.voice.transcritor import Transcritor


def _ouvir(transcritor: Transcritor, escuta: ParametrosEscuta, debug: bool = False) -> str:
    print("[aguarde o bipe para falar]")
    audio, ruido, limiar = gravar_ate_silencio(escuta)
    if debug:
        print(f"[ruído: {ruido:.1f} | limiar: {limiar:.1f}]")
    if audio.size == 0:
        print("[não ouvi nada]\n")
        return ""
    print("[transcrevendo...]")
    inicio = time.perf_counter()
    texto = transcritor.transcrever(audio, TAXA_AMOSTRAGEM)
    print(f"[{time.perf_counter() - inicio:.1f}s]")
    if not texto:
        print("[não entendi nenhuma fala]\n")
    return texto


def _sincronizar_memoria(modelo: ModeloIA, repositorio: RepositorioMemoria) -> None:
    """Entrega ao modelo as memórias atuais, sem apagar a conversa em andamento."""
    textos = [m.texto for m in repositorio.listar()]
    modelo.atualizar_instrucao(montar_instrucao(textos))


def _comando_memoria(entrada: str, repositorio: RepositorioMemoria) -> bool:
    """Trata os comandos de memória. Devolve True se a entrada era um desses comandos."""
    minusculo = entrada.lower()

    if minusculo.startswith("/lembrar"):
        texto = entrada[len("/lembrar"):].strip()
        if not texto:
            print("[uso] /lembrar <o que você quer que eu guarde>\n")
        else:
            memoria = repositorio.adicionar(texto)
            print(f"[memória #{memoria.id} guardada]\n")
        return True

    if minusculo in {"/memorias", "/memoria"}:
        memorias = repositorio.listar()
        if not memorias:
            print("[nenhuma memória guardada]\n")
        else:
            for m in memorias:
                print(f"  #{m.id} ({m.criada_em}) {m.texto}")
            print()
        return True

    if minusculo.startswith("/esquecer"):
        argumento = entrada[len("/esquecer"):].strip().lower()
        if argumento == "tudo":
            total = repositorio.apagar_tudo()
            print(f"[{total} memória(s) apagada(s)]\n")
        elif argumento.isdigit():
            apagou = repositorio.apagar(int(argumento))
            print(f"[memória #{argumento} {'apagada' if apagou else 'não encontrada'}]\n")
        else:
            print("[uso] /esquecer <número>  ou  /esquecer tudo\n")
        return True

    return False


def _separar_caminho_e_pergunta(argumento: str) -> tuple[str, str]:
    """Separa '"C:\\pasta com espaço\\foto.jpg" o que é isso?' em (caminho, pergunta).

    Caminhos com espaços precisam estar entre aspas. Arrastar o arquivo para o
    PowerShell já cola o caminho com aspas.
    """
    argumento = argumento.strip()
    if not argumento:
        return "", ""
    if argumento[0] in "\"'":
        aspa = argumento[0]
        fim = argumento.find(aspa, 1)
        if fim == -1:
            return argumento[1:], ""
        return argumento[1:fim], argumento[fim + 1:].strip()
    partes = argumento.split(maxsplit=1)
    return partes[0], partes[1] if len(partes) > 1 else ""


def _ver(argumento: str, descritor: Descritor | None, avisar) -> str:
    """Executa o /ver. Devolve a descrição, ou string vazia se algo deu errado."""
    if descritor is None:
        avisar("Visão indisponível nesta sessão.")
        return ""
    caminho, pergunta = _separar_caminho_e_pergunta(argumento)
    if not caminho:
        print('[uso] /ver "C:\\caminho\\foto.jpg" [pergunta opcional]\n')
        return ""
    try:
        imagem = preparar_para_envio(Path(caminho))
    except ImagemError as erro:
        avisar(str(erro), falado="Não consegui abrir a imagem.")
        return ""
    print("[analisando a imagem...]")
    inicio = time.perf_counter()
    try:
        resposta = descritor.descrever(imagem, pergunta)
    except Exception as erro:
        avisar(mensagem_curta(erro))
        return ""
    print(f"[{time.perf_counter() - inicio:.1f}s]")
    return resposta


def _objetos(argumento: str, detector: DetectorObjetos | None, avisar) -> str:
    """Detecta objetos localmente na imagem indicada."""
    if detector is None:
        avisar("Detecção local de objetos indisponível nesta sessão.")
        return ""
    caminho, _ = _separar_caminho_e_pergunta(argumento)
    if not caminho:
        print('[uso] /objetos "C:\\caminho\\foto.jpg"\n')
        return ""
    try:
        imagem = carregar_imagem(Path(caminho))
    except ImagemError as erro:
        avisar(str(erro))
        return ""
    if not detector.carregado:
        print("[carregando modelo local de objetos; na primeira vez pode levar um pouco...]")
    try:
        return detector.detectar(imagem)
    except Exception as erro:
        avisar(str(erro))
        return ""


def _falar(falante: Falante | None, ativo: bool, texto: str) -> None:
    if falante is None or not ativo:
        return
    try:
        falante.falar(texto)
    except Exception as erro:
        print(f"[erro de voz] {erro}\n")


def executar(
    modelo: ModeloIA,
    repositorio: RepositorioMemoria,
    falante: Falante | None = None,
    transcritor: Transcritor | None = None,
    descritor: Descritor | None = None,
    detector_objetos: DetectorObjetos | None = None,
    nome: str = "IRIS",
    escuta: ParametrosEscuta | None = None,
    debug: bool = False,
) -> None:
    escuta = escuta or ParametrosEscuta()
    voz_ligada = falante is not None

    def avisar(texto: str, falado: str | None = None) -> None:
        """Mostra um aviso na tela e também o fala, para não deixar a pessoa em silêncio."""
        print(f"[{texto}]\n")
        _falar(falante, voz_ligada, falado or texto)

    ajuda = "Digite uma mensagem"
    if transcritor is not None:
        ajuda += " ou aperte Enter para falar"
    print(f"{nome} pronta. {ajuda}.")
    print("Comandos: 'sair', '/novo', '/mudo', '/ver <foto>', '/objetos <foto>', '/lembrar <texto>', '/memorias', '/esquecer <n|tudo>'.\n")

    while True:
        try:
            entrada = input("Você: ").strip()
        except (EOFError, KeyboardInterrupt):
            print()
            break

        if not entrada:
            if transcritor is None:
                continue
            try:
                entrada = _ouvir(transcritor, escuta, debug)
            except Exception as erro:
                avisar(mensagem_curta(erro))
                continue
            if not entrada:
                continue
            print(f"Você (voz): {entrada}")

        if entrada.lower() in {"sair", "/sair"}:
            break
        if entrada.lower() == "/novo":
            modelo.reiniciar()
            print(f"{nome}: Conversa reiniciada.\n")
            continue
        if entrada.lower() == "/mudo":
            if falante is None:
                print("[aviso] Voz indisponível nesta sessão.\n")
            else:
                voz_ligada = not voz_ligada
                print(f"[voz {'ligada' if voz_ligada else 'desligada'}]\n")
            continue
        if entrada.lower() == "/ver" or entrada.lower().startswith("/ver "):
            argumento = entrada[len("/ver"):]
            descricao = _ver(argumento, descritor, avisar)
            if descricao.strip():
                descricao = descricao.strip()
                _, pergunta = _separar_caminho_e_pergunta(argumento)
                try:
                    modelo.registrar_contexto_visual(pergunta or "Descreva a imagem.", descricao)
                except Exception as erro:
                    print(f"[aviso: não consegui registrar o contexto da imagem] {mensagem_curta(erro)}\n")
                print(f"{nome}: {descricao}\n")
                _falar(falante, voz_ligada, descricao)
            continue
        if entrada.lower() == "/objetos" or entrada.lower().startswith("/objetos "):
            objetos = _objetos(entrada[len("/objetos"):], detector_objetos, avisar)
            if objetos:
                print(f"{nome}: {objetos}\n")
                _falar(falante, voz_ligada, objetos)
            continue
        if _comando_memoria(entrada, repositorio):
            try:
                _sincronizar_memoria(modelo, repositorio)
            except Exception as erro:
                print(f"[erro ao atualizar memória no modelo] {mensagem_curta(erro)}\n")
            continue
        if entrada.startswith("/"):
            print("[comando desconhecido]\n")
            continue

        inicio = time.perf_counter()
        try:
            resposta = modelo.responder(entrada)
        except Exception as erro:
            avisar(mensagem_curta(erro))
            continue

        print(f"[{time.perf_counter() - inicio:.1f}s]")
        print(f"{nome}: {resposta}\n")
        _falar(falante, voz_ligada, resposta)

    print(f"{nome}: Até logo.")
