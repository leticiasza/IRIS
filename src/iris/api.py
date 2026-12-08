"""API HTTP do MVP da IRIS, sem inicializar os componentes de voz."""

from __future__ import annotations

import asyncio
import re
import secrets
from dataclasses import dataclass
from io import BytesIO
from pathlib import Path
from typing import Any

import numpy as np
from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse
from PIL import Image, UnidentifiedImageError
from python_multipart import MultipartParser
from python_multipart.exceptions import MultipartParseError
from python_multipart.multipart import parse_options_header
from starlette.staticfiles import StaticFiles

from iris.config import Config
from iris.core.modelo import ModeloIA
from iris.vision.descritor import Descritor
from iris.vision.detector_objetos import DetectorObjetos

MAX_FOTO_BYTES = 8 * 1024 * 1024
MAX_CORPO_MULTIPART = MAX_FOTO_BYTES + 16 * 1024
MAX_DIMENSAO = 8000
MENSAGEM_TOKEN_INVALIDO = "Token inválido."
FORMATOS_IMAGEM = {"JPEG", "PNG", "WEBP"}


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
) -> FastAPI:
    cfg = config or Config()
    if not cfg.api_token:
        raise RuntimeError("IRIS_API_TOKEN não configurado; a API não pode iniciar.")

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
        detector = detector or UltralyticsDetectorObjetos()

    app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
    app.state.modelo = modelo
    app.state.descritor = descritor
    app.state.detector = detector
    app.state.lock = asyncio.Lock()

    async def autenticar(request: Request) -> None:
        autorizacao = request.headers.get("authorization", "")
        partes = autorizacao.split(" ", 1)
        token = partes[1] if len(partes) == 2 and partes[0].lower() == "bearer" else ""
        try:
            valido = secrets.compare_digest(token, cfg.api_token)
        except (TypeError, UnicodeEncodeError):
            valido = False
        if not valido:
            raise _erro(401, MENSAGEM_TOKEN_INVALIDO)

    @app.exception_handler(HTTPException)
    async def resposta_erro(_request: Request, erro: HTTPException) -> JSONResponse:
        detalhe = erro.detail if isinstance(erro.detail, str) else "Não foi possível processar a solicitação."
        return JSONResponse(status_code=erro.status_code, content={"erro": detalhe}, headers=erro.headers)

    @app.get("/saude")
    async def saude() -> dict[str, str]:
        return {"estado": "ok"}

    @app.post("/mensagem", dependencies=[Depends(autenticar)])
    async def mensagem(payload: dict[str, Any], _request: Request) -> dict[str, str]:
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
        conteudo, pergunta = await _ler_formulario(request)
        foto = _validar_foto(conteudo)
        async with app.state.lock:
            try:
                descricao = await asyncio.to_thread(app.state.descritor.descrever, foto.jpg, pergunta)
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
        conteudo, _pergunta = await _ler_formulario(request)
        foto = _validar_foto(conteudo)
        async with app.state.lock:
            try:
                resultado = await asyncio.to_thread(app.state.detector.detectar, foto.bgr)
            except Exception as erro:
                raise _erro(502, "Não consegui reconhecer os objetos agora. Tente novamente.") from erro
        return {"objetos": resultado}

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
        aplicacao = criar_app()
    except (RuntimeError, ValueError) as erro:
        raise SystemExit(str(erro)) from None
    uvicorn.run(aplicacao, host="127.0.0.1", port=8000)
