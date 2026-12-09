# IRIS

Inteligência artificial assistiva, multimodal, contextual e evolutiva.
Inteligência que percebe, compreende e auxilia.

Visão completa do projeto em [docs/visao.md](docs/visao.md).

## Status

| Fase | Descrição | Situação |
|------|-----------|----------|
| 1 | Fundação | Concluída |
| 2 | Assistente conversacional (texto, voz, memória) | Concluída |
| 3 | Percepção visual | Em andamento (imagens de arquivo; câmera ao vivo pendente) |
| 4 | Percepção auditiva | Planejada |
| 5 | Inteligência multimodal | Planejada |
| 6 | Proatividade | Planejada |
| 7 | Dispositivos vestíveis | Planejada |
| 8 | Produto e expansão | Planejada |

## O que já funciona

- Conversa por texto no terminal, com histórico da sessão.
- Resposta falada (texto para fala local, voz em português).
- Entrada por voz: Enter vazio grava alguns segundos e transcreve.
- Memória permanente local, controlada pelo usuário.
- Descrição de imagens com três níveis de detalhe (geral, detalhado e pergunta direta),
  pensada para ser curta, específica e honesta sobre incertezas.
- Robustez: tentativas automáticas, modelo reserva, limite de tempo por requisição
  e mensagens de erro curtas, também faladas.

## Como rodar (Windows, PowerShell)

```powershell
git clone https://github.com/shigusta/IRIS.git
cd IRIS
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
pip install -e .
Copy-Item .env.example .env
```

Edite o `.env` e preencha `GEMINI_API_KEY` com uma chave de https://aistudio.google.com.

```powershell
python -m iris.main
```

## Configuração (.env)

| Variável | Para que serve | Padrão |
|----------|----------------|--------|
| `GEMINI_API_KEY` | Chave da API do Gemini | (obrigatória) |
| `IRIS_MODELO` | Modelo principal | `gemini-3.5-flash-lite` |
| `IRIS_MODELO_RESERVA` | Modelo usado se o principal estiver ocupado, sem cota ou lento | `gemini-3.5-flash` |
| `IRIS_TIMEOUT_SEGUNDOS` | Tempo máximo de espera por resposta, antes de passar ao reserva | `15` |
| `IRIS_VOZ` | Liga ou desliga a resposta falada | `true` |
| `IRIS_VOZ_VELOCIDADE` | Velocidade da fala | `180` |
| `IRIS_OUVIR_SEGUNDOS` | Duração da gravação ao falar | `5` |
| `IRIS_NIVEL_MINIMO` | Volume mínimo para considerar que houve fala | `100` |
| `IRIS_DEBUG` | Modo de depuração | `false` |

Os nomes de modelo mudam com frequência. Para ver os disponíveis na sua chave:

```powershell
python scripts\listar_modelos.py
python scripts\testar_modelos.py modelo1 modelo2
```

## Comandos no terminal

| Comando | O que faz |
|---------|-----------|
| Enter vazio | Ouve pelo microfone |
| `/ver "<foto>" [pergunta]` | Descreve uma imagem. Sem pergunta: resumo curto. Com "detalhe" ou "descreva": descrição rica. Com outra pergunta: resposta direta |
| `/lembrar <texto>` | Guarda uma memória permanente |
| `/memorias` | Lista as memórias |
| `/esquecer <n>` ou `/esquecer tudo` | Apaga memórias |
| `/novo` | Reinicia a conversa (mantém as memórias) |
| `/mudo` | Liga ou desliga a voz |
| `sair` | Encerra |

## Testes

```powershell
python -m pytest
```

Os testes não usam internet nem gastam cota da API.

## Arquitetura

```
src/iris/
  core/        modelo de IA (contrato + Gemini), personalidade, tentativas, reserva, erros
  voice/       fala, microfone e transcrição
  vision/      carregamento de imagens e descrição (contrato + Gemini)
  memory/      memória permanente em SQLite
  interface/   interface de terminal
  audio/       (Fase 4)
  context/     (Fase 5)
  tools/       (futuro)
```

O núcleo é independente da interface e dos modelos: cada capacidade fica atrás de
um contrato, o que permite trocar o provedor ou o dispositivo sem refazer o sistema.

A IRIS é um sistema montado sobre modelos existentes. Nenhum modelo é treinado aqui:
a "memória" é texto guardado localmente e enviado como contexto.

## Limitações conhecidas

- Só roda no terminal do PC. A plataforma de uso real (smartphone) ainda não existe.
- Visão apenas por imagens de arquivo. Câmera ao vivo ainda não foi implementada.
- A gravação por voz tem duração fixa.
- O plano gratuito do Gemini tem cota diária baixa por modelo e instabilidade ocasional.

## Privacidade

- Chaves ficam no `.env`, que não vai para o Git.
- Memórias ficam em `data/iris.db`, local e ignorado pelo Git.
- A IRIS só guarda o que o usuário manda guardar.
- Com o Gemini, as mensagens, as memórias, as imagens e o áudio enviado para
  transcrição são processados pelo Google. No plano gratuito, o provedor pode usar
  esse conteúdo para melhorar seus produtos. Não envie dados sensíveis.
- A IRIS não identifica pessoas pelo rosto.
- A IRIS não substitui bengala, cão-guia, profissionais ou serviços de emergência.

## Deploy em contêiner

O contêiner usa Python 3.13, PyTorch CPU e um único worker. Como a conversa, o
lock e o limite de tentativas ficam em memória, não aumente o número de workers
nem de réplicas. `/saude` responde durante o aquecimento; as rotas com modelos
retornam 503 até Whisper e YOLO estarem prontos.

```sh
docker build --build-arg IRIS_WHISPER_MODELO=base -t iris:local .
docker run -p 8000:8000 -v iris-data:/data \
  -e IRIS_API_TOKEN="$IRIS_API_TOKEN" -e GEMINI_API_KEY="$GEMINI_API_KEY" iris:local
```

Configure `PORT`, `IRIS_HOST`, `IRIS_API_TOKEN`, `GEMINI_API_KEY`,
`IRIS_DATA_DIR=/data`, `IRIS_MODEL_DIR=/app/modelos`,
`IRIS_WHISPER_MODELO=base` e `IRIS_CONFIAR_PROXY=0|1` no serviço. Ative a
confiança em `X-Real-IP` somente atrás do proxy confiável da plataforma. O build
embute os modelos Whisper e YOLO26n em `/app/modelos`; se trocar o Whisper,
reconstrua a imagem com o mesmo valor no argumento de build e na variável de
ambiente. O volume `/data` guarda somente o banco `iris.db`.

Na Railway, crie o volume no painel e use como caminho de montagem o mesmo valor
de `IRIS_DATA_DIR` (por padrão, `/data`). Configure `RAILWAY_RUN_UID=0` para o
entrypoint iniciar como root, criar o diretório de dados se necessário, ajustar
somente a propriedade desse diretório para `10001:10001` e iniciar a API como
UID/GID `10001`. Se o processo já iniciar sem root, o entrypoint apenas executa
a API. A aplicação falha com mensagem clara se não conseguir gravar no volume.
O Dockerfile não recebe nem grava chaves durante o build; defina os segredos
apenas como variáveis do serviço.
