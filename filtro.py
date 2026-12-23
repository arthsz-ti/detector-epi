"""Regras que decidem se um EPI está mesmo na imagem.

O modelo erra em quadros isolados. Por isso um EPI só é confirmado depois de
aparecer em vários quadros da janela, e só some depois de sair dela.
Aqui não entra câmera nem tela, para dar para testar sozinho.
"""

from collections import defaultdict, deque

JANELA_FRAMES = 15

# Um EPI que some por mais tempo que isso deixa de valer. A janela conta quadros: em computador
# lento, sozinha, ela manteria a liberação de uma pessoa por vários segundos na próxima.
SEGUNDOS_SEM_VER = 1.0

# Quantos quadros da janela cada EPI precisa ter para ser confirmado.
FRAMES_MINIMOS = {
    0: 3,
    1: 4,
    2: 7,  # luvas: pequenas e fáceis de confundir
    3: 3,
    4: 4,
}

# Em quantos quadros sem o EPI a barra de confiança cai a zero.
FRAMES_DECAIMENTO = {
    0: 10,
    1: 10,
    2: 8,
    3: 10,
    4: 10,
}


def iou(box1, box2):
    """Quanto duas caixas se sobrepõem, de 0 a 1."""
    x1 = max(box1[0], box2[0])
    y1 = max(box1[1], box2[1])
    x2 = min(box1[2], box2[2])
    y2 = min(box1[3], box2[3])
    inter = max(0, x2 - x1) * max(0, y2 - y1)
    if inter == 0:
        return 0.0
    a1 = (box1[2]-box1[0]) * (box1[3]-box1[1])
    a2 = (box2[2]-box2[0]) * (box2[3]-box2[1])
    return inter / (a1 + a2 - inter)


def nms_por_classe(deteccoes, iou_threshold=0.45):
    """Tira caixas repetidas do mesmo EPI, ficando com a de maior confiança.

    Cada detecção é (classe, confiança, x1, y1, x2, y2).
    """
    por_classe = defaultdict(list)
    for det in deteccoes:
        por_classe[det[0]].append(det)
    resultado = []
    for dets in por_classe.values():
        dets = sorted(dets, key=lambda d: d[1], reverse=True)
        while dets:
            melhor = dets.pop(0)
            resultado.append(melhor)
            dets = [d for d in dets if iou(melhor[2:6], d[2:6]) < iou_threshold]
    return resultado


def situacao(obrigatorios, confirmados, aguardando):
    """Só libera com todos os EPIs confirmados. Visto em poucos quadros não basta."""
    if all(i in confirmados for i in obrigatorios):
        return "liberado"
    if all(i in confirmados or i in aguardando for i in obrigatorios):
        return "aguardando"
    return "bloqueado"


class Confirmador:
    """Guarda os últimos quadros e diz quais EPIs estão confirmados."""

    def __init__(self, total_classes):
        self.total = total_classes
        self.historico = [deque(maxlen=JANELA_FRAMES) for _ in range(total_classes)]
        self.melhor_conf = [0.0] * total_classes
        self.sem_deteccao = [0] * total_classes
        self.visto_em = [0.0] * total_classes
        self.conf_suave = {i: 0.0 for i in range(total_classes)}

    def atualizar(self, agora, conf_frame, obrigatorios):
        """agora: segundos. conf_frame: {classe: confiança} do quadro atual.

        Devolve ({classe: confiança} confirmados, {classes} aguardando).
        """
        for idx in range(self.total):
            presente = idx in conf_frame
            seguido = presente and self.sem_deteccao[idx] == 0
            if not seguido and agora - self.visto_em[idx] > SEGUNDOS_SEM_VER:
                self.historico[idx].clear()
            self.historico[idx].append(presente)
            if presente:
                self.melhor_conf[idx] = max(self.melhor_conf[idx], conf_frame[idx])
                self.conf_suave[idx] = self.conf_suave[idx] * 0.6 + conf_frame[idx] * 0.4
                self.sem_deteccao[idx] = 0
                self.visto_em[idx] = agora
                continue
            self.sem_deteccao[idx] += 1
            fator = 1.0 - self.sem_deteccao[idx] / FRAMES_DECAIMENTO.get(idx, 10)
            self.conf_suave[idx] *= max(0.0, fator)
            if not any(self.historico[idx]):
                self.melhor_conf[idx] = 0.0
                self.conf_suave[idx] = 0.0

        confirmados, aguardando = {}, set()
        for idx in obrigatorios:
            positivos = sum(self.historico[idx])
            if positivos >= FRAMES_MINIMOS.get(idx, 2):
                confirmados[idx] = conf_frame.get(idx, self.melhor_conf[idx])
            elif positivos:
                aguardando.add(idx)
        return confirmados, aguardando


class Passagem:
    """Transforma os quadros de uma pessoa em UMA decisão, dada quando ela sai da câmera.

    Uma passagem começa quando qualquer EPI aparece e termina depois de `espera`
    segundos sem ver nenhum. Vale o melhor momento dela: se em algum quadro todos os
    obrigatórios estavam confirmados, nada faltou.
    """

    QUADROS_MINIMOS = 5  # menos que isso é detecção solta, não uma pessoa

    def __init__(self, obrigatorios, espera=2.0):
        self.obrigatorios = set(obrigatorios)
        self.espera = espera
        self._zerar()

    def _zerar(self):
        self.quadros = 0
        self.ultima_vez = None
        self.falta = self.obrigatorios
        self.registrada = False

    def atualizar(self, agora, vistos, confirmados):
        """Devolve o conjunto do que faltou quando a passagem termina; antes disso, None."""
        if vistos:
            self.quadros += 1
            self.ultima_vez = agora
            falta = self.obrigatorios - set(confirmados)
            if len(falta) < len(self.falta):
                self.falta = falta
        elif self.ultima_vez is not None and agora - self.ultima_vez >= self.espera:
            return self.encerrar()
        return None

    def registrar_agora(self, confirmados):
        """Decisão pedida pela pessoa. A passagem em curso não é registrada de novo ao terminar."""
        self.registrada = self.ultima_vez is not None
        return self.obrigatorios - set(confirmados)

    def encerrar(self):
        falta = self.falta if self.quadros >= self.QUADROS_MINIMOS and not self.registrada else None
        self._zerar()
        return falta
