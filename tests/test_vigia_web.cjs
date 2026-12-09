const { test } = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');

function criarAmbiente() {
  const saidasConsole = [];
  const temporizadores = new Map();
  let proximoTemporizador = 1;
  let agora = 1000;
  class Relogio extends Date { static now() { return agora; } }
  class Elemento {
    constructor() {
      this.hidden = false; this.disabled = false; this.value = ''; this.textContent = '';
      this.lastChild = { textContent: '' }; this.className = ''; this.attributes = {};
      this.handlers = {}; this.focusCount = 0; this.classList = { toggle() {} };
      this.style = { setProperty() {} }; this.scrollHeight = 100; this.clientHeight = 100;
      this.scrollTop = 0; this.files = [];
    }
    addEventListener(nome, callback) { (this.handlers[nome] ||= []).push(callback); }
    dispatch(nome, evento = {}) { for (const callback of this.handlers[nome] || []) callback(evento); }
    setAttribute(nome, valor) { this.attributes[nome] = String(valor); }
    removeEventListener() {}
    focus() { this.focusCount++; }
    append() {}
    replaceChildren() {}
    scrollTo() {}
    querySelector() { return new Elemento(); }
  }
  const elementos = new Map();
  const documentHandlers = {};
  const document = {
    visibilityState: 'visible', activeElement: null,
    documentElement: { style: { setProperty() {} } },
    body: new Elemento(),
    querySelector(seletor) { if (!elementos.has(seletor)) elementos.set(seletor, new Elemento()); return elementos.get(seletor); },
    createElement() { return new Elemento(); },
    createElementNS() { return new Elemento(); },
    createTextNode(text) { const n = new Elemento(); n.textContent = text; return n; },
    addEventListener(nome, callback) { (documentHandlers[nome] ||= []).push(callback); },
    dispatch(nome) { for (const callback of documentHandlers[nome] || []) callback(); },
  };
  const browserTimers = {
    setTimeout(callback, ms) { const id = proximoTemporizador++; temporizadores.set(id, { callback, ms }); return id; },
    clearTimeout(id) { temporizadores.delete(id); },
    setInterval(callback, ms) { const id = proximoTemporizador++; temporizadores.set(id, { callback, ms, interval: true }); return id; },
    clearInterval(id) { temporizadores.delete(id); },
  };
  const window = {
    location: { href: 'https://iris.test/' },
    scrollY: 0, scrollTo() {},
    localStorage: { getItem: () => 'token-de-teste', setItem() {}, removeItem() {} },
    visualViewport: { height: 640, addEventListener() {} },
    addEventListener() {},
    speechSynthesis: { speaking: false, cancel() {}, speak() {} },
    matchMedia: () => ({ matches: true }),
    ...browserTimers,
  };
  const navigator = { mediaDevices: {}, wakeLock: null };
  const contexto = {
    window, document, navigator, URL, Date: Relogio, console: { info: (...args) => saidasConsole.push(args), warn() {}, error() {} },
    __setClock: (valor) => { agora = valor; },
    requestAnimationFrame: (callback) => callback(), ...browserTimers,
  };
  vm.createContext(contexto);
  const fonte = fs.readFileSync('web/app.js', 'utf8') + `\n;globalThis.__teste = {
    botoes: { escuta: botaoEscuta, falar: botaoFalar, vigia: botaoVigia, digitar: botaoDigitar },
    criarMaquinaEscuta, atrasoReaberturaMicrofone,
    dispararVisibilidade: () => document.dispatch('visibilitychange'),
    estado: () => ({ ligado: vigiaLigado, oculto: vigiaOculto, falhas: vigiaFailures, retry: vigiaRetryAt, emAndamento: vigiaInFlight, voiceRequest: voiceRequestInFlight, cameraUsos: [...cameraUsos], estado: estadoVigia.textContent }),
    iniciar: () => ligarVigia(), parar: (motivo) => desligarVigiaComMotivo(motivo), falha: (motivo) => registrarFalhaVigia(motivo),
    restaurar: (fn) => { restaurarUsosCamera = fn; }, bloquear: (fn) => { bloquearTela = fn; }, falar: (fn) => { pausarFalarRetomar = fn; }, camera: (fn) => { ligarCamera = fn; },
    comandos: (escuta, falar, vigia) => { ligarEscuta = escuta; iniciarFalar = falar; ligarVigia = vigia; },
    agora: (valor) => { __setClock(valor); },
    setState: ({ ligado = false, starting = false, oculto = false, usos = [] } = {}) => {
      vigiaLigado = ligado; vigiaStarting = starting; vigiaOculto = oculto; cameraUsos.clear(); usos.forEach((uso) => cameraUsos.add(uso)); atualizarBotoesVoz();
    },
    abrirDigitar: () => alternarDigitar(), campoMensagem,
    emAndamento: (valor) => { vigiaInFlight = valor; }, esperar: () => aguardarAnaliseVigia(),
  };`;
  vm.runInContext(fonte, contexto, { filename: 'web/app.js' });
  return { api: contexto.__teste, elementos, saidasConsole, temporizadores, document };
}

test('retentativas 4/8/16 e desligamento com código sem conteúdo de modelo no log', async () => {
  const { api, saidasConsole } = criarAmbiente();
  const falas = [];
  api.falar(async (texto) => { falas.push(texto); });
  api.bloquear(async () => {});
  // O adaptador de câmera roda no mesmo contexto VM.
  api.camera(async (uso) => { api.setState({ ligado: false, starting: true, usos: [uso] }); return true; });
  await api.iniciar();
  api.agora(1000); api.falha('timeout');
  assert.equal(api.estado().retry, 5000);
  api.agora(5000); api.falha('timeout');
  assert.equal(api.estado().retry, 13000);
  api.agora(13000); api.falha('timeout');
  assert.equal(api.estado().retry, 29000);
  api.agora(29000); api.falha('timeout');
  assert.equal(api.estado().ligado, false);
  assert.equal(api.estado().estado, 'Vigia desligado: Tempo de resposta esgotado');
  assert.equal(falas.filter((texto) => texto === 'Vigia com falhas').length, 1);
  assert.deepEqual(saidasConsole, [['timeout']]);
});

test('pausa enquanto a página está oculta e retoma ao voltar', async () => {
  const { api, document } = criarAmbiente();
  api.restaurar(async () => true);
  api.bloquear(async () => {});
  api.falar(async () => {});
  api.setState({ ligado: true, usos: ['escuta', 'vigia'] });
  document.visibilityState = 'hidden';
  api.dispararVisibilidade();
  assert.equal(api.estado().ligado, true);
  assert.equal(api.estado().oculto, true);
  assert.deepEqual(Array.from(api.estado().cameraUsos), ['escuta', 'vigia']);
  document.visibilityState = 'visible';
  api.dispararVisibilidade();
  await new Promise((resolver) => setImmediate(resolver));
  assert.equal(api.estado().ligado, true);
  assert.equal(api.estado().oculto, false);
  assert.equal(api.estado().estado, 'Vigia ligado');
});

test('comandos continuam disponíveis após desligamento', () => {
  const { api } = criarAmbiente();
  api.setState({ ligado: true, usos: ['vigia'] });
  api.parar('cota');
  assert.equal(api.estado().estado, 'Vigia desligado: Cota do Gemini esgotada');
  for (const nome of ['escuta', 'falar', 'vigia', 'digitar']) assert.equal(api.botoes[nome].disabled, false);
  let acionados = 0;
  api.comandos(() => { acionados++; }, () => { acionados++; }, () => { acionados++; });
  api.botoes.escuta.dispatch('click');
  api.botoes.falar.dispatch('click');
  api.botoes.vigia.dispatch('click');
  api.botoes.digitar.dispatch('click');
  assert.equal(acionados, 3);
  assert.equal(api.campoMensagem.focusCount, 1);
});

test('timeout de uma análise presa libera a espera dos comandos de voz', async () => {
  const { api, temporizadores } = criarAmbiente();
  api.setState({ ligado: true, usos: ['vigia'] });
  api.falar(async () => {});
  api.emAndamento(true);
  const espera = api.esperar();
  const [id, timer] = [...temporizadores.entries()].find(([, item]) => item.ms === 20000);
  assert.ok(timer);
  timer.callback();
  await espera;
  assert.equal(api.estado().emAndamento, false);
  assert.equal(api.estado().falhas, 1);
});


test('máquina da Escuta rejeita transições duplicadas e eventos fora de ordem', () => {
  const { api } = criarAmbiente();
  const maquina = api.criarMaquinaEscuta();
  assert.equal(maquina.transicionar('ouvindo'), false);
  assert.equal(maquina.transicionar('preparando'), true);
  assert.equal(maquina.transicionar('ouvindo'), true);
  assert.equal(maquina.transicionar('falando'), true);
  assert.equal(maquina.transicionar('gravando_trecho'), false);
  assert.equal(maquina.estado(), 'falando');
  assert.equal(maquina.transicionar('ouvindo'), true);
  assert.equal(maquina.transicionar('ouvindo'), false);
});

test('reabertura do microfone respeita intervalo mínimo de cinco segundos', () => {
  const { api } = criarAmbiente();
  assert.equal(api.atrasoReaberturaMicrofone(10000, 6000), 1000);
  assert.equal(api.atrasoReaberturaMicrofone(11000, 6000), 0);
  assert.equal(api.atrasoReaberturaMicrofone(10000, 10000), 5000);
});


test('gate do worklet descarta áudio pausado e recomeça bloco ao abrir', () => {
  const codigo = fs.readFileSync('web/voice-worklet.js', 'utf8');
  const enviados = [];
  let Processador;
  class AudioWorkletProcessorFalso {
    constructor() { this.port = { postMessage: (dados) => enviados.push(dados) }; }
  }
  const ambiente = {
    AudioWorkletProcessor: AudioWorkletProcessorFalso, sampleRate: 16000,
    registerProcessor: (_nome, classe) => { Processador = classe; },
  };
  vm.runInNewContext(codigo, ambiente);
  const processador = new Processador();
  const entrada = [new Float32Array(320).fill(0.5)];
  const saida = [new Float32Array(320)];
  processador.process([entrada], [saida]);
  assert.equal(enviados.length, 0);
  processador.port.onmessage({ data: { type: 'gate', open: true } });
  processador.process([entrada], [saida]);
  assert.equal(enviados.length, 1);
  processador.port.onmessage({ data: { type: 'gate', open: false } });
  processador.process([entrada], [saida]);
  assert.equal(enviados.length, 1);
});
