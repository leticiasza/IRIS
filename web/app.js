"use strict";

const API_BASE = new URL("./", window.location.href);
const TOKEN_STORAGE_KEY = "iris.api-token";
const DEBUG_LATENCIA = new URL(window.location.href).searchParams.get("debug") === "1";

const telaToken = document.querySelector("#tela-token");
const formToken = document.querySelector("#form-token");
const tokenInput = document.querySelector("#token");
const erroToken = document.querySelector("#erro-token");
const conversa = document.querySelector("#conversa");
const listaMensagens = document.querySelector("#historico");
const areaHistorico = document.querySelector("#area-historico");
const botaoIrFim = document.querySelector("#ir-para-fim");
const estadoVazio = document.querySelector("#estado-vazio");
const formMensagem = document.querySelector("#form-mensagem");
const campoMensagem = document.querySelector("#texto-mensagem");
const campoPergunta = document.querySelector("#pergunta-foto");
const campoFoto = document.querySelector("#foto");
const botaoObjetos = document.querySelector("#listar-objetos");
const estadoRequisicao = document.querySelector("#estado-requisicao");
const caixaErro = document.querySelector("#erro-requisicao");
const textoErro = document.querySelector("#texto-erro");
const botaoTentar = document.querySelector("#tentar-novamente");
const botaoNova = document.querySelector("#nova-conversa");
const botaoTrocarToken = document.querySelector("#trocar-token");
const controlesFala = document.querySelector("#controles-fala");
const botaoPararFala = document.querySelector("#parar-fala");
const botaoSilenciar = document.querySelector("#silenciar");
const botaoFalar = document.querySelector("#falar");
const botaoEscuta = document.querySelector("#escuta");
const botaoCamera = document.querySelector("#camera-toggle");
const estadoCamera = document.querySelector("#estado-camera");
const videoCamera = document.querySelector("#video-camera");
const botaoVigia = document.querySelector("#vigia-toggle");
const estadoVigia = document.querySelector("#estado-vigia");
const estadoVoz = document.querySelector("#estado-voz");
const botaoMais = document.querySelector("#mais-toggle");
const painelMais = document.querySelector("#painel-mais");
const botaoFecharMais = document.querySelector("#fechar-mais");
const botaoDigitar = document.querySelector("#digitar-toggle");

let token = lerTokenSalvo();
let fotoAtual = null;
let ocupado = false;
let falaSilenciada = false;
let medicaoRespostaPendente = null;
let tarefaParaTentar = null;
let ultimoEstadoSucesso = 0;
let escutaLigada = false;
let estadoEscuta = "desligada";
let versaoEscuta = 0;
let geracaoEscuta = 0;
let geracaoFalaIRIS = 0;
let ultimaReaberturaMicrofone = -Infinity;
let recuperacaoMicrofonePendente = false;
let audioContextListener = null;
let speechGeneration = 0;
let speechResolverAtual = null;
let modoCaptura = null;
let captura = null;
let contextoAudio = null;
let wakeLock = null;
let wakeRetryTimer = null;
let wakeLockPending = false;
let avisoWakeLock = false;
let fluxoCamera = null;
let cameraPendente = null;
const cameraUsos = new Set();
let vigiaLigado = false;
let vigiaStarting = false;
let vigiaTimer = null;
let vigiaWatchdogTimer = null;
let vigiaTick = null;
let vigiaInFlight = false;
let vigiaGeracao = 0;
let vigiaFailures = 0;
let vigiaRetryAt = 0;
let vigiaFalhasAvisadas = false;
let vigiaOculto = false;
let vigiaRecuperandoCamera = false;
let vigiaRecuperouCamera = false;
let vigiaLastSuccess = 0;
let vigiaLastTick = 0;
let vigiaSemRespostaAvisada = false;
let vigiaAlertaPendente = null;
let vigiaAlertaTimer = null;
let vigiaAlertaFalando = false;
let vigiaSpeechGeneration = 0;
let vozRequestVersion = 0;
let vigiaIdleResolver = null;
const vigiaAlertasRecentes = new Map();
let voiceStarting = false;
let voiceRequestInFlight = false;
let janelaComandoTimer = null;
let manualFrames = [];
let manualSamples = 0;
let manualTimer = null;
let proximaAtivacao = true;
let noiseLevels = [];
let preRoll = [];
let preRollSamples = 0;
let activeSegment = null;
let speechBlocks = 0;
let silenceSamples = 0;
let calibrationBlocks = 0;

const TARGET_SAMPLE_RATE = 16000;
const BLOCK_SECONDS = 0.02;
const PRE_ROLL_SECONDS = 0.5;
const WAKE_SILENCE_SECONDS = 1;
const WAKE_MAX_SECONDS = 8;
const MANUAL_MAX_SECONDS = 20;
const JANELA_COMANDO_MS = 8000;
const VIGIA_INTERVAL_MS = 4000;
const VIGIA_TIMEOUT_MS = 12000;
const VIGIA_SINAL_VIDA_MS = 20000;
const VIGIA_TIQUE_MS = 30000;
const VIGIA_REPETICAO_MS = 10000;
const MICROFONE_REABRIR_INTERVALO_MS = 5000;
const FOLGA_FALA_MS = 300;

function atrasoReaberturaMicrofone(agora, ultima, intervalo = MICROFONE_REABRIR_INTERVALO_MS) {
  return Math.max(0, intervalo - (agora - ultima));
}

function criarMaquinaEscuta() {
  const permitidas = {
    desligada: ["preparando"],
    preparando: ["ouvindo", "desligada", "falando"],
    ouvindo: ["gravando_trecho", "processando", "falando", "janela_pedido", "desligada", "preparando"],
    gravando_trecho: ["ouvindo", "processando", "falando", "janela_pedido", "desligada", "preparando"],
    processando: ["ouvindo", "falando", "janela_pedido", "desligada", "preparando"],
    falando: ["ouvindo", "processando", "janela_pedido", "desligada", "preparando"],
    janela_pedido: ["gravando_trecho", "processando", "falando", "ouvindo", "desligada", "preparando"],
  };
  let estado = "desligada";
  return {
    estado: () => estado,
    transicionar(proximo) {
      if (proximo === estado || !permitidas[estado]?.includes(proximo)) return false;
      estado = proximo;
      return true;
    },
  };
}
const maquinaEscuta = criarMaquinaEscuta();

function transicionarEscuta(proximo, motivo = "fluxo") {
  if (!maquinaEscuta.transicionar(proximo)) return false;
  const ligadaAntes = escutaLigada;
  estadoEscuta = proximo;
  escutaLigada = proximo !== "desligada";
  if (ligadaAntes !== escutaLigada) geracaoEscuta++;
  versaoEscuta++;
  console.info("escuta", estadoEscuta, motivo);
  return true;
}

function lerTokenSalvo() {
  try {
    return window.localStorage.getItem(TOKEN_STORAGE_KEY) || "";
  } catch {
    return "";
  }
}

function mostrarConversa() {
  telaToken.hidden = true;
  conversa.hidden = false;
  formMensagem.hidden = true;
  controlesFala.hidden = false;
  botaoTrocarToken.hidden = false;
  painelMais.hidden = true;
  botaoMais.setAttribute("aria-expanded", "false");
  botaoDigitar.setAttribute("aria-expanded", "false");
  botaoMais.lastChild.textContent = "Mais";
  botaoDigitar.lastChild.textContent = "Digitar";
}

function pedirToken(mensagem = "") {
  telaToken.hidden = false;
  conversa.hidden = true;
  formMensagem.hidden = true;
  controlesFala.hidden = true;
  painelMais.hidden = true;
  botaoMais.setAttribute("aria-expanded", "false");
  botaoDigitar.setAttribute("aria-expanded", "false");
  botaoMais.lastChild.textContent = "Mais";
  botaoDigitar.lastChild.textContent = "Digitar";
  botaoTrocarToken.hidden = true;
  tokenInput.value = "";
  erroToken.textContent = mensagem;
  tokenInput.setAttribute("aria-invalid", String(mensagem.toLowerCase().includes("token inválido")));
  requestAnimationFrame(() => tokenInput.focus());
}

function definirEstado(mensagem, tipo = "") {
  estadoRequisicao.className = "request-status";
  estadoRequisicao.textContent = mensagem;
  estadoRequisicao.hidden = !mensagem;
  if (tipo === "loading") {
    estadoRequisicao.classList.add("is-loading");
  } else if (tipo === "success") {
    estadoRequisicao.classList.add("is-success");
    const marcador = ++ultimoEstadoSucesso;
    window.setTimeout(() => {
      if (marcador === ultimoEstadoSucesso && !ocupado) estadoRequisicao.hidden = true;
    }, 3500);
  }
}

function fecharErro() {
  caixaErro.hidden = true;
  textoErro.textContent = "";
}

function mostrarErro(mensagem) {
  definirEstado("");
  textoErro.textContent = mensagem;
  caixaErro.hidden = false;
  botaoTentar.focus();
}

function adicionarMensagem(tipo, conteudo) {
  const estavaNoFim = areaHistorico.scrollHeight - areaHistorico.scrollTop - areaHistorico.clientHeight < 48;
  const item = document.createElement("li");
  const alerta = tipo === "alert";
  item.className = `message message--${alerta ? "alert" : tipo}`;
  const rotulo = document.createElement("span");
  rotulo.className = "message-label";
  if (alerta) {
    const icone = document.createElementNS("http://www.w3.org/2000/svg", "svg");
    icone.setAttribute("viewBox", "0 0 24 24");
    icone.setAttribute("aria-hidden", "true");
    icone.setAttribute("focusable", "false");
    const forma = document.createElementNS("http://www.w3.org/2000/svg", "path");
    forma.setAttribute("d", "M10.3 3.9 2.6 17.2A2 2 0 0 0 4.3 20h15.4a2 2 0 0 0 1.7-2.8L13.7 3.9a2 2 0 0 0-3.4 0ZM12 9v4m0 4h.01");
    icone.append(forma);
    rotulo.append(icone, document.createTextNode("Alerta do Vigia"));
  } else {
    rotulo.textContent = tipo === "user" ? "Você" : "IRIS";
  }
  const balao = document.createElement("div");
  balao.className = "message-bubble";
  balao.textContent = conteudo;
  item.append(rotulo, balao);
  listaMensagens.append(item);
  estadoVazio.hidden = true;
  if (estavaNoFim) {
    botaoIrFim.hidden = true;
    requestAnimationFrame(() => areaHistorico.scrollTo({ top: areaHistorico.scrollHeight, behavior: window.matchMedia("(prefers-reduced-motion: reduce)").matches ? "auto" : "smooth" }));
  } else {
    botaoIrFim.hidden = false;
  }
}

function desativarAcoes(desativar) {
  ocupado = desativar;
  for (const controle of [
    campoMensagem, campoPergunta, campoFoto, botaoObjetos, botaoNova,
    botaoTrocarToken, formMensagem.querySelector("#enviar"),
  ]) {
    controle.disabled = desativar || (controle === botaoObjetos && !fotoAtual);
  }
  formMensagem.classList.toggle("is-loading", desativar);
  atualizarBotoesVoz();
}

function requisitar(caminho, corpo, aoTerminarEnvio, timeoutMs = 120000) {
  return new Promise((resolve, reject) => {
    const xhr = new XMLHttpRequest();
    const inicioPedido = tempoAgora();
    medicaoRespostaPendente = null;
    let latenciaRegistrada = false;
    xhr.open("POST", new URL(caminho, API_BASE).href);
    xhr.setRequestHeader("Authorization", `Bearer ${token}`);
    if (typeof corpo === "string") xhr.setRequestHeader("Content-Type", "application/json");

    let envioAnunciado = false;
    const anunciarPensamento = () => {
      if (envioAnunciado) return;
      envioAnunciado = true;
      aoTerminarEnvio();
    };
    const registrarLatencia = (sucesso) => {
      if (!DEBUG_LATENCIA || latenciaRegistrada) return;
      latenciaRegistrada = true;
      const fim = tempoAgora();
      let totalServidor = null;
      try {
        const cabecalho = xhr.getResponseHeader("Server-Timing") || "";
        const total = cabecalho.match(/(?:^|,\s*)total;dur=([\d.]+)/i);
        if (total) totalServidor = Number(total[1]);
      } catch { /* sem cabeçalho acessível */ }
      const totalCliente = fim - inicioPedido;
      const transporte = totalServidor === null ? null : Math.max(0, totalCliente - totalServidor);
      console.debug("IRIS latência", {
        pedido_ms: Number(totalCliente.toFixed(2)),
        servidor_ms: totalServidor === null ? null : Number(totalServidor.toFixed(2)),
        rede_tunel_ms: transporte === null ? null : Number(transporte.toFixed(2)),
      });
      if (sucesso) medicaoRespostaPendente = { inicio: inicioPedido, recebido: fim };
    };
    xhr.upload.addEventListener("load", anunciarPensamento);
    xhr.addEventListener("readystatechange", () => {
      if (xhr.readyState !== XMLHttpRequest.DONE) return;
      anunciarPensamento();
      registrarLatencia(xhr.status >= 200 && xhr.status < 300);
      if (xhr.status === 0) {
        reject(Object.assign(new Error("Não consegui conectar à IRIS. Verifique a conexão e tente novamente."), { motivo: "rede" }));
        return;
      }
      let dados = {};
      try {
        dados = JSON.parse(xhr.responseText || "{}");
      } catch {
        reject(Object.assign(new Error("A API devolveu uma resposta inválida."), { motivo: "invalido" }));
        return;
      }
      if (xhr.status === 401) {
        reject(Object.assign(new Error("Token inválido."), { status: 401, motivo: "erro" }));
      } else if (xhr.status < 200 || xhr.status >= 300) {
        reject(Object.assign(new Error("Não consegui concluir. Tente novamente."), { motivo: "erro" }));
      } else {
        resolve(dados);
      }
    });
    xhr.addEventListener("error", () => { registrarLatencia(false); reject(Object.assign(new Error("Não consegui conectar à IRIS. Verifique a conexão e tente novamente."), { motivo: "rede" })); });
    xhr.addEventListener("timeout", () => { registrarLatencia(false); reject(Object.assign(new Error("A conexão demorou demais. Tente novamente."), { motivo: "timeout" })); });
    xhr.timeout = timeoutMs;
    xhr.send(corpo);
  });
}

function tempoAgora() {
  return window.performance?.now ? window.performance.now() : Date.now();
}

function falar(texto, forcarSilencio = false) {
  if ((falaSilenciada && !forcarSilencio) || !("speechSynthesis" in window)) return Promise.resolve();
  speechGeneration++;
  const geracao = speechGeneration;
  if (speechResolverAtual) speechResolverAtual();
  window.speechSynthesis.cancel();
  const fala = new SpeechSynthesisUtterance(texto);
  fala.lang = "pt-BR";
  return new Promise((resolver) => {
    let finalizada = false;
    let timerSeguranca = null;
    const finalizar = (motivo) => {
      if (finalizada || geracao !== speechGeneration) return;
      finalizada = true;
      if (timerSeguranca) window.clearTimeout(timerSeguranca);
      console.info("escuta_fala", motivo);
      window.setTimeout(() => {
        if (geracao === speechGeneration && speechResolverAtual === concluir) speechResolverAtual = null;
        resolver();
      }, FOLGA_FALA_MS);
    };
    const concluir = () => finalizar("fim_seguro");
    speechResolverAtual = () => {
      if (finalizada) return;
      finalizada = true;
      if (timerSeguranca) window.clearTimeout(timerSeguranca);
      resolver();
    };
    fala.onend = () => finalizar("ended");
    fala.onerror = () => finalizar("erro_sintese");
    fala.onstart = () => {
      if (!DEBUG_LATENCIA || !medicaoRespostaPendente) return;
      const inicioFala = tempoAgora();
      if (inicioFala - medicaoRespostaPendente.recebido > 30000) {
        medicaoRespostaPendente = null;
        return;
      }
      console.debug("IRIS latência até fala", { fala_inicio_ms: Number((inicioFala - medicaoRespostaPendente.inicio).toFixed(2)) });
      medicaoRespostaPendente = null;
    };
    timerSeguranca = window.setTimeout(() => { window.speechSynthesis.cancel(); finalizar("timeout"); }, Math.min(60000, Math.max(12000, texto.length * 180)));
    window.speechSynthesis.speak(fala);
  });
}

function definirEstadoVoz(mensagem, erro = false) {
  estadoVoz.textContent = mensagem;
  estadoVoz.classList.toggle("is-error", erro);
}

function estadoEscutaLigada() {
  return avisoWakeLock
    ? "Escuta ligada. Mantenha o Safari aberto para não interromper."
    : "Escuta ligada";
}

function atualizarBotoesVoz() {
  botaoFalar.setAttribute("aria-pressed", String(modoCaptura === "manual"));
  botaoFalar.lastChild.textContent = modoCaptura === "manual" ? "Parar gravação" : "Falar";
  botaoFalar.disabled = voiceStarting || vigiaStarting || voiceRequestInFlight || ocupado || vigiaAlertaFalando;
  botaoEscuta.setAttribute("aria-pressed", String(escutaLigada));
  botaoEscuta.lastChild.textContent = escutaLigada ? "Escuta: ligada" : "Escuta: desligada";
  botaoEscuta.disabled = voiceStarting || vigiaStarting || vigiaAlertaFalando || modoCaptura === "manual" || (voiceRequestInFlight && !escutaLigada) || (ocupado && !escutaLigada);
  botaoCamera.setAttribute("aria-pressed", String(Boolean(fluxoCamera)));
  const cameraAutomatica = cameraUsos.has("escuta") || cameraUsos.has("vigia");
  botaoCamera.lastChild.textContent = fluxoCamera ? (cameraAutomatica ? "Câmera em uso" : "Câmera: desligar") : "Câmera: ligar";
  botaoCamera.disabled = Boolean(cameraPendente) || Boolean(fluxoCamera && cameraAutomatica);
  botaoVigia.setAttribute("aria-pressed", String(vigiaLigado));
  botaoVigia.lastChild.textContent = vigiaLigado || vigiaStarting ? "Vigia: ligado" : "Vigia: desligado";
  botaoVigia.disabled = vigiaStarting;
}

function atualizarAlturaVisivel() {
  const altura = window.visualViewport?.height || window.innerHeight;
  document.documentElement.style.setProperty("--viewport-height", `${altura}px`);
  if (window.scrollY !== 0) window.scrollTo(0, 0);
}

function fecharPainelMais(devolverFoco = true) {
  painelMais.hidden = true;
  botaoMais.setAttribute("aria-expanded", "false");
  botaoMais.lastChild.textContent = "Mais";
  if (devolverFoco) botaoMais.focus();
}

function alternarPainelMais() {
  if (!painelMais.hidden) {
    fecharPainelMais();
    return;
  }
  formMensagem.hidden = true;
  botaoDigitar.setAttribute("aria-expanded", "false");
  painelMais.hidden = false;
  botaoMais.setAttribute("aria-expanded", "true");
  botaoMais.lastChild.textContent = "Fechar Mais";
  requestAnimationFrame(() => campoFoto.focus());
}

function alternarDigitar() {
  if (!formMensagem.hidden) {
    formMensagem.hidden = true;
    botaoDigitar.setAttribute("aria-expanded", "false");
    botaoDigitar.lastChild.textContent = "Digitar";
    botaoDigitar.focus();
    return;
  }
  fecharPainelMais(false);
  formMensagem.hidden = false;
  botaoDigitar.setAttribute("aria-expanded", "true");
  botaoDigitar.lastChild.textContent = "Fechar digitação";
  requestAnimationFrame(() => campoMensagem.focus());
}

function estadoDaCamera(mensagem, erro = false) {
  estadoCamera.textContent = mensagem;
  estadoCamera.classList.toggle("is-error", erro);
}

function definirEstadoVigia(mensagem, erro = false) {
  estadoVigia.textContent = mensagem;
  estadoVigia.classList.toggle("is-error", erro);
}

function mantendoTelaAtiva() {
  return escutaLigada || vigiaLigado;
}

function pararCamera(uso = null, anunciar = true, preservarUsos = false) {
  if (!preservarUsos) {
    if (uso) cameraUsos.delete(uso);
    else cameraUsos.clear();
  }
  if (cameraUsos.size && !preservarUsos) {
    atualizarBotoesVoz();
    if (anunciar) estadoDaCamera("Câmera ligada");
    return;
  }
  const fluxo = fluxoCamera;
  fluxoCamera = null;
  if (fluxo) for (const faixa of fluxo.getTracks()) faixa.stop();
  videoCamera.srcObject = null;
  atualizarBotoesVoz();
  if (anunciar) estadoDaCamera("Câmera desligada");
}

async function ligarCamera(uso = "manual") {
  cameraUsos.add(uso);
  if (fluxoCamera) return true;
  if (cameraPendente) return cameraPendente;
  if (!navigator.mediaDevices?.getUserMedia) {
    cameraUsos.delete(uso);
    estadoDaCamera("A câmera não está disponível neste navegador. A voz continua funcionando.", true);
    return false;
  }
  estadoDaCamera("Ligando câmera...");
  cameraPendente = (async () => {
    try {
      const fluxo = await navigator.mediaDevices.getUserMedia({
        audio: false,
        video: {
          facingMode: { ideal: "environment" },
          width: { ideal: 1280 },
          height: { ideal: 720 },
        },
      });
      if (document.visibilityState !== "visible" || !cameraUsos.size) {
        for (const faixa of fluxo.getTracks()) faixa.stop();
        return false;
      }
      fluxoCamera = fluxo;
      for (const faixa of fluxo.getVideoTracks()) {
        faixa.addEventListener("ended", () => {
          if (fluxoCamera !== fluxo) return;
          pararCamera(null, true, true);
          if (vigiaLigado) void recuperarCameraVigia();
          else void restaurarUsosCamera();
        }, { once: true });
      }
      videoCamera.muted = true;
      videoCamera.playsInline = true;
      videoCamera.srcObject = fluxo;
      await videoCamera.play();
      await esperarVideoPronto();
      estadoDaCamera("Câmera ligada");
      return true;
    } catch (erro) {
      pararCamera(null, false, true);
      cameraUsos.delete(uso);
      const negada = ["NotAllowedError", "PermissionDeniedError", "SecurityError"].includes(erro?.name);
      const usoVigia = uso === "vigia";
      estadoDaCamera(
        usoVigia
          ? negada ? "Permissão da câmera negada. O Vigia não foi iniciado." : "Não consegui ligar a câmera. O Vigia não foi iniciado."
          : negada ? "Permissão da câmera negada. A voz continua sem imagem." : "Não consegui ligar a câmera. A voz continua sem imagem.",
        true,
      );
      return false;
    } finally {
      cameraPendente = null;
      atualizarBotoesVoz();
    }
  })();
  atualizarBotoesVoz();
  return cameraPendente;
}

async function restaurarUsosCamera(tentarAposPendente = true) {
  if (document.visibilityState !== "visible") return false;
  if (fluxoCamera) return true;
  if (cameraPendente) {
    try { await cameraPendente; } catch { /* a tentativa é tratada por quem a iniciou */ }
    if (fluxoCamera) return true;
    if (document.visibilityState !== "visible" || !tentarAposPendente) return false;
    return restaurarUsosCamera(false);
  }
  const usos = [...cameraUsos];
  if (!usos.length) return false;
  usos.sort((a, b) => Number(b === "vigia") - Number(a === "vigia"));
  await Promise.all(usos.map((uso) => ligarCamera(uso)));
  return Boolean(fluxoCamera);
}

async function recuperarCameraVigia() {
  if (!vigiaLigado || vigiaOculto || document.visibilityState !== "visible" || vigiaRecuperandoCamera) return;
  if (vigiaRecuperouCamera) {
    desligarVigiaComMotivo("camera_parou");
    return;
  }
  vigiaRecuperouCamera = true;
  vigiaRecuperandoCamera = true;
  definirEstadoVigia("Câmera parou. Tentando religar...");
  try {
    cameraUsos.add("vigia");
    if (!await restaurarUsosCamera()) {
      desligarVigiaComMotivo("camera_parou");
      return;
    }
    vigiaRecuperouCamera = false;
    vigiaTick = Date.now();
    definirEstadoVigia("Vigia ligado");
  } catch {
    desligarVigiaComMotivo("camera_parou");
  } finally {
    vigiaRecuperandoCamera = false;
  }
}

function esperarVideoPronto(limiteMs = 6000) {
  if (videoCamera.videoWidth > 0 && videoCamera.videoHeight > 0 && videoCamera.readyState >= 2) return Promise.resolve();
  return new Promise((resolver, rejeitar) => {
    let finalizado = false;
    const limpar = () => {
      window.clearTimeout(temporizador);
      videoCamera.removeEventListener("loadedmetadata", verificar);
      videoCamera.removeEventListener("loadeddata", verificar);
      videoCamera.removeEventListener("resize", verificar);
    };
    const verificar = () => {
      if (videoCamera.videoWidth <= 0 || videoCamera.videoHeight <= 0 || videoCamera.readyState < 2) return;
      finalizado = true;
      limpar();
      resolver();
    };
    const temporizador = window.setTimeout(() => {
      if (finalizado) return;
      limpar();
      rejeitar(new Error("A câmera ainda não forneceu uma imagem."));
    }, limiteMs);
    videoCamera.addEventListener("loadedmetadata", verificar);
    videoCamera.addEventListener("loadeddata", verificar);
    videoCamera.addEventListener("resize", verificar);
  });
}

async function capturarQuadro(ladoMaximo = 1280) {
  if (!fluxoCamera) throw new Error("A câmera não está ligada.");
  await esperarVideoPronto();
  if (!fluxoCamera) throw new Error("A câmera não está ligada.");
  const larguraOriginal = videoCamera.videoWidth;
  const alturaOriginal = videoCamera.videoHeight;
  const escala = Math.min(1, ladoMaximo / Math.max(larguraOriginal, alturaOriginal));
  const canvas = document.createElement("canvas");
  canvas.width = Math.max(1, Math.round(larguraOriginal * escala));
  canvas.height = Math.max(1, Math.round(alturaOriginal * escala));
  const contexto = canvas.getContext("2d", { alpha: false });
  if (!contexto) throw new Error("Não consegui capturar a imagem.");
  contexto.drawImage(videoCamera, 0, 0, canvas.width, canvas.height);
  return new Promise((resolver, rejeitar) => {
    canvas.toBlob((imagem) => {
      if (imagem) resolver(imagem);
      else rejeitar(new Error("Não consegui capturar a imagem."));
    }, "image/jpeg", 0.86);
  });
}

function invalidarAlertaVigiaPendente() {
  vigiaAlertaPendente = null;
  if (vigiaAlertaTimer) window.clearTimeout(vigiaAlertaTimer);
  vigiaAlertaTimer = null;
}

async function falarAlertaVigia(alerta) {
  if (!vigiaLigado || voiceRequestInFlight) return;
  const geracaoFala = ++vigiaSpeechGeneration;
  vigiaAlertaFalando = true;
  atualizarBotoesVoz();
  try {
    await pausarFalarRetomar(alerta.mensagem, true, true, geracaoFala);
  } catch {
    definirEstadoVoz("Não consegui falar o alerta do Vigia.", true);
  } finally {
    if (geracaoFala === vigiaSpeechGeneration) {
      vigiaAlertaFalando = false;
      atualizarBotoesVoz();
      drenarAlertaVigia();
    }
  }
}

function drenarAlertaVigia() {
  if (!vigiaAlertaPendente || !vigiaLigado) return;
  if (vigiaAlertaTimer) window.clearTimeout(vigiaAlertaTimer);
  if (voiceRequestInFlight || ocupado || vigiaAlertaFalando || window.speechSynthesis?.speaking) {
    vigiaAlertaTimer = window.setTimeout(drenarAlertaVigia, 250);
    return;
  }
  const alerta = vigiaAlertaPendente;
  vigiaAlertaPendente = null;
  vigiaAlertaTimer = null;
  void falarAlertaVigia(alerta);
}

function anunciarAlertaVigia(alerta) {
  if (!vigiaLigado || !alerta.alerta) return;
  const agora = Date.now();
  for (const [mensagem, instante] of vigiaAlertasRecentes) {
    if (agora - instante >= VIGIA_REPETICAO_MS) vigiaAlertasRecentes.delete(mensagem);
  }
  const anterior = vigiaAlertasRecentes.get(alerta.mensagem);
  if (alerta.urgencia !== "alta" && anterior && agora - anterior < VIGIA_REPETICAO_MS) return;
  vigiaAlertasRecentes.set(alerta.mensagem, agora);
  adicionarMensagem("alert", alerta.mensagem);
  if (alerta.urgencia === "alta") {
    invalidarAlertaVigiaPendente();
    window.speechSynthesis?.cancel();
    void falarAlertaVigia(alerta);
    return;
  }
  vigiaAlertaPendente = alerta;
  drenarAlertaVigia();
}

const MENSAGENS_FIM_VIGIA = Object.freeze({
  cota: "Cota do Gemini esgotada",
  erro: "Sem resposta do servidor",
  token: "Token inválido",
  invalido: "Resposta inválida do Vigia",
  rede: "Falha de rede",
  timeout: "Tempo de resposta esgotado",
  camera_parou: "Câmera parou",
  tela_oculta: "Tela oculta",
  inesperado: "Erro inesperado",
  usuario: "Vigia desligado",
});

function desligarVigiaComMotivo(motivo, anunciar = true) {
  if (!vigiaLigado && !vigiaStarting) return;
  vigiaLigado = false;
  vigiaStarting = false;
  vigiaOculto = false;
  vigiaGeracao++;
  if (vigiaTimer) window.clearInterval(vigiaTimer);
  vigiaTimer = null;
  invalidarAlertaVigiaPendente();
  vigiaAlertasRecentes.clear();
  if (vigiaAlertaFalando) window.speechSynthesis?.cancel();
  vigiaSpeechGeneration++;
  vigiaAlertaFalando = false;
  pararCamera("vigia");
  liberarWakeLock();
  const codigo = Object.hasOwn(MENSAGENS_FIM_VIGIA, motivo) ? motivo : "inesperado";
  const mensagem = MENSAGENS_FIM_VIGIA[codigo];
  definirEstadoVigia(codigo === "usuario" ? mensagem : `Vigia desligado: ${mensagem}`, codigo !== "usuario");
  atualizarBotoesVoz();
  console.info(codigo);
  if (anunciar) void pausarFalarRetomar(mensagem, false, true).catch(() => {});
}

function registrarFalhaVigia(motivo = "erro") {
  if (!vigiaLigado) return;
  vigiaFailures++;
  const codigo = Object.hasOwn(MENSAGENS_FIM_VIGIA, motivo) ? motivo : "erro";
  if (!vigiaFalhasAvisadas) {
    vigiaFalhasAvisadas = true;
    definirEstadoVigia("Vigia com falhas. Tentando novamente.", true);
    void pausarFalarRetomar("Vigia com falhas", false, true).catch(() => {});
  }
  if (vigiaFailures > 3) {
    desligarVigiaComMotivo(codigo);
    return;
  }
  const espera = [4, 8, 16][vigiaFailures - 1];
  vigiaRetryAt = Date.now() + espera * 1000;
}

async function analisarQuadroVigia() {
  if (!vigiaLigado || vigiaInFlight || ocupado || voiceRequestInFlight || document.visibilityState !== "visible") return;
  if (vigiaOculto) return;
  if (!fluxoCamera) {
    void recuperarCameraVigia();
    return;
  }
  vigiaInFlight = true;
  const geracao = vigiaGeracao;
  const versaoVoz = vozRequestVersion;
  let quadro = null;
  try {
    quadro = await capturarQuadro(640);
    if (!vigiaLigado || vigiaOculto || document.visibilityState !== "visible" || geracao !== vigiaGeracao || versaoVoz !== vozRequestVersion || voiceRequestInFlight) return;
    const formulario = new FormData();
    formulario.append("foto", quadro, "vigia.jpg");
    const resposta = await requisitar("vigia", formulario, () => {}, VIGIA_TIMEOUT_MS);
    if (!vigiaLigado || vigiaOculto || document.visibilityState !== "visible" || geracao !== vigiaGeracao || versaoVoz !== vozRequestVersion || voiceRequestInFlight) return;
    if (resposta.ocupado === true) return;
    if (resposta.indisponivel === true) {
      const motivo = ["cota", "erro", "invalido"].includes(resposta.motivo) ? resposta.motivo : "erro";
      if (motivo === "cota") desligarVigiaComMotivo(motivo);
      else registrarFalhaVigia(motivo);
      return;
    }
    if (
      typeof resposta.alerta !== "boolean"
      || typeof resposta.mensagem !== "string"
      || !["alta", "media"].includes(resposta.urgencia)
    ) {
      registrarFalhaVigia("invalido");
      return;
    }
    vigiaFailures = 0;
    vigiaRetryAt = 0;
    vigiaFalhasAvisadas = false;
    vigiaLastSuccess = Date.now();
    vigiaSemRespostaAvisada = false;
    definirEstadoVigia("Vigia ligado");
    if (resposta.alerta) anunciarAlertaVigia(resposta);
  } catch (erro) {
    if (erro?.status === 401 && vigiaLigado && geracao === vigiaGeracao) {
      desligarVigiaComMotivo("token");
      token = "";
      try { window.localStorage.removeItem(TOKEN_STORAGE_KEY); } catch { /* storage indisponível */ }
      pedirToken("Token inválido ou expirado. Cole um token válido para continuar.");
      return;
    }
    if (vigiaLigado && !vigiaOculto && document.visibilityState === "visible" && geracao === vigiaGeracao && versaoVoz === vozRequestVersion && !voiceRequestInFlight) {
      if (!fluxoCamera || videoCamera.videoWidth <= 0 || videoCamera.videoHeight <= 0) {
        void recuperarCameraVigia();
      } else {
        const motivo = ["rede", "timeout", "invalido", "erro"].includes(erro?.motivo) ? erro.motivo : "inesperado";
        registrarFalhaVigia(motivo);
      }
    }
  } finally {
    quadro = null;
    vigiaInFlight = false;
    if (vigiaIdleResolver) {
      const resolver = vigiaIdleResolver;
      vigiaIdleResolver = null;
      resolver();
    }
  }
}

async function tiqueVigia() {
  const retomar = escutaLigada && modoCaptura === "wake";
  if (retomar) pararCaptura();
  await tocarTiqueDiscreto();
  if (retomar && escutaLigada && !voiceRequestInFlight) await iniciarCaptura("wake");
}

async function tocarTiqueDiscreto() {
  try {
    const contexto = prepararContextoAudio();
    const oscilador = contexto.createOscillator();
    const volume = contexto.createGain();
    oscilador.type = "sine";
    oscilador.frequency.value = 660;
    volume.gain.setValueAtTime(0.0001, contexto.currentTime);
    volume.gain.exponentialRampToValueAtTime(0.035, contexto.currentTime + 0.01);
    volume.gain.exponentialRampToValueAtTime(0.0001, contexto.currentTime + 0.08);
    oscilador.connect(volume);
    volume.connect(contexto.destination);
    oscilador.start();
    oscilador.stop(contexto.currentTime + 0.09);
    await new Promise((resolver) => window.setTimeout(resolver, 100));
  } catch { /* o tique não deve interromper o Vigia */ }
}

function pulsarVigia() {
  if (!vigiaLigado) return;
  const agora = Date.now();
  if (document.visibilityState === "visible" && !vigiaOculto && vigiaFailures === 0 && agora - vigiaLastSuccess >= VIGIA_SINAL_VIDA_MS && !vigiaSemRespostaAvisada) {
    vigiaSemRespostaAvisada = true;
    definirEstadoVigia("Vigia sem resposta", true);
    if (!voiceRequestInFlight && !ocupado) void pausarFalarRetomar("Vigia sem resposta", false, true).catch(() => {});
  }
  if (
    agora - vigiaLastSuccess < VIGIA_SINAL_VIDA_MS
    && agora - vigiaLastTick >= VIGIA_TIQUE_MS
    && !vigiaInFlight && !voiceRequestInFlight && !ocupado
    && !window.speechSynthesis?.speaking
  ) {
    vigiaLastTick = agora;
    void tiqueVigia().catch(() => {});
  }
  const reintentarAgora = vigiaRetryAt > 0 && agora >= vigiaRetryAt;
  const analiseRegular = agora - vigiaTick >= VIGIA_INTERVAL_MS;
  if (reintentarAgora || (vigiaRetryAt === 0 && analiseRegular)) {
    vigiaTick = agora;
    vigiaRetryAt = 0;
    void analisarQuadroVigia();
  }
}

async function ligarVigia() {
  if (vigiaLigado || vigiaStarting || voiceRequestInFlight || ocupado) return;
  vigiaStarting = true;
  atualizarBotoesVoz();
  definirEstadoVigia("Preparando Vigia...");
  const aviso = pausarFalarRetomar("Vigia experimental. Não substitui bengala nem cão-guia.", false, true);
  try {
    const cameraPronta = await ligarCamera("vigia");
    await aviso;
    if (!cameraPronta) {
      desligarVigiaComMotivo("camera_parou");
      return;
    }
    vigiaLigado = true;
    vigiaOculto = false;
    vigiaGeracao++;
    vigiaFailures = 0;
    vigiaRetryAt = 0;
    vigiaFalhasAvisadas = false;
    vigiaRecuperouCamera = false;
    vigiaLastSuccess = Date.now();
    vigiaLastTick = Date.now();
    vigiaTick = Date.now();
    vigiaSemRespostaAvisada = false;
    vigiaTimer = window.setInterval(pulsarVigia, 1000);
    void bloquearTela();
    definirEstadoVigia("Vigia ligado");
  } catch {
    desligarVigiaComMotivo("inesperado");
  } finally {
    vigiaStarting = false;
    atualizarBotoesVoz();
  }
}

function desligarVigia(anunciar = true) {
  desligarVigiaComMotivo("usuario", anunciar);
}

function mensagemDePermissao(erro) {
  if (!window.isSecureContext || !navigator.mediaDevices?.getUserMedia) {
    return "O microfone precisa de uma página HTTPS no Safari.";
  }
  if (["NotAllowedError", "PermissionDeniedError", "SecurityError"].includes(erro?.name)) {
    return "Permissão do microfone negada. Autorize o microfone para a IRIS nos ajustes do Safari.";
  }
  if (["NotFoundError", "DevicesNotFoundError"].includes(erro?.name)) {
    return "Não encontrei um microfone disponível neste iPhone.";
  }
  return "Não consegui iniciar o microfone. Verifique a permissão e tente novamente.";
}

function prepararContextoAudio() {
  const ConstrutorAudio = window.AudioContext || window.webkitAudioContext;
  if (!ConstrutorAudio) throw new Error("Este Safari não oferece captura de áudio.");
  if (!contextoAudio) contextoAudio = new ConstrutorAudio();
  if (!audioContextListener) {
    audioContextListener = () => {
      console.info("escuta_audio_context", contextoAudio.state === "running" ? "running" : contextoAudio.state);
      if (contextoAudio.state === "closed" && escutaLigada) void falhaTerminalMicrofone("contexto_fechado");
      else if (contextoAudio.state === "suspended" && escutaLigada && document.visibilityState === "visible" && estadoEscuta !== "falando") void retomarContextoAudio("contexto_suspenso");
    };
    contextoAudio.addEventListener?.("statechange", audioContextListener);
  }
  return contextoAudio;
}

function definirGateMicrofone(aberto, motivo = "gate") {
  if (!captura?.processador) return;
  captura.gateAberto = aberto;
  captura.processador.port.postMessage({ type: "gate", open: aberto });
  console.info("escuta_gate", aberto ? "aberto" : "fechado", motivo);
}

async function iniciarCaptura(modo, gateInicial = true) {
  if (captura) {
    const faixaExistente = captura.fluxo.getAudioTracks()[0];
    if (faixaExistente?.readyState === "live") {
      modoCaptura = modo;
      reiniciarDetector();
      definirGateMicrofone(gateInicial, "captura_reutilizada");
      atualizarBotoesVoz();
      return;
    }
    await descartarGrafoCaptura(false);
  }
  if (!window.isSecureContext) throw new Error("O microfone precisa de uma página HTTPS no Safari.");
  if (!navigator.mediaDevices?.getUserMedia) throw new Error("Este Safari não oferece acesso ao microfone.");
  const contexto = prepararContextoAudio();
  if (contexto.state === "suspended") await contexto.resume();
  const fluxo = await navigator.mediaDevices.getUserMedia({
    audio: { channelCount: { ideal: 1 }, echoCancellation: true, noiseSuppression: true, autoGainControl: true }, video: false,
  });
  try {
    if (!contexto.audioWorklet || typeof AudioWorkletNode === "undefined") throw new Error("Este Safari não oferece o processamento de áudio necessário.");
    await contexto.audioWorklet.addModule(new URL("voice-worklet.js", document.baseURI).href);
    const fonte = contexto.createMediaStreamSource(fluxo);
    const processador = new AudioWorkletNode(contexto, "iris-audio-capture", { numberOfInputs: 1, numberOfOutputs: 1, outputChannelCount: [1] });
    const silencioso = contexto.createGain();
    silencioso.gain.value = 0;
    processador.port.onmessage = (evento) => tratarBlocoAudio(evento.data, contexto.sampleRate);
    fonte.connect(processador); processador.connect(silencioso); silencioso.connect(contexto.destination);
    captura = { fluxo, fonte, processador, silencioso, gateAberto: false };
    instalarEventosMicrofone(fluxo);
    modoCaptura = modo;
    reiniciarDetector();
    definirGateMicrofone(gateInicial, "captura_iniciada");
    atualizarBotoesVoz();
  } catch (erro) {
    for (const faixa of fluxo.getAudioTracks()) faixa.stop();
    throw erro;
  }
}

function instalarEventosMicrofone(fluxo) {
  for (const faixa of fluxo.getAudioTracks()) {
    faixa.addEventListener("ended", () => { console.info("escuta_trilha", "ended"); if (escutaLigada) void recuperarMicrofone("trilha_encerrada"); });
    faixa.addEventListener("mute", () => { console.info("escuta_trilha", "mute"); if (escutaLigada) void recuperarMicrofone("trilha_mutada"); });
    faixa.addEventListener("unmute", () => console.info("escuta_trilha", "unmute"));
  }
}

async function descartarGrafoCaptura(pararTrilhas = false) {
  const atual = captura;
  captura = null; modoCaptura = null;
  if (!atual) return;
  try { atual.processador.port.postMessage({ type: "gate", open: false }); } catch { /* worklet encerrado */ }
  atual.processador.port.onmessage = null;
  try { atual.fonte.disconnect(); } catch { /* já desconectado */ }
  try { atual.processador.disconnect(); } catch { /* já desconectado */ }
  try { atual.silencioso.disconnect(); } catch { /* já desconectado */ }
  if (pararTrilhas) for (const faixa of atual.fluxo.getAudioTracks()) faixa.stop();
}

function pararCaptura() {
  definirGateMicrofone(false, "pausada");
  modoCaptura = null;
}

async function retomarContextoAudio(motivo) {
  try { if (contextoAudio?.state === "suspended") await contextoAudio.resume(); console.info("escuta_audio_context", contextoAudio?.state || "indisponivel", motivo); }
  catch { console.info("escuta_audio_context", "resume_falhou", motivo); }
}

async function recuperarMicrofone(motivo) {
  const sessao = geracaoEscuta;
  if (!escutaLigada || document.visibilityState !== "visible" || recuperacaoMicrofonePendente || estadoEscuta === "desligada") return;
  recuperacaoMicrofonePendente = true;
  geracaoFalaIRIS++;
  transicionarEscuta("preparando", motivo);
  const espera = atrasoReaberturaMicrofone(Date.now(), ultimaReaberturaMicrofone);
  window.setTimeout(async () => {
    if (!escutaLigada || sessao !== geracaoEscuta) { recuperacaoMicrofonePendente = false; return; }
    ultimaReaberturaMicrofone = Date.now();
    try {
      await descartarGrafoCaptura(false);
      await iniciarCaptura("wake", false);
      if (!escutaLigada || sessao !== geracaoEscuta) return;
      definirGateMicrofone(false, "anuncio_reinicio");
      transicionarEscuta("falando", motivo);
      await falar("Microfone reiniciado", true);
      if (escutaLigada && sessao === geracaoEscuta) {
        await retomarContextoAudio("apos_reinicio"); modoCaptura = "wake";
        if (document.visibilityState === "visible") definirGateMicrofone(true, "apos_reinicio");
        if (!voiceRequestInFlight) transicionarEscuta(proximaAtivacao ? "ouvindo" : "janela_pedido", "microfone_recuperado");
      }
    } catch (erro) { await falhaTerminalMicrofone(erro?.name || "reabertura_falhou"); }
    finally { recuperacaoMicrofonePendente = false; }
  }, espera);
}

async function falhaTerminalMicrofone(motivo) {
  if (!escutaLigada) return;
  console.info("escuta_desligamento", motivo);
  const mensagem = "Microfone desconectado. Escuta desligada.";
  geracaoFalaIRIS++;
  transicionarEscuta("desligada", motivo); encerrarJanelaComando(); liberarWakeLock();
  await descartarGrafoCaptura(true); pararCamera("escuta");
  definirEstadoVoz(mensagem, true); atualizarBotoesVoz(); await falar(mensagem, true);
}

function rms(bloco) {
  let soma = 0;
  for (let indice = 0; indice < bloco.length; indice++) soma += bloco[indice] * bloco[indice];
  return Math.sqrt(soma / Math.max(1, bloco.length));
}

function limiarAtual() {
  if (!noiseLevels.length) return 0.008;
  const ordenados = [...noiseLevels].sort((a, b) => a - b);
  const meio = Math.floor(ordenados.length / 2);
  const mediana = ordenados.length % 2 ? ordenados[meio] : (ordenados[meio - 1] + ordenados[meio]) / 2;
  return Math.min(0.2, Math.max(0.008, mediana * 3));
}

function guardarPreRoll(bloco, taxa) {
  const copia = bloco.slice();
  preRoll.push(copia);
  preRollSamples += copia.length;
  const maximo = Math.round(taxa * PRE_ROLL_SECONDS);
  while (preRoll.length && preRollSamples - preRoll[0].length >= maximo) {
    preRollSamples -= preRoll.shift().length;
  }
}

function reiniciarDetector() {
  noiseLevels = [];
  preRoll = [];
  preRollSamples = 0;
  activeSegment = null;
  speechBlocks = 0;
  silenceSamples = 0;
  calibrationBlocks = 0;
}

function encerrarJanelaComando() {
  if (janelaComandoTimer) window.clearTimeout(janelaComandoTimer);
  janelaComandoTimer = null;
}

function abrirJanelaComando() {
  encerrarJanelaComando();
  proximaAtivacao = false;
  transicionarEscuta("janela_pedido", "janela_8s");
  if (document.visibilityState === "visible") definirGateMicrofone(true, "janela_pedido");
  definirEstadoVoz("Diga seu pedido em até 8 segundos.");
  janelaComandoTimer = window.setTimeout(() => {
    janelaComandoTimer = null;
    proximaAtivacao = true;
    reiniciarDetector();
    if (escutaLigada) { transicionarEscuta("ouvindo", "janela_expirada"); if (document.visibilityState === "visible") definirGateMicrofone(true, "janela_expirada"); definirEstadoVoz(estadoEscutaLigada(), avisoWakeLock); }
  }, JANELA_COMANDO_MS);
}

function tratarBlocoAudio(blocoRecebido, taxa) {
  const bloco = blocoRecebido instanceof Float32Array ? blocoRecebido : new Float32Array(blocoRecebido);
  if (modoCaptura === "manual") {
    manualFrames.push(bloco.slice());
    manualSamples += bloco.length;
    if (manualSamples >= taxa * MANUAL_MAX_SECONDS) void encerrarFalar(true);
    return;
  }
  if (modoCaptura !== "wake" || !escutaLigada || ocupado || voiceRequestInFlight) return;

  const nivel = rms(bloco);
  const threshold = limiarAtual();
  if (activeSegment) {
    activeSegment.push(bloco.slice());
    if (nivel > threshold) silenceSamples = 0;
    else silenceSamples += bloco.length;
    const duracao = activeSegment.reduce((total, parte) => total + parte.length, 0) / taxa;
    if (silenceSamples >= taxa * WAKE_SILENCE_SECONDS || duracao >= WAKE_MAX_SECONDS) {
      void enviarSegmentoWake(taxa);
    }
    return;
  }

  guardarPreRoll(bloco, taxa);
  if (calibrationBlocks < Math.ceil(0.5 / BLOCK_SECONDS)) {
    noiseLevels.push(nivel);
    calibrationBlocks++;
    return;
  }
  if (nivel <= threshold) {
    noiseLevels.push(nivel);
    if (noiseLevels.length > 50) noiseLevels.shift();
    speechBlocks = 0;
    return;
  }
  speechBlocks++;
  if (speechBlocks >= 2) {
    transicionarEscuta("gravando_trecho", "voz_detectada");
    activeSegment = preRoll.map((parte) => parte.slice());
    silenceSamples = 0;
    speechBlocks = 0;
  }
}

function concatenarBlocos(blocos) {
  const total = blocos.reduce((soma, bloco) => soma + bloco.length, 0);
  const resultado = new Float32Array(total);
  let offset = 0;
  for (const bloco of blocos) {
    resultado.set(bloco, offset);
    offset += bloco.length;
  }
  return resultado;
}

function paraPcm16(blocos, taxaEntrada) {
  const entrada = Array.isArray(blocos) ? concatenarBlocos(blocos) : blocos;
  const quantidade = Math.max(1, Math.floor(entrada.length * TARGET_SAMPLE_RATE / taxaEntrada));
  const amostras = new Int16Array(quantidade);
  for (let indice = 0; indice < quantidade; indice++) {
    const origem = indice * taxaEntrada / TARGET_SAMPLE_RATE;
    const anterior = Math.min(Math.floor(origem), entrada.length - 1);
    const seguinte = Math.min(anterior + 1, entrada.length - 1);
    const fracao = origem - anterior;
    const valor = entrada[anterior] * (1 - fracao) + entrada[seguinte] * fracao;
    amostras[indice] = Math.round(Math.max(-1, Math.min(1, valor)) * (valor < 0 ? 32768 : 32767));
  }
  return amostras;
}

function criarWav(blocos, taxaEntrada) {
  const amostras = paraPcm16(blocos, taxaEntrada);
  const buffer = new ArrayBuffer(44 + amostras.byteLength);
  const vista = new DataView(buffer);
  const texto = (offset, valor) => {
    for (let indice = 0; indice < valor.length; indice++) vista.setUint8(offset + indice, valor.charCodeAt(indice));
  };
  texto(0, "RIFF"); vista.setUint32(4, 36 + amostras.byteLength, true); texto(8, "WAVE");
  texto(12, "fmt "); vista.setUint32(16, 16, true); vista.setUint16(20, 1, true);
  vista.setUint16(22, 1, true); vista.setUint32(24, TARGET_SAMPLE_RATE, true);
  vista.setUint32(28, TARGET_SAMPLE_RATE * 2, true); vista.setUint16(32, 2, true);
  vista.setUint16(34, 16, true); texto(36, "data"); vista.setUint32(40, amostras.byteLength, true);
  new Int16Array(buffer, 44).set(amostras);
  return new Blob([buffer], { type: "audio/wav" });
}

function formularioAudio(wav, ativacao) {
  const dados = new FormData();
  dados.append("ativacao", String(ativacao));
  dados.append("audio", wav, "trecho.wav");
  return dados;
}

async function enviarSegmentoWake(taxa) {
  if (!activeSegment || voiceRequestInFlight) return;
  const blocos = activeSegment;
  activeSegment = null;
  preRoll = [];
  preRollSamples = 0;
  silenceSamples = 0;
  const ativacao = proximaAtivacao;
  proximaAtivacao = true;
  if (!ativacao) encerrarJanelaComando();
  transicionarEscuta("processando", "trecho_enviado");
  const wav = criarWav(blocos, taxa);
  await enviarAudio(wav, ativacao);
}

async function processarPedidoVisual(pergunta, sessao = geracaoEscuta) {
  let quadro = null;
  if (modoCaptura === "wake") definirGateMicrofone(false, "pedido_visual");
  transicionarEscuta("processando", "pedido_visual");
  definirEstadoVoz("Olhando...");
  try {
    if (!fluxoCamera) throw new Error("A câmera não está ligada.");
    await esperarVideoPronto();
    if (!fluxoCamera) throw new Error("A câmera não está ligada.");
    await tocarBipe();
    quadro = await capturarQuadro();
    const formulario = new FormData();
    formulario.append("foto", quadro, "foto.jpg");
    formulario.append("pergunta", pergunta);
    const resposta = await requisitar("ver", formulario, () => definirEstadoVoz("Olhando..."));
    if (sessao !== geracaoEscuta) return true;
    if (typeof resposta.descricao !== "string" || !resposta.descricao.trim()) {
      throw new Error("Não consegui analisar a imagem. Tente novamente.");
    }
    adicionarMensagem("user", pergunta);
    adicionarMensagem("assistant", resposta.descricao.trim());
    await pausarFalarRetomar(resposta.descricao.trim());
    return false;
  } catch (erro) {
    if (erro?.status === 401) throw erro;
    const mensagem = erro instanceof Error ? erro.message : "Não consegui analisar a imagem. Tente novamente.";
    definirEstadoVoz(mensagem, true);
    await pausarFalarRetomar(mensagem, false, true);
    return true;
  } finally {
    quadro = null;
  }
}

async function enviarAudio(wav, ativacao) {
  let preservarEstadoVoz = false;
  voiceRequestInFlight = true;
  if (escutaLigada) transicionarEscuta("processando", "requisicao_audio");
  const sessao = geracaoEscuta;
  vozRequestVersion++;
  invalidarAlertaVigiaPendente();
  if (vigiaInFlight) {
    await aguardarAnaliseVigia();
    if (sessao !== geracaoEscuta) {
      voiceRequestInFlight = false;
      atualizarBotoesVoz();
      return;
    }
  }
  atualizarBotoesVoz();
  definirEstadoVoz("Pensando...");
  try {
    const resposta = await requisitar("audio", formularioAudio(wav, ativacao), () => definirEstadoVoz("Pensando..."));
    if (sessao !== geracaoEscuta) return;
    if (resposta.ocupado === true) return;
    if (resposta.precisa_imagem === true) {
      if (typeof resposta.pergunta !== "string" || !resposta.pergunta.trim()) {
        throw new Error("Não consegui entender o pedido da imagem.");
      }
      preservarEstadoVoz = await processarPedidoVisual(resposta.pergunta.trim(), sessao);
      return;
    }
    if (ativacao) {
      if (resposta.ativada !== true) return;
      if (resposta.comando === false) {
        if (!escutaLigada) return;
        definirEstadoVoz("Pois não?");
        await pausarFalarRetomar("Pois não?", true);
        if (escutaLigada) {
          abrirJanelaComando();
          preservarEstadoVoz = true;
        }
        return;
      }
      if (typeof resposta.transcricao !== "string" || typeof resposta.resposta !== "string") {
        throw new Error("A resposta de voz veio incompleta. Tente novamente.");
      }
      adicionarMensagem("user", resposta.transcricao);
      adicionarMensagem("assistant", resposta.resposta);
      await pausarFalarRetomar(resposta.resposta);
      return;
    }
    if (typeof resposta.transcricao !== "string" || typeof resposta.resposta !== "string") {
      throw new Error("A resposta de voz veio incompleta. Tente novamente.");
    }
    adicionarMensagem("user", resposta.transcricao);
    adicionarMensagem("assistant", resposta.resposta);
    await pausarFalarRetomar(resposta.resposta);
  } catch (erro) {
    if (erro && erro.status === 401) {
      token = "";
      try { window.localStorage.removeItem(TOKEN_STORAGE_KEY); } catch { /* storage indisponível */ }
      pedirToken("Token inválido ou expirado. Cole um token válido para continuar.");
      transicionarEscuta("desligada", "token_invalido");
      encerrarJanelaComando();
      liberarWakeLock();
      await descartarGrafoCaptura(true);
      if (vigiaLigado) desligarVigiaComMotivo("token");
      pararCamera();
      return;
    }
    definirEstadoVoz(erro instanceof Error ? erro.message : "Não consegui processar o áudio.", true);
    preservarEstadoVoz = true;
  } finally {
    voiceRequestInFlight = false;
    if (escutaLigada && sessao === geracaoEscuta && modoCaptura === "wake" && captura) reiniciarDetector();
    if (escutaLigada && sessao === geracaoEscuta && !recuperacaoMicrofonePendente && modoCaptura !== "manual" && captura) {
      await retomarContextoAudio("fim_requisicao");
      modoCaptura = "wake";
      if (document.visibilityState === "visible") definirGateMicrofone(true, "fim_requisicao");
      const alvo = proximaAtivacao ? "ouvindo" : "janela_pedido";
      transicionarEscuta(alvo, "fim_requisicao");
      if (!preservarEstadoVoz) definirEstadoVoz(alvo === "janela_pedido" ? "Diga seu pedido em até 8 segundos." : estadoEscutaLigada(), avisoWakeLock);
    } else if (!escutaLigada && modoCaptura !== "manual") {
      definirEstadoVoz("Escuta desligada");
    }
    atualizarBotoesVoz();
  }
}

function aguardarAnaliseVigia() {
  return new Promise((resolver) => {
    let finalizada = false;
    const timer = window.setTimeout(() => {
      if (!finalizada && vigiaInFlight) {
        vigiaGeracao++;
        vigiaInFlight = false;
        vigiaIdleResolver = null;
        registrarFalhaVigia("timeout");
      }
      finalizada = true;
      resolver();
    }, VIGIA_TIMEOUT_MS + 8000);
    vigiaIdleResolver = () => {
      if (finalizada) return;
      finalizada = true;
      window.clearTimeout(timer);
      vigiaIdleResolver = null;
      resolver();
    };
  });
}

async function pausarFalarRetomar(texto, comBipe = false, forcarSilencio = false, geracaoVigia = null) {
  const sessao = geracaoEscuta;
  const numeroFala = ++geracaoFalaIRIS;
  const retomar = escutaLigada && modoCaptura === "wake";
  const estadoAnterior = estadoEscuta;
  if (retomar) definirGateMicrofone(false, "fala");
  if (escutaLigada) transicionarEscuta("falando", "sintese");
  if (comBipe && (!falaSilenciada || forcarSilencio)) await tocarBipe();
  await falar(texto, forcarSilencio);
  if (numeroFala !== geracaoFalaIRIS || sessao !== geracaoEscuta) return;
  if (retomar && escutaLigada && !voiceRequestInFlight && (geracaoVigia === null || geracaoVigia === vigiaSpeechGeneration)) {
    await retomarContextoAudio("apos_fala");
    modoCaptura = "wake";
    if (document.visibilityState === "visible") definirGateMicrofone(true, "apos_fala");
    const alvo = estadoAnterior === "janela_pedido" || !proximaAtivacao ? "janela_pedido" : "ouvindo";
    transicionarEscuta(alvo, "fala_concluida");
    definirEstadoVoz(alvo === "janela_pedido" ? "Diga seu pedido em até 8 segundos." : estadoEscutaLigada(), avisoWakeLock);
  }
}

function tocarBipe() {
  try {
    const contexto = prepararContextoAudio();
    const oscilador = contexto.createOscillator();
    const volume = contexto.createGain();
    oscilador.type = "sine";
    oscilador.frequency.value = 880;
    volume.gain.setValueAtTime(0.0001, contexto.currentTime);
    volume.gain.exponentialRampToValueAtTime(0.12, contexto.currentTime + 0.015);
    volume.gain.exponentialRampToValueAtTime(0.0001, contexto.currentTime + 0.14);
    oscilador.connect(volume);
    volume.connect(contexto.destination);
    oscilador.start();
    oscilador.stop(contexto.currentTime + 0.15);
    return new Promise((resolver) => window.setTimeout(resolver, 170));
  } catch {
    return Promise.resolve();
  }
}

function vibrar() {
  try { navigator.vibrate?.(35); } catch { /* vibração não disponível */ }
}

function erroMicrofone(erro) {
  voiceStarting = false;
  if (escutaLigada) transicionarEscuta("desligada", "falha_inicial");
  void descartarGrafoCaptura(true);
  pararCamera("escuta");
  liberarWakeLock();
  botaoFalar.setAttribute("aria-pressed", "false");
  botaoEscuta.setAttribute("aria-pressed", "false");
  definirEstadoVoz(mensagemDePermissao(erro), true);
  atualizarBotoesVoz();
}

async function bloquearTela() {
  if (!mantendoTelaAtiva() || wakeLockPending || wakeLock) return;
  if (!navigator.wakeLock?.request) {
    avisoWakeLock = true;
    if (vigiaLigado) {
      definirEstadoVigia("Tela pode apagar, vigia limitado", true);
      void falarPausandoEscuta("Tela pode apagar, vigia limitado").catch(() => {});
    } else {
      definirEstadoVoz("Escuta ligada. Não há Wake Lock; mantenha o Safari aberto.", true);
    }
    agendarNovaTentativaWakeLock();
    return;
  }
  wakeLockPending = true;
  try {
    const novoLock = await navigator.wakeLock.request("screen");
    if (!mantendoTelaAtiva()) {
      await novoLock.release();
      return;
    }
    wakeLock = novoLock;
    avisoWakeLock = false;
    if (vigiaLigado && estadoVigia.textContent.startsWith("Tela pode apagar")) {
      definirEstadoVigia("Vigia ligado");
    }
    if (estadoVoz.textContent.startsWith("Escuta ligada.")) definirEstadoVoz("Escuta ligada");
    wakeLock.addEventListener("release", () => {
      if (wakeLock === novoLock) wakeLock = null;
      if (mantendoTelaAtiva() && document.visibilityState === "visible") {
        avisoWakeLock = true;
        if (vigiaLigado) {
          definirEstadoVigia("Tela pode apagar, vigia limitado", true);
          void falarPausandoEscuta("Tela pode apagar, vigia limitado").catch(() => {});
        } else {
          definirEstadoVoz("Escuta ligada. A proteção da tela foi perdida; tentando reativar.", true);
        }
        agendarNovaTentativaWakeLock();
      }
    }, { once: true });
  } catch {
    avisoWakeLock = true;
    if (vigiaLigado) {
      definirEstadoVigia("Tela pode apagar, vigia limitado", true);
      void falarPausandoEscuta("Tela pode apagar, vigia limitado").catch(() => {});
    } else {
      definirEstadoVoz("Escuta ligada. Não consegui manter a tela ativa; mantenha o Safari aberto.", true);
    }
    agendarNovaTentativaWakeLock();
  } finally {
    wakeLockPending = false;
  }
}

function agendarNovaTentativaWakeLock() {
  if (wakeRetryTimer || !mantendoTelaAtiva()) return;
  wakeRetryTimer = window.setTimeout(() => {
    wakeRetryTimer = null;
    if (mantendoTelaAtiva() && document.visibilityState === "visible" && !wakeLock) void bloquearTela();
  }, 5000);
}

function liberarWakeLock() {
  if (mantendoTelaAtiva()) return;
  if (wakeRetryTimer) window.clearTimeout(wakeRetryTimer);
  wakeRetryTimer = null;
  const atual = wakeLock;
  wakeLock = null;
  if (atual) void atual.release().catch(() => {});
}

async function ligarEscuta() {
  if (escutaLigada || voiceStarting || voiceRequestInFlight || ocupado) return;
  voiceStarting = true;
  transicionarEscuta("preparando", "toque_usuario");
  const sessao = geracaoEscuta;
  proximaAtivacao = true;
  encerrarJanelaComando();
  atualizarBotoesVoz();
  definirEstadoVoz("Preparando microfone...");
  try {
    prepararContextoAudio();
    const falaDeDesbloqueio = falar("Escuta ligada.");
    void bloquearTela();
    await iniciarCaptura("wake", false);
    if (!escutaLigada || sessao !== geracaoEscuta) return;
    definirGateMicrofone(false, "fala_inicial");
    transicionarEscuta("falando", "fala_inicial");
    await falaDeDesbloqueio;
    if (!escutaLigada || sessao !== geracaoEscuta) return;
    await retomarContextoAudio("inicio_escuta");
    modoCaptura = "wake";
    if (document.visibilityState === "visible") definirGateMicrofone(true, "inicio_escuta");
    transicionarEscuta("ouvindo", "inicio_concluido");
    definirEstadoVoz(estadoEscutaLigada(), avisoWakeLock);
    void ligarCamera("escuta");
  } catch (erro) {
    erroMicrofone(erro);
    await falar(mensagemDePermissao(erro), true);
  } finally {
    voiceStarting = false;
    atualizarBotoesVoz();
  }
}

function desligarEscuta() {
  transicionarEscuta("desligada", "toque_usuario");
  proximaAtivacao = true;
  encerrarJanelaComando();
  liberarWakeLock();
  void descartarGrafoCaptura(true);
  pararCamera("escuta");
  reiniciarDetector();
  definirEstadoVoz("Escuta desligada");
  atualizarBotoesVoz();
}

async function iniciarFalar() {
  if (voiceStarting || voiceRequestInFlight || ocupado) return;
  if (modoCaptura === "manual") {
    await encerrarFalar(false);
    return;
  }
  if (escutaLigada && modoCaptura === "wake") {
    transicionarEscuta("desligada", "falar_manual");
    proximaAtivacao = true;
    encerrarJanelaComando();
    liberarWakeLock();
    pararCamera("escuta");
    reiniciarDetector();
    modoCaptura = "manual";
    manualFrames = [];
    manualSamples = 0;
    manualTimer = window.setTimeout(() => void encerrarFalar(true), MANUAL_MAX_SECONDS * 1000);
    vibrar();
    definirEstadoVoz("Gravando");
    atualizarBotoesVoz();
    return;
  }
  voiceStarting = true;
  atualizarBotoesVoz();
  definirEstadoVoz("Preparando microfone...");
  manualFrames = [];
  manualSamples = 0;
  try {
    await iniciarCaptura("manual");
    manualTimer = window.setTimeout(() => void encerrarFalar(true), MANUAL_MAX_SECONDS * 1000);
    vibrar();
    definirEstadoVoz("Gravando");
  } catch (erro) {
    erroMicrofone(erro);
  } finally {
    voiceStarting = false;
    atualizarBotoesVoz();
  }
}

async function encerrarFalar(automatico) {
  if (modoCaptura !== "manual" || voiceRequestInFlight) return;
  if (manualTimer) window.clearTimeout(manualTimer);
  manualTimer = null;
  const blocos = manualFrames;
  const taxa = contextoAudio?.sampleRate || TARGET_SAMPLE_RATE;
  manualFrames = [];
  manualSamples = 0;
  pararCaptura();
  if (!escutaLigada) await descartarGrafoCaptura(true);
  else transicionarEscuta("ouvindo", "gravacao_manual_concluida");
  vibrar();
  if (!blocos.length) {
    definirEstadoVoz("Não captei áudio. Toque em Falar e tente novamente.", true);
    atualizarBotoesVoz();
    return;
  }
  if (automatico) definirEstadoVoz("Pensando...");
  await enviarAudio(criarWav(blocos, taxa), false);
}

async function falarPausandoEscuta(texto, comBipe = false) {
  await pausarFalarRetomar(texto, comBipe);
}

botaoFalar.addEventListener("click", () => void iniciarFalar());
botaoEscuta.addEventListener("click", () => {
  if (escutaLigada) desligarEscuta();
  else void ligarEscuta();
});

botaoCamera.addEventListener("click", () => {
  if (cameraUsos.has("manual")) pararCamera("manual");
  else void ligarCamera("manual");
});

botaoVigia.addEventListener("click", () => {
  if (vigiaLigado) desligarVigia();
  else void ligarVigia();
});

document.addEventListener("visibilitychange", () => {
  if (document.visibilityState !== "visible") {
    cameraUsos.delete("manual");
    if (vigiaLigado) {
      vigiaOculto = true;
      definirEstadoVigia("Vigia pausado: tela oculta");
    }
    pararCamera(null, true, true);
    if (escutaLigada) { definirGateMicrofone(false, "pagina_oculta"); console.info("escuta_visibilidade", "oculta"); }
    return;
  }
  if (vigiaLigado && vigiaOculto) {
    vigiaOculto = false;
    definirEstadoVigia("Retomando Vigia...");
    void restaurarUsosCamera().then((recuperada) => {
      if (!vigiaLigado) return;
      if (!recuperada) {
        desligarVigiaComMotivo("camera_parou");
        return;
      }
      vigiaRecuperouCamera = false;
      vigiaTick = Date.now();
      definirEstadoVigia("Vigia ligado");
    }).catch(() => desligarVigiaComMotivo("camera_parou"));
  } else if (!fluxoCamera && cameraUsos.size) {
    void restaurarUsosCamera();
  }
  if (!mantendoTelaAtiva()) return;
  if (!wakeLock) {
    avisoWakeLock = true;
    if (vigiaLigado) {
      definirEstadoVigia("Tela pode apagar, vigia limitado", true);
      void falarPausandoEscuta("Tela pode apagar, vigia limitado").catch(() => {});
    } else {
      definirEstadoVoz("Escuta ligada. Tentando reativar a proteção da tela.", true);
    }
    void bloquearTela();
  }
  if (!escutaLigada) return;
  console.info("escuta_visibilidade", "visivel");
  const faixa = captura?.fluxo.getAudioTracks()[0];
  if (!faixa || faixa.readyState !== "live" || faixa.muted) {
    void recuperarMicrofone("retorno_pagina");
    return;
  }
  void retomarContextoAudio("pagina_visivel").then(() => {
    if (escutaLigada && !voiceRequestInFlight) {
      if (estadoEscuta === "falando" && window.speechSynthesis?.speaking) return;
      modoCaptura = "wake";
      const alvo = proximaAtivacao ? "ouvindo" : "janela_pedido";
      if (estadoEscuta === "falando") transicionarEscuta(alvo, "fala_terminou_oculta");
      else if (estadoEscuta !== "janela_pedido") transicionarEscuta("ouvindo", "pagina_visivel");
      definirGateMicrofone(true, "pagina_visivel");
    }
  });
});

botaoMais.addEventListener("click", alternarPainelMais);
botaoFecharMais.addEventListener("click", () => fecharPainelMais());
botaoDigitar.addEventListener("click", alternarDigitar);
document.addEventListener("keydown", (evento) => {
  if (evento.key !== "Escape") return;
  if (!painelMais.hidden) {
    evento.preventDefault();
    fecharPainelMais();
  } else if (!formMensagem.hidden) {
    evento.preventDefault();
    formMensagem.hidden = true;
    botaoDigitar.setAttribute("aria-expanded", "false");
    botaoDigitar.lastChild.textContent = "Digitar";
    botaoDigitar.focus();
  }
});
areaHistorico.addEventListener("scroll", () => {
  const noFim = areaHistorico.scrollHeight - areaHistorico.scrollTop - areaHistorico.clientHeight < 48;
  botaoIrFim.hidden = noFim || listaMensagens.children.length === 0;
});
botaoIrFim.addEventListener("click", () => {
  areaHistorico.focus();
  areaHistorico.scrollTo({ top: areaHistorico.scrollHeight, behavior: window.matchMedia("(prefers-reduced-motion: reduce)").matches ? "auto" : "smooth" });
  botaoIrFim.hidden = true;
});
atualizarAlturaVisivel();
window.addEventListener("resize", atualizarAlturaVisivel);
window.visualViewport?.addEventListener("resize", atualizarAlturaVisivel);
window.visualViewport?.addEventListener("scroll", atualizarAlturaVisivel);

atualizarBotoesVoz();

function limparConversa() {
  listaMensagens.replaceChildren();
  estadoVazio.hidden = false;
  fotoAtual = null;
  botaoObjetos.disabled = true;
  campoPergunta.value = "";
  campoMensagem.value = "";
}

async function executarTarefa(tarefa) {
  if (!token || ocupado) return;
  fecharErro();
  tarefaParaTentar = tarefa;
  desativarAcoes(true);
  definirEstado("Enviando...", "loading");
  try {
    const resultado = await tarefa.executar(() => definirEstado("Pensando...", "loading"));
    desativarAcoes(false);
    tarefaParaTentar = null;
    if (tarefa.limpar) {
      limparConversa();
      const confirmacao = typeof resultado.mensagem === "string" ? resultado.mensagem : "Conversa reiniciada.";
      definirEstado(confirmacao, "success");
      void falarPausandoEscuta(confirmacao);
    } else {
      const resposta = tarefa.extrair(resultado);
      if (typeof resposta !== "string" || !resposta.trim()) {
        throw new Error("A IRIS não devolveu uma resposta. Tente novamente.");
      }
      definirEstado("Resposta recebida.", "success");
      adicionarMensagem("assistant", resposta.trim());
      void falarPausandoEscuta(resposta.trim());
    }
  } catch (erro) {
    desativarAcoes(false);
    if (erro && erro.status === 401) {
      token = "";
      try { window.localStorage.removeItem(TOKEN_STORAGE_KEY); } catch { /* storage indisponível */ }
      pedirToken("Token inválido ou expirado. Cole um token válido para continuar.");
      return;
    }
    tarefaParaTentar = tarefa;
    mostrarErro(erro instanceof Error ? erro.message : "Não consegui concluir. Tente novamente.");
  }
}

function postarMensagem(texto) {
  const tarefa = {
    executar: (aoTerminarEnvio) => requisitar("mensagem", JSON.stringify({ texto }), aoTerminarEnvio),
    extrair: (resultado) => resultado.resposta,
  };
  adicionarMensagem("user", texto);
  executarTarefa(tarefa);
}

function criarFormularioFoto(blob, pergunta) {
  const dados = new FormData();
  dados.append("foto", blob, "foto.jpg");
  if (pergunta) dados.append("pergunta", pergunta);
  return dados;
}

function enviarParaVer(blob, pergunta) {
  adicionarMensagem("user", pergunta ? `Foto: ${pergunta}` : "Foto enviada para descrição.");
  executarTarefa({
    executar: (aoTerminarEnvio) => requisitar("ver", criarFormularioFoto(blob, pergunta), aoTerminarEnvio),
    extrair: (resultado) => resultado.descricao,
  });
}

function reduzirFoto(arquivo) {
  return new Promise((resolve, reject) => {
    const url = URL.createObjectURL(arquivo);
    const imagem = new Image();
    imagem.onload = () => {
      const maiorLado = Math.max(imagem.naturalWidth, imagem.naturalHeight);
      const escala = Math.min(1, 1600 / maiorLado);
      const largura = Math.max(1, Math.round(imagem.naturalWidth * escala));
      const altura = Math.max(1, Math.round(imagem.naturalHeight * escala));
      const canvas = document.createElement("canvas");
      canvas.width = largura;
      canvas.height = altura;
      const contexto = canvas.getContext("2d", { alpha: false });
      if (!contexto) {
        URL.revokeObjectURL(url);
        reject(new Error("Não consegui preparar esta foto. Tente outra imagem."));
        return;
      }
      contexto.fillStyle = "#FFFFFF";
      contexto.fillRect(0, 0, largura, altura);
      contexto.drawImage(imagem, 0, 0, largura, altura);
      canvas.toBlob((blob) => {
        URL.revokeObjectURL(url);
        if (blob) resolve(blob);
        else reject(new Error("Não consegui preparar esta foto. Tente outra imagem."));
      }, "image/jpeg", 0.86);
    };
    imagem.onerror = () => {
      URL.revokeObjectURL(url);
      reject(new Error("Não consegui abrir esta foto. Escolha outra imagem."));
    };
    imagem.src = url;
  });
}

formToken.addEventListener("submit", (evento) => {
  evento.preventDefault();
  const novoToken = tokenInput.value.trim();
  if (!novoToken) {
    erroToken.textContent = "Cole o token para conectar.";
    tokenInput.setAttribute("aria-invalid", "true");
    tokenInput.focus();
    return;
  }
  try {
    window.localStorage.setItem(TOKEN_STORAGE_KEY, novoToken);
  } catch {
    erroToken.textContent = "Não consegui salvar o token neste navegador.";
    tokenInput.setAttribute("aria-invalid", "true");
    return;
  }
  token = novoToken;
  erroToken.textContent = "";
  tokenInput.setAttribute("aria-invalid", "false");
  mostrarConversa();
  definirEstado("Conectada. Você pode enviar uma mensagem ou tirar uma foto.", "success");
});

tokenInput.addEventListener("input", () => {
  tokenInput.setAttribute("aria-invalid", "false");
  erroToken.textContent = "";
});

botaoTrocarToken.addEventListener("click", () => pedirToken("Cole o novo token de acesso."));

formMensagem.addEventListener("submit", (evento) => {
  evento.preventDefault();
  const texto = campoMensagem.value.trim();
  if (!texto || ocupado) return;
  campoMensagem.value = "";
  campoMensagem.blur();
  postarMensagem(texto);
});

campoMensagem.addEventListener("keydown", (evento) => {
  if (evento.key === "Enter" && !evento.shiftKey && !evento.isComposing) {
    evento.preventDefault();
    formMensagem.requestSubmit();
  }
});

campoFoto.addEventListener("change", async () => {
  const arquivo = campoFoto.files && campoFoto.files[0];
  campoFoto.value = "";
  if (!arquivo || ocupado) return;
  fecharErro();
  desativarAcoes(true);
  definirEstado("Preparando foto...", "loading");
  try {
    fotoAtual = await reduzirFoto(arquivo);
    desativarAcoes(false);
    botaoObjetos.disabled = false;
    enviarParaVer(fotoAtual, campoPergunta.value.trim());
  } catch (erro) {
    desativarAcoes(false);
    definirEstado("");
    mostrarErro(erro instanceof Error ? erro.message : "Não consegui preparar esta foto.");
  }
});

botaoObjetos.addEventListener("click", () => {
  if (!fotoAtual || ocupado) return;
  adicionarMensagem("user", "Liste os objetos da última foto.");
  executarTarefa({
    executar: (aoTerminarEnvio) => requisitar("objetos", criarFormularioFoto(fotoAtual, ""), aoTerminarEnvio),
    extrair: (resultado) => resultado.objetos,
  });
});

botaoNova.addEventListener("click", () => {
  executarTarefa({
    executar: (aoTerminarEnvio) => requisitar("novo", null, aoTerminarEnvio),
    limpar: true,
  });
});

botaoTentar.addEventListener("click", () => {
  if (tarefaParaTentar) executarTarefa(tarefaParaTentar);
});

botaoPararFala.addEventListener("click", () => {
  if ("speechSynthesis" in window) window.speechSynthesis.cancel();
  definirEstado("Fala interrompida.", "success");
});

botaoSilenciar.addEventListener("click", () => {
  falaSilenciada = !falaSilenciada;
  botaoSilenciar.setAttribute("aria-pressed", String(falaSilenciada));
  botaoSilenciar.lastChild.textContent = falaSilenciada ? "Ativar fala" : "Silenciar";
  if (falaSilenciada && "speechSynthesis" in window) window.speechSynthesis.cancel();
  definirEstado(falaSilenciada ? "Fala silenciada." : "Fala ativada.", "success");
});

if (token) mostrarConversa();
else pedirToken();
