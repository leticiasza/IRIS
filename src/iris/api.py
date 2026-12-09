"""API HTTP do MVP da IRIS, sem inicializar os componentes de voz."""

from __future__ import annotations

import asyncio
import ipaddress
import json
import logging
import re
import secrets
import tempfile
import time
import unicodedata
import wave
from collections import OrderedDict, deque
from contextlib import asynccontextmanager
from dataclasses import dataclass
from io import BytesIO
from pathlib import Path
from typing import Any

import numpy as np
import cv2
from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse
from PIL import Image, UnidentifiedImageError
from python_multipart import MultipartParser
from python_multipart.exceptions import MultipartParseError
from python_multipart.multipart import parse_options_header
from starlette.staticfiles import StaticFiles

from iris.config import Config
from iris.core.modelo import ModeloIA
from iris.voice.transcritor import Transcritor
from iris.vision.descritor import Descritor
from iris.vision.detector_objetos import DetectorObjetos
from iris.vision.vigia import Vigia

MAX_FOTO_BYTES = 8 * 1024 * 1024
MAX_CORPO_MULTIPART = MAX_FOTO_BYTES + 16 * 1024
MAX_DIMENSAO = 8000
MAX_AUDIO_BYTES = 2 * 1024 * 1024
MAX_CORPO_AUDIO = MAX_AUDIO_BYTES + 16 * 1024
TAXA_AUDIO = 16000
DURACAO_CLIPE_CURTO = 3.0
SILENCIO_FINAL_AUDIO = 0.4
INTERVALO_MINIMO_VIGIA = 3.0
MENSAGEM_TOKEN_INVALIDO = "Token inválido."
FORMATOS_IMAGEM = {"JPEG", "PNG", "WEBP"}
PALAVRAS_ATIVACAO = {
    "iris", "eris", "iriz", "airis", "ires", "irys", "irish",
    "yris", "yres", "eiris", "irisse",
}
logger = logging.getLogger(__name__)
ETAPAS_LATENCIA = ("upload", "decode", "whisper", "gemini")
MAX_FALHAS_TOKEN = 10
JANELA_FALHAS_TOKEN = 60.0
TEMPO_BLOQUEIO_TOKEN = 60.0
MAX_IPS_TOKEN = 10_000


def _marcar_tempo(request: Request, etapa: str, inicio: float) -> None:
    tempos = getattr(request.state, "tempos_servidor", None)
    if tempos is not None:
        tempos[etapa] += (time.perf_counter() - inicio) * 1000


class _LimitadorToken:
    """Bloqueio em memória com janela móvel e tamanho limitado por processo."""

    def __init__(self, max_ips: int = MAX_IPS_TOKEN) -> None:
        self._itens: OrderedDict[str, dict[str, Any]] = OrderedDict()
        self._max_ips = max_ips

    def _limpar(self, agora: float) -> None:
        while self._itens:
            ip, item = next(iter(self._itens.items()))
            prazo = item["bloqueado_ate"] or (item["falhas"][-1] + JANELA_FALHAS_TOKEN if item["falhas"] else 0.0)
            if prazo > agora:
                break
            self._itens.pop(ip, None)
        while len(self._itens) > self._max_ips:
            self._itens.popitem(last=False)

    def bloqueado(self, ip: str, agora: float) -> bool:
        self._limpar(agora)
        item = self._itens.get(ip)
        if item is None:
            return False
        return item["bloqueado_ate"] > agora

    def falha(self, ip: str, agora: float) -> bool:
        self._limpar(agora)
        item = self._itens.pop(ip, {"falhas": deque(), "bloqueado_ate": 0.0})
        item["falhas"].append(agora)
        bloqueou = len(item["falhas"]) >= MAX_FALHAS_TOKEN
        if bloqueou:
            item["falhas"].clear()
            item["bloqueado_ate"] = agora + TEMPO_BLOQUEIO_TOKEN
        self._itens[ip] = item
        self._limpar(agora)
        return bloqueou

    def sucesso(self, ip: str) -> None:
        self._itens.pop(ip, None)


def _ip_cliente(request: Request, confiar_proxy: bool) -> str:
    if confiar_proxy:
        candidato = request.headers.get("x-real-ip", "").strip()
        try:
            return str(ipaddress.ip_address(candidato))
        except ValueError:
            pass
    return request.client.host if request.client else "desconhecido"


def _validar_pasta_dados(pasta: Path) -> None:
    try:
        pasta.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryFile(dir=pasta):
            pass
    except OSError as erro:
        raise RuntimeError(
            f"IRIS_DATA_DIR não pode ser gravado pelo usuário do contêiner: {pasta}"
        ) from erro


@dataclass
class _Foto:
    jpg: bytes
    bgr: np.ndarray


def _erro(status: int, mensagem: str) -> HTTPException:
    return HTTPException(status_code=status, detail=mensagem)


async def _ler_formulario(request: Request) -> tuple[bytes, str]:
    """Lê multipart em fluxo e mantém a foto limitada em memória, sem arquivo temporário."""
    media_type, opcoes = parse_options_header(request.headers.get("content-type", ""))
    boundary = opcoes.get(b"boundary")
    if media_type.lower() != b"multipart/form-data" or not boundary:
        raise _erro(400, "Envie uma foto em formato multipart.")

    corpo_foto = bytearray()
    pergunta = bytearray()
    cabecalhos: dict[bytes, bytearray] = {}
    nome_campo = ""
    campos_foto = 0
    campos_pergunta = 0
    tamanho_corpo = 0

    def guardar_cabecalho(destino: bytearray, data: bytes, inicio: int, fim: int) -> None:
        destino.extend(data[inicio:fim])

    def campo_atual() -> str:
        disposicao = bytes(cabecalhos.get(b"content-disposition", b""))
        nome = re.search(rb'(?:^|;)\s*name="?([^";]+)', disposicao, re.IGNORECASE)
        return nome.group(1).decode("utf-8", errors="replace") if nome else ""

    def cabecalho_fim() -> None:
        nonlocal nome_campo, campos_foto, campos_pergunta
        if b"content-disposition" in cabecalhos:
            nome_campo = campo_atual()
            if nome_campo == "foto":
                campos_foto += 1
                if campos_foto > 1:
                    raise ValueError("Envie apenas uma foto.")
            elif nome_campo == "pergunta":
                campos_pergunta += 1
                if campos_pergunta > 1:
                    raise ValueError("Envie apenas uma pergunta.")

    def dados_parte(data: bytes, inicio: int, fim: int) -> None:
        trecho = data[inicio:fim]
        if nome_campo == "foto":
            if len(corpo_foto) + len(trecho) > MAX_FOTO_BYTES:
                raise OverflowError
            corpo_foto.extend(trecho)
        elif nome_campo == "pergunta":
            if len(pergunta) + len(trecho) > 4096:
                raise ValueError("A pergunta é muito longa.")
            pergunta.extend(trecho)

    def inicio_parte() -> None:
        cabecalhos.clear()

    nome_cabecalho = bytearray()
    valor_cabecalho = bytearray()

    def inicio_cabecalho() -> None:
        nome_cabecalho.clear()
        valor_cabecalho.clear()

    def fim_cabecalho() -> None:
        cabecalhos[bytes(nome_cabecalho).strip().lower()] = bytearray(valor_cabecalho.strip())

    callbacks = {
        "on_part_begin": inicio_parte,
        "on_header_begin": inicio_cabecalho,
        "on_header_field": lambda data, start, end: guardar_cabecalho(nome_cabecalho, data, start, end),
        "on_header_value": lambda data, start, end: guardar_cabecalho(valor_cabecalho, data, start, end),
        "on_header_end": fim_cabecalho,
        "on_headers_finished": cabecalho_fim,
        "on_part_data": dados_parte,
    }
    parser = MultipartParser(boundary, callbacks, max_size=MAX_CORPO_MULTIPART)
    try:
        content_length = request.headers.get("content-length")
        if content_length and int(content_length) > MAX_CORPO_MULTIPART:
            raise _erro(413, "A foto excede o limite de 8 MB.")
        async for bloco in request.stream():
            tamanho_corpo += len(bloco)
            if tamanho_corpo > MAX_CORPO_MULTIPART:
                raise _erro(413, "A foto excede o limite de 8 MB.")
            parser.write(bloco)
        parser.finalize()
    except OverflowError as erro:
        raise _erro(413, "A foto excede o limite de 8 MB.") from erro
    except HTTPException:
        raise
    except (MultipartParseError, ValueError, UnicodeError) as erro:
        mensagem = str(erro) if isinstance(erro, ValueError) and str(erro) else "O envio da foto está malformado."
        raise _erro(400, mensagem) from erro

    if not corpo_foto:
        raise _erro(400, "Envie uma foto válida.")
    try:
        pergunta_texto = pergunta.decode("utf-8").strip()
    except UnicodeDecodeError as erro:
        raise _erro(400, "A pergunta precisa estar em UTF-8.") from erro
    return bytes(corpo_foto), pergunta_texto


async def _ler_formulario_audio(request: Request) -> tuple[bytes, bool]:
    """Lê áudio e ativação em fluxo, limitado em memória e sem arquivo temporário."""
    media_type, opcoes = parse_options_header(request.headers.get("content-type", ""))
    boundary = opcoes.get(b"boundary")
    if media_type.lower() != b"multipart/form-data" or not boundary:
        raise _erro(400, "Envie o áudio em formato multipart.")

    corpo_audio = bytearray()
    ativacao = bytearray()
    cabecalhos: dict[bytes, bytearray] = {}
    nome_campo = ""
    campos_audio = 0
    campos_ativacao = 0
    tamanho_corpo = 0

    def guardar(destino: bytearray, data: bytes, inicio: int, fim: int) -> None:
        destino.extend(data[inicio:fim])

    def nome_parte() -> str:
        disposicao = bytes(cabecalhos.get(b"content-disposition", b""))
        nome = re.search(rb'(?:^|;)\s*name="?([^";]+)', disposicao, re.IGNORECASE)
        return nome.group(1).decode("utf-8", errors="replace") if nome else ""

    def fim_dos_cabecalhos() -> None:
        nonlocal nome_campo, campos_audio, campos_ativacao
        nome_campo = nome_parte()
        if nome_campo == "audio":
            campos_audio += 1
            if campos_audio > 1:
                raise ValueError("Envie apenas um áudio.")
        elif nome_campo == "ativacao":
            campos_ativacao += 1
            if campos_ativacao > 1:
                raise ValueError("Informe a ativação uma única vez.")

    def dados_parte(data: bytes, inicio: int, fim: int) -> None:
        trecho = data[inicio:fim]
        if nome_campo == "audio":
            if len(corpo_audio) + len(trecho) > MAX_AUDIO_BYTES:
                raise OverflowError
            corpo_audio.extend(trecho)
        elif nome_campo == "ativacao":
            if len(ativacao) + len(trecho) > 5:
                raise ValueError("Ativação inválida.")
            ativacao.extend(trecho)

    nome_cabecalho = bytearray()
    valor_cabecalho = bytearray()

    def inicio_parte() -> None:
        cabecalhos.clear()

    def inicio_cabecalho() -> None:
        nome_cabecalho.clear()
        valor_cabecalho.clear()

    def fim_cabecalho() -> None:
        cabecalhos[bytes(nome_cabecalho).strip().lower()] = bytearray(valor_cabecalho.strip())

    callbacks = {
        "on_part_begin": inicio_parte,
        "on_header_begin": inicio_cabecalho,
        "on_header_field": lambda data, start, end: guardar(nome_cabecalho, data, start, end),
        "on_header_value": lambda data, start, end: guardar(valor_cabecalho, data, start, end),
        "on_header_end": fim_cabecalho,
        "on_headers_finished": fim_dos_cabecalhos,
        "on_part_data": dados_parte,
    }
    parser = MultipartParser(boundary, callbacks, max_size=MAX_CORPO_AUDIO)
    try:
        content_length = request.headers.get("content-length")
        if content_length and int(content_length) > MAX_CORPO_AUDIO:
            raise _erro(413, "O áudio excede o limite de 2 MB.")
        async for bloco in request.stream():
            tamanho_corpo += len(bloco)
            if tamanho_corpo > MAX_CORPO_AUDIO:
                raise _erro(413, "O áudio excede o limite de 2 MB.")
            parser.write(bloco)
        parser.finalize()
    except OverflowError as erro:
        raise _erro(413, "O áudio excede o limite de 2 MB.") from erro
    except HTTPException:
        raise
    except (MultipartParseError, ValueError, UnicodeError) as erro:
        mensagem = str(erro) if isinstance(erro, ValueError) and str(erro) else "O envio do áudio está malformado."
        raise _erro(400, mensagem) from erro

    if not corpo_audio or campos_ativacao != 1:
        raise _erro(400, "Envie o áudio e informe se é uma ativação.")
    try:
        valor_ativacao = ativacao.decode("ascii").strip().lower()
    except UnicodeDecodeError as erro:
        raise _erro(400, "Ativação inválida.") from erro
    if valor_ativacao not in {"true", "false"}:
        raise _erro(400, "Ativação deve ser true ou false.")
    return bytes(corpo_audio), valor_ativacao == "true"


def _ler_wav_pcm(conteudo: bytes) -> tuple[np.ndarray, float]:
    try:
        with wave.open(BytesIO(conteudo), "rb") as arquivo:
            if (
                arquivo.getnchannels() != 1
                or arquivo.getsampwidth() != 2
                or arquivo.getframerate() != 16000
                or arquivo.getcomptype() != "NONE"
            ):
                raise _erro(415, "Envie WAV PCM de 16 kHz, mono e 16 bits.")
            quadros = arquivo.getnframes()
            dados = arquivo.readframes(quadros)
            if quadros == 0 or len(dados) != quadros * 2:
                raise _erro(400, "O áudio está vazio ou corrompido.")
    except HTTPException:
        raise
    except (wave.Error, EOFError, OSError) as erro:
        raise _erro(400, "Envie um áudio WAV válido.") from erro
    return np.frombuffer(dados, dtype="<i2").copy(), quadros / 16000


def _normalizar_palavra(palavra: str) -> str:
    sem_acentos = unicodedata.normalize("NFKD", palavra.casefold())
    return "".join(letra for letra in sem_acentos if not unicodedata.combining(letra))


def _extrair_comando(transcricao: str) -> str | None:
    """Devolve o pedido após a ativação ou None se ela não apareceu nos 3 primeiros termos."""
    palavras = list(re.finditer(r"\w+", transcricao, flags=re.UNICODE))
    for indice, palavra in enumerate(palavras[:3]):
        if _normalizar_palavra(palavra.group()) in PALAVRAS_ATIVACAO:
            return transcricao[palavra.end():].lstrip(" \t,.;:!?-–—")
    return None


FRASES_PEDIDO_VISUAL = (
    r"\bo que (?:tem|ha|esta|vejo) (?:.{0,24} )?(?:(?:na|a|em) minha frente|diante de mim)\b",
    r"\bo que (?:tem|ha|vejo|voce ve|esta) (?:.{0,24} )?a frente\b",
    r"\bo que (?:tem|ha|esta|vejo).{0,24}\bna frente\b",
    r"\bo que voce ve\b",
    r"\bo que tem aqui\b",
    r"\bdescreva (?:a|essa|esta) (?:imagem|foto|cena)\b",
    r"\b(?:onde estou|o que esta escrito)\b",
    r"\b(?:pode )?(?:ler|leia) (?:isso|isto|esse texto|essa placa|o texto|a placa)\b",
    r"\b(?:tem|ha|existe) (?:algum|alguma|um|uma)? ?obstaculos?\b",
    r"\b(?:tem alguma coisa|tem algo) (?:na minha frente|a frente|aqui|no caminho)\b",
)


def detectar_pedido_visual(texto: str) -> bool:
    """Classifica somente pedidos visuais explícitos, após normalizar a transcrição."""
    normalizado = unicodedata.normalize("NFKD", texto.casefold())
    sem_acentos = "".join(letra for letra in normalizado if not unicodedata.combining(letra))
    normalizado = re.sub(r"[^a-z0-9]+", " ", sem_acentos).strip()
    return any(re.search(frase, normalizado) for frase in FRASES_PEDIDO_VISUAL)


def _problema_qualidade_objetos(imagem: np.ndarray) -> str | None:
    """Evita que o detector apresente resultados de fotos muito escuras ou sem nitidez."""
    altura, largura = imagem.shape[:2]
    escala = min(1.0, 640 / max(altura, largura))
    if escala < 1:
        imagem = cv2.resize(imagem, (max(1, round(largura * escala)), max(1, round(altura * escala))))
    cinza = cv2.cvtColor(imagem, cv2.COLOR_BGR2GRAY)
    if float(np.mean(cinza)) < 35:
        return "A imagem está escura; não consegui avaliar os objetos."
    if float(cv2.Laplacian(cinza, cv2.CV_64F).var()) < 25:
        return "A imagem está sem nitidez; não consegui avaliar os objetos."
    return None


def _validar_resultado_vigia(resultado: Any) -> dict[str, Any]:
    if isinstance(resultado, str):
        try:
            resultado = json.loads(resultado)
        except (json.JSONDecodeError, TypeError) as erro:
            raise ValueError("Resposta JSON inválida do Vigia.") from erro
    if not isinstance(resultado, dict) or set(resultado) != {"alerta", "mensagem", "urgencia"}:
        raise ValueError("Campos inválidos na resposta do Vigia.")
    alerta = resultado["alerta"]
    mensagem = resultado["mensagem"]
    urgencia = resultado["urgencia"]
    if (
        type(alerta) is not bool
        or not isinstance(mensagem, str)
        or not isinstance(urgencia, str)
        or urgencia not in {"alta", "media"}
    ):
        raise ValueError("Tipos inválidos na resposta do Vigia.")

    mensagem = re.sub(r"[`*_#~\[\](){}<>|]", "", mensagem)
    mensagem = re.sub(r"[\r\n\t]+", " ", mensagem)
    mensagem = re.sub(r"\s+", " ", mensagem).strip()
    if not alerta:
        if mensagem or urgencia != "media":
            raise ValueError("Resposta de ausência de alerta inválida.")
        return {"alerta": False, "mensagem": "", "urgencia": "media"}
    if not mensagem:
        mensagem = "Atenção à frente"
    else:
        mensagem = " ".join(mensagem.split()[:8])
        mensagem = re.sub(r"[,;:!?]+$", "", mensagem)
        if mensagem.casefold() == "imagem ruim, vigia limitado":
            return {"alerta": True, "mensagem": mensagem, "urgencia": urgencia}
        normalizada = unicodedata.normalize("NFKD", mensagem.casefold())
        normalizada = "".join(char for char in normalizada if not unicodedata.combining(char))
        if not re.search(r"\b(frente|esquerda|direita)\b", normalizada):
            raise ValueError("Alerta sem direção.")
        if not re.search(r"\b(perto|alguns passos)\b", normalizada):
            raise ValueError("Alerta sem distância aproximada.")
    return {"alerta": True, "mensagem": mensagem, "urgencia": urgencia}


def _motivo_erro_vigia(erro: Exception) -> str:
    codigo = getattr(erro, "code", None) or getattr(erro, "status_code", None)
    resposta = getattr(erro, "response", None)
    codigo = codigo or getattr(resposta, "status_code", None)
    if codigo == 429 or str(codigo).upper() in {"429", "RESOURCE_EXHAUSTED"}:
        return "cota"
    return "erro"


def _validar_foto(conteudo: bytes) -> _Foto:
    try:
        with Image.open(BytesIO(conteudo)) as imagem:
            if imagem.format not in FORMATOS_IMAGEM:
                raise _erro(415, "Formato inválido. Use JPEG, PNG ou WebP.")
            if imagem.width > MAX_DIMENSAO or imagem.height > MAX_DIMENSAO:
                raise _erro(413, "A imagem deve ter no máximo 8000 px por lado.")
            imagem.verify()
        with Image.open(BytesIO(conteudo)) as imagem:
            imagem.load()
            rgb = imagem.convert("RGB")
            buffer = BytesIO()
            rgb.save(buffer, format="JPEG", quality=90)
            bgr = np.asarray(rgb, dtype=np.uint8)[:, :, ::-1].copy()
        return _Foto(buffer.getvalue(), bgr)
    except HTTPException:
        raise
    except (UnidentifiedImageError, OSError, ValueError, Image.DecompressionBombError) as erro:
        raise _erro(400, "A imagem está corrompida ou não é válida.") from erro


def criar_app(
    config: Config | None = None,
    *,
    modelo: ModeloIA | None = None,
    descritor: Descritor | None = None,
    detector: DetectorObjetos | None = None,
    transcritor: Transcritor | None = None,
    vigia: Vigia | None = None,
) -> FastAPI:
    cfg = config or Config()
    if not cfg.api_token:
        raise RuntimeError("IRIS_API_TOKEN não configurado; a API não pode iniciar.")
    _validar_pasta_dados(cfg.pasta_dados)

    if modelo is None or descritor is None or detector is None:
        from iris.core.gemini import ModeloGemini
        from iris.core.personalidade import montar_instrucao
        from iris.memory.repositorio import RepositorioMemoria
        from iris.vision.descritor_gemini import DescritorGemini
        from iris.vision.ultralytics_detector import UltralyticsDetectorObjetos

        cfg.pasta_dados.mkdir(parents=True, exist_ok=True)
        repo = RepositorioMemoria(cfg.pasta_dados / "iris.db")
        memórias = [item.texto for item in repo.listar()]
        modelos = cfg.modelos()
        modelo = modelo or ModeloGemini(
            cfg.gemini_api_key, modelos, montar_instrucao(memórias), cfg.timeout_segundos
        )
        descritor = descritor or DescritorGemini(cfg.gemini_api_key, modelos, cfg.timeout_segundos)
        detector = detector or UltralyticsDetectorObjetos(caminho_modelo=cfg.pasta_modelos / "yolo26n.pt")

    async def aquecer_modelos() -> None:
        try:
            if app.state.transcritor is None:
                from iris.voice.transcritor_local import TranscritorLocal

                app.state.transcritor = await asyncio.to_thread(
                    TranscritorLocal,
                    cfg.modelo_whisper,
                    "pt",
                    cfg.pasta_modelos / "whisper",
                )
            audio_silencioso = np.zeros(TAXA_AUDIO, dtype=np.float32)
            imagem_silenciosa = np.zeros((640, 640, 3), dtype=np.uint8)
            await asyncio.to_thread(app.state.transcritor.transcrever, audio_silencioso, TAXA_AUDIO)
            await asyncio.to_thread(app.state.detector.detectar, imagem_silenciosa)
            app.state.modelos_prontos = True
            logger.info("Modelos locais aquecidos.")
        except asyncio.CancelledError:
            raise
        except Exception as erro:
            app.state.erro_aquecimento = True
            logger.error("Falha no aquecimento de modelos (%s).", type(erro).__name__)

    @asynccontextmanager
    async def lifespan(_app: FastAPI):
        if cfg.aquecer_modelos:
            app.state.tarefa_aquecimento = asyncio.create_task(aquecer_modelos())
        try:
            yield
        finally:
            tarefa = app.state.tarefa_aquecimento
            if tarefa and not tarefa.done():
                tarefa.cancel()
                await asyncio.gather(tarefa, return_exceptions=True)

    app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None, lifespan=lifespan)
    app.state.modelo = modelo
    app.state.descritor = descritor
    app.state.detector = detector
    app.state.transcritor = transcritor
    app.state.vigia = vigia
    app.state.vigia_ultima_analise = None
    app.state.lock = asyncio.Lock()
    app.state.modelos_prontos = not cfg.aquecer_modelos
    app.state.erro_aquecimento = False
    app.state.tarefa_aquecimento = None
    limitador_token = _LimitadorToken()

    @app.middleware("http")
    async def evitar_cache_web(request: Request, call_next):
        medir = request.url.path in {"/audio", "/ver", "/vigia"}
        inicio_total = time.perf_counter()
        if medir:
            request.state.tempos_servidor = {etapa: 0.0 for etapa in ETAPAS_LATENCIA}
        resposta = await call_next(request)
        if medir:
            tempos = request.state.tempos_servidor
            tempos["total"] = (time.perf_counter() - inicio_total) * 1000
            resposta.headers["Server-Timing"] = ", ".join(
                f"{etapa};dur={tempos[etapa]:.2f}" for etapa in (*ETAPAS_LATENCIA, "total")
            )
            if cfg.modo_debug:
                logger.debug(
                    "Latência %s: upload=%.2fms decode=%.2fms whisper=%.2fms gemini=%.2fms total=%.2fms",
                    request.url.path,
                    *(tempos[etapa] for etapa in (*ETAPAS_LATENCIA, "total")),
                )
        if request.url.path not in {"/saude", "/mensagem", "/ver", "/objetos", "/audio", "/novo"}:
            resposta.headers["Cache-Control"] = "no-cache"
        resposta.headers["X-Content-Type-Options"] = "nosniff"
        resposta.headers["X-Frame-Options"] = "DENY"
        resposta.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
        return resposta

    async def autenticar(request: Request) -> None:
        ip = _ip_cliente(request, cfg.confiar_proxy)
        agora = time.monotonic()
        if limitador_token.bloqueado(ip, agora):
            raise _erro(429, "Muitas tentativas. Aguarde antes de tentar novamente.")
        autorizacao = request.headers.get("authorization", "")
        partes = autorizacao.split(" ", 1)
        token = partes[1] if len(partes) == 2 and partes[0].lower() == "bearer" else ""
        try:
            valido = secrets.compare_digest(token, cfg.api_token)
        except (TypeError, UnicodeEncodeError):
            valido = False
        if not valido:
            if limitador_token.falha(ip, agora):
                raise _erro(429, "Muitas tentativas. Aguarde antes de tentar novamente.")
            raise _erro(401, MENSAGEM_TOKEN_INVALIDO)
        limitador_token.sucesso(ip)

    def exigir_modelos_prontos() -> None:
        if not app.state.modelos_prontos:
            mensagem = "Falha ao iniciar modelos. Verifique o deploy." if app.state.erro_aquecimento else "Iniciando, tente de novo."
            raise _erro(503, mensagem)

    @app.exception_handler(HTTPException)
    async def resposta_erro(_request: Request, erro: HTTPException) -> JSONResponse:
        detalhe = erro.detail if isinstance(erro.detail, str) else "Não foi possível processar a solicitação."
        return JSONResponse(status_code=erro.status_code, content={"erro": detalhe}, headers=erro.headers)

    @app.get("/saude")
    async def saude() -> dict[str, str]:
        return {"estado": "ok"}

    @app.post("/mensagem", dependencies=[Depends(autenticar)])
    async def mensagem(payload: dict[str, Any], _request: Request) -> dict[str, str]:
        exigir_modelos_prontos()
        texto = payload.get("texto")
        if not isinstance(texto, str) or not texto.strip():
            raise _erro(400, "Informe uma mensagem de texto.")
        async with app.state.lock:
            try:
                resposta = await asyncio.to_thread(app.state.modelo.responder, texto.strip())
            except Exception as erro:
                raise _erro(502, "Não consegui responder agora. Tente novamente.") from erro
        return {"resposta": resposta}

    @app.post("/ver", dependencies=[Depends(autenticar)])
    async def ver(request: Request) -> dict[str, str]:
        exigir_modelos_prontos()
        inicio = time.perf_counter()
        try:
            conteudo, pergunta = await _ler_formulario(request)
        finally:
            _marcar_tempo(request, "upload", inicio)
        inicio = time.perf_counter()
        try:
            foto = _validar_foto(conteudo)
        finally:
            _marcar_tempo(request, "decode", inicio)
        async with app.state.lock:
            try:
                inicio = time.perf_counter()
                try:
                    descricao = await asyncio.to_thread(app.state.descritor.descrever, foto.jpg, pergunta)
                finally:
                    _marcar_tempo(request, "gemini", inicio)
            except Exception as erro:
                raise _erro(502, "Não consegui analisar esta imagem agora. Tente novamente.") from erro
            if descricao.strip():
                try:
                    await asyncio.to_thread(
                        app.state.modelo.registrar_contexto_visual,
                        pergunta or "Descreva a imagem.",
                        descricao,
                    )
                except Exception:
                    # A resposta visual continua útil mesmo se o histórico não puder ser atualizado.
                    pass
        if not descricao.strip():
            raise _erro(502, "Não consegui obter uma descrição desta imagem.")
        return {"descricao": descricao.strip()}

    @app.post("/objetos", dependencies=[Depends(autenticar)])
    async def objetos(request: Request) -> dict[str, str]:
        exigir_modelos_prontos()
        conteudo, _pergunta = await _ler_formulario(request)
        foto = _validar_foto(conteudo)
        async with app.state.lock:
            try:
                problema_qualidade = await asyncio.to_thread(_problema_qualidade_objetos, foto.bgr)
                if problema_qualidade:
                    return {"objetos": problema_qualidade}
                resultado = await asyncio.to_thread(app.state.detector.detectar, foto.bgr)
            except Exception as erro:
                raise _erro(502, "Não consegui reconhecer os objetos agora. Tente novamente.") from erro
        return {"objetos": resultado}

    @app.post("/vigia", dependencies=[Depends(autenticar)])
    async def vigia_rota(request: Request) -> dict[str, Any]:
        exigir_modelos_prontos()
        if app.state.lock.locked():
            return {"ocupado": True}
        inicio = time.perf_counter()
        try:
            conteudo, _pergunta = await _ler_formulario(request)
        finally:
            _marcar_tempo(request, "upload", inicio)
        inicio = time.perf_counter()
        try:
            foto = _validar_foto(conteudo)
        finally:
            _marcar_tempo(request, "decode", inicio)
        if app.state.lock.locked():
            return {"ocupado": True}
        await app.state.lock.acquire()
        try:
            agora = time.monotonic()
            ultima = app.state.vigia_ultima_analise
            if ultima is not None and agora - ultima < INTERVALO_MINIMO_VIGIA:
                return {"ocupado": True}
            app.state.vigia_ultima_analise = agora

            def analisar() -> Any:
                if app.state.vigia is None:
                    from iris.vision.vigia_gemini import VigiaGemini

                    app.state.vigia = VigiaGemini(cfg.gemini_api_key, cfg.modelos(), cfg.timeout_segundos)
                return app.state.vigia.analisar(foto.jpg)

            try:
                inicio = time.perf_counter()
                try:
                    resultado = await asyncio.to_thread(analisar)
                finally:
                    _marcar_tempo(request, "gemini", inicio)
            except Exception as erro:
                return {"indisponivel": True, "motivo": _motivo_erro_vigia(erro)}
            try:
                return _validar_resultado_vigia(resultado)
            except (TypeError, ValueError):
                return {"indisponivel": True, "motivo": "invalido"}
            except Exception:
                return {"indisponivel": True, "motivo": "erro"}
        finally:
            app.state.lock.release()

    @app.post("/audio", dependencies=[Depends(autenticar)])
    async def audio(request: Request) -> dict[str, Any]:
        exigir_modelos_prontos()
        inicio = time.perf_counter()
        try:
            conteudo, ativacao = await _ler_formulario_audio(request)
        finally:
            _marcar_tempo(request, "upload", inicio)
        if ativacao and app.state.lock.locked():
            return {"ocupado": True}
        inicio = time.perf_counter()
        try:
            amostras, duracao = _ler_wav_pcm(conteudo)
        finally:
            _marcar_tempo(request, "decode", inicio)
        if duracao < DURACAO_CLIPE_CURTO:
            amostras = np.pad(amostras, (0, round(TAXA_AUDIO * SILENCIO_FINAL_AUDIO)))

        async def processar() -> dict[str, Any]:
            def transcrever() -> str:
                if app.state.transcritor is None:
                    from iris.voice.transcritor_local import TranscritorLocal

                    app.state.transcritor = TranscritorLocal(cfg.modelo_whisper, idioma="pt")
                return app.state.transcritor.transcrever(amostras, 16000).strip()

            try:
                inicio = time.perf_counter()
                try:
                    texto = await asyncio.to_thread(transcrever)
                finally:
                    _marcar_tempo(request, "whisper", inicio)
            except Exception as erro:
                raise _erro(502, "Não consegui transcrever o áudio. Tente novamente.") from erro
            comando = _extrair_comando(texto) if ativacao and texto else None
            if cfg.modo_debug:
                logger.debug("Duração do áudio: %.2f s", duracao)
            if not texto:
                raise _erro(422, "Não consegui reconhecer fala no áudio.")

            if ativacao:
                if comando is None:
                    return {"ativada": False}
                if not comando.strip():
                    return {"ativada": True, "comando": False}
                pedido = comando.strip()
            else:
                pedido = texto

            if detectar_pedido_visual(pedido):
                return {"ativada": True, "precisa_imagem": True, "pergunta": pedido}

            if ativacao:
                try:
                    inicio = time.perf_counter()
                    try:
                        resposta = await asyncio.to_thread(app.state.modelo.responder, pedido)
                    finally:
                        _marcar_tempo(request, "gemini", inicio)
                except Exception as erro:
                    raise _erro(502, "Não consegui responder agora. Tente novamente.") from erro
                return {"ativada": True, "transcricao": pedido, "resposta": resposta}

            try:
                inicio = time.perf_counter()
                try:
                    resposta = await asyncio.to_thread(app.state.modelo.responder, texto)
                finally:
                    _marcar_tempo(request, "gemini", inicio)
            except Exception as erro:
                raise _erro(502, "Não consegui responder agora. Tente novamente.") from erro
            return {"transcricao": texto, "resposta": resposta}

        if ativacao:
            # Sem await entre a checagem e acquire: a ativação não entra na fila do lock.
            if app.state.lock.locked():
                return {"ocupado": True}
            await app.state.lock.acquire()
            try:
                return await processar()
            finally:
                app.state.lock.release()

        async with app.state.lock:
            return await processar()

    @app.post("/novo", dependencies=[Depends(autenticar)])
    async def novo() -> dict[str, str]:
        async with app.state.lock:
            try:
                await asyncio.to_thread(app.state.modelo.reiniciar)
            except Exception as erro:
                raise _erro(502, "Não consegui reiniciar a conversa agora.") from erro
        return {"mensagem": "Conversa reiniciada."}

    pasta_web = Path(__file__).resolve().parents[2] / "web"
    app.mount("/", StaticFiles(directory=pasta_web, html=True), name="web")
    return app


if __name__ == "__main__":
    import uvicorn

    try:
        config = Config()
        aplicacao = criar_app(config)
    except (RuntimeError, ValueError) as erro:
        raise SystemExit(str(erro)) from None
    uvicorn.run(aplicacao, host=config.host, port=config.port, workers=1)
