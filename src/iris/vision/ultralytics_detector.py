import os
from collections import defaultdict
from pathlib import Path

import numpy as np

from iris.vision.detector_objetos import DetectorObjetos

NOMES_COCO = (
    ("pessoa", "pessoas"), ("bicicleta", "bicicletas"), ("carro", "carros"),
    ("motocicleta", "motocicletas"), ("avião", "aviões"), ("ônibus", "ônibus"),
    ("trem", "trens"), ("caminhão", "caminhões"), ("barco", "barcos"),
    ("semáforo", "semáforos"), ("hidrante", "hidrantes"), ("placa de pare", "placas de pare"),
    ("parquímetro", "parquímetros"), ("banco", "bancos"), ("pássaro", "pássaros"),
    ("gato", "gatos"), ("cachorro", "cachorros"), ("cavalo", "cavalos"),
    ("ovelha", "ovelhas"), ("vaca", "vacas"), ("elefante", "elefantes"),
    ("urso", "ursos"), ("zebra", "zebras"), ("girafa", "girafas"),
    ("mochila", "mochilas"), ("guarda-chuva", "guarda-chuvas"), ("bolsa", "bolsas"),
    ("gravata", "gravatas"), ("mala", "malas"), ("frisbee", "frisbees"),
    ("esqui", "esquis"), ("snowboard", "snowboards"), ("bola", "bolas"),
    ("pipa", "pipas"), ("taco de beisebol", "tacos de beisebol"),
    ("luva de beisebol", "luvas de beisebol"), ("skate", "skates"),
    ("prancha de surfe", "pranchas de surfe"), ("raquete de tênis", "raquetes de tênis"),
    ("garrafa", "garrafas"), ("taça", "taças"), ("xícara", "xícaras"),
    ("garfo", "garfos"), ("faca", "facas"), ("colher", "colheres"),
    ("tigela", "tigelas"), ("banana", "bananas"), ("maçã", "maçãs"),
    ("sanduíche", "sanduíches"), ("laranja", "laranjas"), ("brócolis", "brócolis"),
    ("cenoura", "cenouras"), ("cachorro-quente", "cachorros-quentes"),
    ("pizza", "pizzas"), ("rosquinha", "rosquinhas"), ("bolo", "bolos"),
    ("cadeira", "cadeiras"), ("sofá", "sofás"), ("planta", "plantas"),
    ("cama", "camas"), ("mesa de jantar", "mesas de jantar"),
    ("vaso sanitário", "vasos sanitários"), ("televisor", "televisores"),
    ("notebook", "notebooks"), ("mouse", "mouses"),
    ("controle remoto", "controles remotos"), ("teclado", "teclados"),
    ("celular", "celulares"), ("micro-ondas", "micro-ondas"),
    ("forno", "fornos"), ("torradeira", "torradeiras"), ("pia", "pias"),
    ("geladeira", "geladeiras"), ("livro", "livros"), ("relógio", "relógios"),
    ("vaso", "vasos"), ("tesoura", "tesouras"),
    ("urso de pelúcia", "ursos de pelúcia"),
    ("secador de cabelo", "secadores de cabelo"),
    ("escova de dentes", "escovas de dentes"),
)


def formatar_deteccoes(deteccoes: list[tuple[int, float, float]], largura: int, confianca: float) -> str:
    """Formata (classe, confiança, centro-x) em uma frase curta em português."""
    agrupadas: dict[int, list[str]] = defaultdict(list)
    for classe, certeza, centro_x in deteccoes:
        if certeza < confianca or not 0 <= classe < len(NOMES_COCO):
            continue
        posicao = "à esquerda" if centro_x < largura / 3 else "no centro" if centro_x < 2 * largura / 3 else "à direita"
        agrupadas[classe].append(posicao)

    if not agrupadas:
        return "Não reconheci objetos nesta imagem."

    partes = []
    for classe, posicoes in agrupadas.items():
        singular, plural = NOMES_COCO[classe]
        nome = singular if len(posicoes) == 1 else plural
        unicas = list(dict.fromkeys(posicoes))
        local = unicas[0] if len(unicas) == 1 else ", ".join(unicas[:-1]) + " e " + unicas[-1]
        partes.append(f"{len(posicoes)} {nome}, {local}")
    return "; ".join(partes) + "."


class UltralyticsDetectorObjetos(DetectorObjetos):
    def __init__(self, caminho_modelo: Path | None = None, confianca: float = 0.45) -> None:
        raiz = Path(__file__).resolve().parents[3]
        self._caminho_modelo = caminho_modelo or raiz / "data" / "models" / "yolo26n.pt"
        self._confianca = confianca
        self._modelo = None

    @property
    def carregado(self) -> bool:
        return self._modelo is not None

    def _criar_modelo(self):
        from ultralytics import YOLO, settings

        settings.update({"sync": False})
        return YOLO(str(self._caminho_modelo), task="detect")

    def _carregar(self) -> None:
        if self._modelo is not None:
            return
        self._caminho_modelo.parent.mkdir(parents=True, exist_ok=True)
        os.environ["YOLO_AUTOINSTALL"] = "false"
        try:
            self._modelo = self._criar_modelo()
        except Exception as erro:
            raise RuntimeError(
                "Não consegui carregar o modelo YOLO26 nano. Confira se ultralytics e PyTorch estão instalados "
                "e se há conexão para baixar o modelo; tente novamente."
            ) from erro

    def detectar(self, imagem: np.ndarray) -> str:
        self._carregar()
        try:
            resultados = self._modelo.predict(imagem, device="cpu", conf=self._confianca, verbose=False)
            deteccoes = []
            for caixa in resultados[0].boxes:
                classe = int(caixa.cls.item())
                certeza = float(caixa.conf.item())
                esquerda, _, direita, _ = caixa.xyxy[0].tolist()
                deteccoes.append((classe, certeza, (esquerda + direita) / 2))
            return formatar_deteccoes(deteccoes, imagem.shape[1], self._confianca)
        except Exception as erro:
            raise RuntimeError("Não consegui analisar esta imagem localmente. Tente novamente.") from erro
