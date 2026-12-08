class IrisAudioCapture extends AudioWorkletProcessor {
  constructor() {
    super();
    this.tamanhoBloco = Math.max(128, Math.round(sampleRate * 0.02));
    this.bloco = new Float32Array(this.tamanhoBloco);
    this.preenchido = 0;
  }

  process(entradas, saidas) {
    const canal = entradas[0] && entradas[0][0];
    if (canal) {
      let origem = 0;
      while (origem < canal.length) {
        const copiar = Math.min(this.tamanhoBloco - this.preenchido, canal.length - origem);
        this.bloco.set(canal.subarray(origem, origem + copiar), this.preenchido);
        this.preenchido += copiar;
        origem += copiar;
        if (this.preenchido === this.tamanhoBloco) {
          const enviado = this.bloco;
          this.port.postMessage(enviado, [enviado.buffer]);
          this.bloco = new Float32Array(this.tamanhoBloco);
          this.preenchido = 0;
        }
      }
    }

    for (const saida of saidas) {
      for (const canalSaida of saida) canalSaida.fill(0);
    }
    return true;
  }
}

registerProcessor("iris-audio-capture", IrisAudioCapture);
