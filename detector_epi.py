"""
Detector de EPI (Equipamento de Proteção Individual) pela webcam.

Uso:
  python detector_epi.py
  python detector_epi.py --cargo Laboratorio
  python detector_epi.py --camera 1
  python detector_epi.py --cargo Soldador --video gravacao.mp4
  python detector_epi.py --fullscreen --som
"""

import cv2
import time
import argparse
import tkinter as tk
import threading
import sys
import os
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from tkinter import messagebox, ttk

from cores import (AMBAR, APOIO, AZUL, AZUL_ESC, BORDA, FUNDO, MARINHO, TEXTO,
                   VERDE, VERMELHO)
from filtro import Confirmador, Passagem, nms_por_classe, situacao

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))

# ─── Som de alerta ─────────────────────────────────────────────────────────────

INTERVALO_BEEP = 4.0
INTERVALO_OK   = 8.0

def _tocar_beep(tipo):
    try:
        if sys.platform == "win32":
            import winsound
            if tipo == "alerta":
                winsound.Beep(440, 250)
                time.sleep(0.08)
                winsound.Beep(370, 350)
            else:
                winsound.Beep(880, 120)
                time.sleep(0.05)
                winsound.Beep(1109, 180)
        else:
            import subprocess
            if tipo == "alerta":
                subprocess.run(["beep", "-f", "440", "-l", "250",
                                "-n", "-f", "370", "-l", "350"],
                               capture_output=True, timeout=2)
            else:
                subprocess.run(["beep", "-f", "880", "-l", "120",
                                "-n", "-f", "1109", "-l", "180"],
                               capture_output=True, timeout=2)
    except Exception:
        pass

def tocar(tipo):
    # Em outra thread: o som não pode travar o vídeo.
    threading.Thread(target=_tocar_beep, args=(tipo,), daemon=True).start()

# ─── Configurações ─────────────────────────────────────────────────────────────

MODELO       = os.path.join(SCRIPT_DIR, "modelo", "epi.pt")
CAMERA_INDEX = 0
LARGURA_CAM  = 1280
ALTURA_CAM   = 720

CLASS_NAMES = ["capacete", "colete", "luvas", "mascara", "oculos"]

CONFIANCA_POR_CLASSE = {
    0: 0.60,
    1: 0.60,
    2: 0.40, # Luvas
    3: 0.55,
    4: 0.70, # Oculos Prot
}

NOME_EPI = {
    0: "Capacete",
    1: "Colete",
    2: "Luvas",
    3: "Mascara",
    4: "Oculos Prot.",
}

# O OpenCV não escreve acento na imagem; o histórico escreve.
NOME_NO_HISTORICO = {**NOME_EPI, 3: "Máscara", 4: "Óculos"}

LUVA_AREA_MINIMA_PCT = 0.010

EPIS_COM_AREA_MINIMA = {2}

EPIS_POR_CARGO = {
    "Laboratorio":      [2, 4],
    "Eletricista":      [0, 1, 4],
    "Producao":         [0, 1, 2],
    "Producao Quimica": [2, 3, 4],
    "Soldador":         [0, 2, 4],
}

# ─── Cores ─────────────────────────────────────────────────────────────────────
def bgr(cor):
    """'#RRGGBB' para a ordem azul, verde, vermelho que o OpenCV usa."""
    return tuple(int(cor[i:i + 2], 16) for i in (5, 3, 1))

COR_AZUL       = bgr(AZUL)
COR_MARINHO    = bgr(MARINHO)
COR_OK         = bgr(VERDE)
COR_ALERTA     = bgr(VERMELHO)
COR_AGUARDANDO = bgr(AMBAR)
COR_FRACO      = bgr("#94A3B8")
COR_FUNDO      = bgr("#F8FAFC")
COR_BORDA      = bgr(BORDA)
COR_BRANCO     = (255, 255, 255)
COR_TEXTO      = bgr(TEXTO)
COR_APOIO      = bgr(APOIO)

# ─── Funções de desenho ─────────────────────────────────────────────────────────

def texto(img, txt, x, y, escala, cor, negrito=False):
    cv2.putText(img, txt, (x, y), cv2.FONT_HERSHEY_SIMPLEX,
                escala, cor, 2 if negrito else 1, cv2.LINE_AA)

def desenhar_caixa(img, x1, y1, x2, y2, label, cor, conf=1.0):
    r = 8
    esp = max(1, int(conf * 3))
    cv2.line(img, (x1+r, y1), (x2-r, y1), cor, esp)
    cv2.line(img, (x1+r, y2), (x2-r, y2), cor, esp)
    cv2.line(img, (x1, y1+r), (x1, y2-r), cor, esp)
    cv2.line(img, (x2, y1+r), (x2, y2-r), cor, esp)
    cv2.ellipse(img, (x1+r, y1+r), (r, r), 180, 0, 90, cor, esp)
    cv2.ellipse(img, (x2-r, y1+r), (r, r), 270, 0, 90, cor, esp)
    cv2.ellipse(img, (x1+r, y2-r), (r, r),  90, 0, 90, cor, esp)
    cv2.ellipse(img, (x2-r, y2-r), (r, r),   0, 0, 90, cor, esp)
    (tw, th), _ = cv2.getTextSize(label, cv2.FONT_HERSHEY_SIMPLEX, 0.50, 1)
    cv2.rectangle(img, (x1, y1-th-10), (x1+tw+10, y1), cor, -1)
    cv2.putText(img, label, (x1+5, y1-4),
                cv2.FONT_HERSHEY_SIMPLEX, 0.50, COR_FUNDO, 1, cv2.LINE_AA)

def desenhar_botao_voltar(img):
    h, w = img.shape[:2]
    x1, y1, x2, y2 = 14, h-48, 160, h-14
    overlay = img.copy()
    cv2.rectangle(overlay, (x1, y1), (x2, y2), bgr("#E2E8F0"), -1)
    cv2.addWeighted(overlay, 0.90, img, 0.10, 0, img)
    cv2.rectangle(img, (x1, y1), (x2, y2), COR_BORDA, 1)
    ax = x1 + 14
    ay = (y1 + y2) // 2
    cv2.arrowedLine(img, (ax+20, ay), (ax, ay), COR_TEXTO, 2, tipLength=0.4)
    texto(img, "VOLTAR", ax+28, ay+5, 0.48, COR_TEXTO)
    return (x1, y1, x2, y2)

def desenhar_recado(img, recado):
    """Confirma na tela, ao lado do botão VOLTAR, o que foi para o histórico."""
    h = img.shape[0]
    (tw, _), _ = cv2.getTextSize(recado, cv2.FONT_HERSHEY_SIMPLEX, 0.48, 1)
    cv2.rectangle(img, (174, h-48), (174+tw+24, h-14), COR_MARINHO, -1)
    texto(img, recado, 186, h-26, 0.48, COR_BRANCO)

def ponto_no_botao(x, y, btn):
    return btn[0] <= x <= btn[2] and btn[1] <= y <= btn[3]

def desenhar_painel(img, cargo, epis_obrigatorios, epis_conf, epis_aguardando,
                    fps=0.0, conf_suave=None):
    h, w = img.shape[:2]
    pw = 320

    # ── Fundo do painel: branco sólido com borda fina à esquerda ──────────────
    cv2.rectangle(img, (w-pw, 0), (w, h), COR_BRANCO, -1)
    cv2.line(img, (w-pw, 0), (w-pw, h), COR_BORDA, 1)

    px  = w - pw + 18
    pw2 = w - 14        # limite direito
    bw  = pw2 - px      # largura útil

    # ── Cabeçalho ─────────────────────────────────────────────────────────────
    header_h = 60
    cv2.rectangle(img, (w-pw, 0), (w, header_h), COR_MARINHO, -1)
    cv2.rectangle(img, (px, 18), (px+24, 42), COR_AZUL, -1)
    cv2.line(img, (px+6, 30), (px+10, 35), COR_BRANCO, 2, cv2.LINE_AA)
    cv2.line(img, (px+10, 35), (px+18, 25), COR_BRANCO, 2, cv2.LINE_AA)
    texto(img, "DETECTOR DE EPI", px+36, 36, 0.52, COR_BRANCO)

    y = header_h + 40

    # ── Identificação do cargo ─────────────────────────────────────────────────
    texto(img, "MONITORAMENTO EPI", px, y, 0.44, COR_TEXTO, negrito=False)
    y += 18

    # Cargo em destaque
    cv2.rectangle(img, (px-2, y-2), (pw2, y+16), bgr(FUNDO), -1)
    texto(img, cargo.upper(), px+4, y+12, 0.42, COR_TEXTO, negrito=False)
    ts = datetime.now().strftime("%H:%M")
    tw2 = cv2.getTextSize(ts, cv2.FONT_HERSHEY_SIMPLEX, 0.40, 1)[0][0]
    texto(img, ts, pw2-tw2, y+12, 0.40, COR_APOIO)
    y += 24

    cv2.line(img, (px-4, y), (pw2+4, y), COR_BORDA, 1)
    y += 16

    # ── Lista de EPIs ──────────────────────────────────────────────────────────
    faltando = []
    for idx in epis_obrigatorios:
        conf_real  = epis_conf.get(idx, 0.0)
        conf_disp  = (conf_suave or {}).get(idx, conf_real)
        confirmado = idx in epis_conf
        aguardando = (not confirmado) and (idx in epis_aguardando)
        limiar     = CONFIANCA_POR_CLASSE.get(idx, 0.55)

        if confirmado:
            cor_status = COR_OK
            label_conf = f"{conf_disp:.0%}"
            bg_row     = bgr("#F0FDF4")
        elif aguardando:
            cor_status = COR_AGUARDANDO
            label_conf = "aguard."
            bg_row     = bgr("#FFFBEB")
        else:
            cor_status = COR_ALERTA
            label_conf = "---"
            bg_row     = bgr("#FEF2F2")
            faltando.append(NOME_EPI[idx])

        # Linha de fundo suave
        cv2.rectangle(img, (px-6, y-4), (pw2+4, y+30), bg_row, -1)

        # Indicador lateral colorido (3px à esquerda da linha)
        cv2.rectangle(img, (w-pw+1, y-4), (w-pw+4, y+30), cor_status, -1)

        # Ícone quadrado simples (sem círculo)
        sq = 12
        sy = y + 4
        cv2.rectangle(img, (px, sy), (px+sq, sy+sq), cor_status, -1)
        # Checkmark ou traço
        if confirmado:
            cv2.line(img, (px+2, sy+6), (px+5, sy+10), COR_BRANCO, 2)
            cv2.line(img, (px+5, sy+10), (px+10, sy+3), COR_BRANCO, 2)
        elif aguardando:
            cv2.line(img, (px+3, sy+6), (px+9, sy+6), COR_BRANCO, 2)
        else:
            cv2.line(img, (px+3, sy+3), (px+9, sy+9), COR_BRANCO, 2)
            cv2.line(img, (px+9, sy+3), (px+3, sy+9), COR_BRANCO, 2)

        # Nome do EPI
        texto(img, NOME_EPI[idx], px+sq+8, y+14, 0.43, COR_TEXTO)

        # Confiança à direita
        tw_c = cv2.getTextSize(label_conf, cv2.FONT_HERSHEY_SIMPLEX, 0.38, 1)[0][0]
        texto(img, label_conf, pw2-tw_c, y+14, 0.38, cor_status)

        y += 34

        # Barra de progresso mínima
        cv2.rectangle(img, (px, y-6), (pw2, y-2), bgr("#E2E8F0"), -1)
        fill = int(bw * min(conf_disp, 1.0))
        if fill > 0:
            cv2.rectangle(img, (px, y-6), (px+fill, y-2), cor_status, -1)
        # Marcador de limiar
        lx = px + int(bw * limiar)
        cv2.line(img, (lx, y-9), (lx, y+1), COR_APOIO, 1)
        y += 8

    y += 6
    cv2.line(img, (px-4, y), (pw2+4, y), COR_BORDA, 1)
    y += 18

    # ── Bloco de status (sem borda extravagante) ───────────────────────────────
    status_txt, status_cor, status_bg = {
        "liberado":   ("ACESSO LIBERADO",  COR_OK,         bgr("#DCFCE7")),
        "aguardando": ("CONFERINDO...",    COR_AGUARDANDO, bgr("#FEF3C7")),
        "bloqueado":  ("ACESSO BLOQUEADO", COR_ALERTA,     bgr("#FEE2E2")),
    }[situacao(epis_obrigatorios, epis_conf, epis_aguardando)]

    cv2.rectangle(img, (px-6, y), (pw2+4, y+38), status_bg, -1)
    # barra esquerda grossa como único indicador visual
    cv2.rectangle(img, (px-6, y), (px-2, y+38), status_cor, -1)

    sw = cv2.getTextSize(status_txt, cv2.FONT_HERSHEY_SIMPLEX, 0.52, 2)[0][0]
    sx = (px+4) + (bw - sw) // 2
    texto(img, status_txt, sx, y+26, 0.52, status_cor, negrito=False)
    y += 50

    # ── EPIs faltando (lista compacta) ────────────────────────────────────────
    if faltando:
        texto(img, "Ausentes:", px, y, 0.36, COR_APOIO)
        y += 16
        for nome in faltando:
            cv2.rectangle(img, (px, y-1), (px+4, y+11), COR_ALERTA, -1)
            texto(img, nome, px+10, y+9, 0.38, COR_TEXTO)
            y += 16

    # ── Rodapé ────────────────────────────────────────────────────────────────
    cv2.line(img, (w-pw+1, h-28), (w, h-28), COR_BORDA, 1)
    texto(img, f"{fps:.0f} fps", px, h-10, 0.32, COR_APOIO)
    hint = "R registrar  F tela cheia  Q voltar"
    tw_h = cv2.getTextSize(hint, cv2.FONT_HERSHEY_SIMPLEX, 0.30, 1)[0][0]
    texto(img, hint, pw2-tw_h, h-10, 0.30, COR_APOIO)


# ─── Menu de seleção de cargo ──────────────────────────────────────────────────

AJUDA = """COMO USAR
1. Escolha o cargo e clique em INICIAR.
2. Fique de frente para a câmera, com o corpo e as mãos aparecendo.
3. Espere alguns segundos: cada EPI precisa aparecer em vários quadros
   seguidos para ser confirmado.

O QUE CADA COR QUER DIZER
Verde      EPI confirmado.
Âmbar      EPI visto, esperando mais quadros para confirmar.
Vermelho   EPI obrigatório que não apareceu.
Cinza      EPI que não é exigido para o cargo, ou visto com pouca certeza.

HISTÓRICO
Cada pessoa que passa vira uma linha no HISTÓRICO, gravada 2 segundos depois
que ela sai da câmera. Vale o melhor momento: se todos os EPIs chegaram a
ser confirmados, entra como liberado.
Quem passa sem NENHUM EPI não é percebido, porque o programa procura EPIs e
não pessoas. Nesse caso, aperte R para registrar na hora.

TECLAS
R   registra a situação de agora no histórico
F   liga e desliga a tela cheia
Q   volta para a escolha do cargo

SE NÃO FUNCIONAR
Câmera não abre: feche outros programas que a usam ou rode com --camera 1.
EPI não é visto: melhore a luz, chegue mais perto e evite fundo da mesma cor.
Luva não confirma: mostre a mão mais perto da câmera.

ATENÇÃO
O sistema pode errar. Ele ajuda na conferência, mas não substitui a
verificação feita por uma pessoa. A imagem não é gravada nem enviada. O
histórico guarda só data, cargo, situação e os EPIs que faltaram.
Deixe uma pessoa por vez na frente da câmera: o painel junta os EPIs de
todo mundo que aparece.
"""


def abrir_ajuda(pai):
    janela = tk.Toplevel(pai)
    janela.title("Ajuda")
    janela.configure(bg="#ffffff")
    janela.transient(pai)
    tk.Label(janela, text=AJUDA, justify="left", font=("Consolas", 10),
             bg="#ffffff", fg=TEXTO).pack(padx=24, pady=(20, 8))
    tk.Button(janela, text="  FECHAR  ", command=janela.destroy,
              bg=AZUL, fg="#ffffff", font=("Consolas", 10, "bold"),
              padx=14, pady=6, relief="flat", cursor="hand2",
              activebackground=AZUL_ESC, activeforeground="#ffffff").pack(pady=(0, 20))
    janela.bind("<Escape>", lambda _e: janela.destroy())
    janela.focus_set()
    return janela


def abrir_historico():
    """Banco com problema não impede a conferência: ela só roda sem gravar."""
    try:
        from historico import Historico
        return Historico()
    except Exception as erro:
        print(f"[ERRO] Histórico desligado: {erro}")
        return None


def mostrar_historico(pai, historico):
    if historico is None:
        messagebox.showerror("Histórico", "O banco do histórico não abriu.\nVeja o motivo no terminal.", parent=pai)
        return
    from tela_historico import TelaHistorico
    TelaHistorico(pai, historico, EPIS_POR_CARGO)


def selecionar_cargo(historico=None, aviso=None):
    escolha = {"valor": None}
    root = tk.Tk()
    root.title("Detector de EPI")
    root.geometry("600x400")
    root.resizable(False, False)
    root.configure(bg=FUNDO)

    topo = tk.Frame(root, bg=MARINHO)
    topo.pack(fill="x")
    tk.Label(topo, text="DETECTOR DE EPI",
             font=("Consolas", 20, "bold"), bg=MARINHO, fg="#ffffff").pack(pady=(26, 2))
    tk.Label(topo, text="Equipamentos de Proteção Individual pela câmera",
             font=("Consolas", 9), bg=MARINHO, fg=BORDA).pack(pady=(0, 24))

    tk.Label(root, text="Selecione o cargo do trabalhador:",
             font=("Consolas", 10), bg=FUNDO, fg=TEXTO).pack(pady=(26, 0))

    style = ttk.Style()
    style.theme_use("clam")
    style.configure("EPI.TCombobox",
                    fieldbackground="#ffffff", background=FUNDO,
                    foreground=TEXTO, selectforeground=TEXTO,
                    selectbackground="#ffffff", bordercolor=BORDA,
                    arrowcolor=AZUL)
    style.map("EPI.TCombobox", fieldbackground=[("readonly", "#ffffff")])

    combo = ttk.Combobox(root, values=list(EPIS_POR_CARGO.keys()),
                         state="readonly", font=("Consolas", 11), width=28,
                         style="EPI.TCombobox")
    combo.current(0)
    combo.pack(pady=12)

    def confirmar():
        escolha["valor"] = combo.get()
        root.destroy()

    def sair():
        root.destroy()

    frame_btn = tk.Frame(root, bg=FUNDO)
    frame_btn.pack(pady=16)
    tk.Button(frame_btn, text="  INICIAR  ", command=confirmar,
              bg=AZUL, fg="#ffffff", font=("Consolas", 11, "bold"),
              padx=16, pady=8, relief="flat", cursor="hand2",
              activebackground=AZUL_ESC, activeforeground="#ffffff").pack(side="left", padx=10)
    tk.Button(frame_btn, text=" HISTÓRICO ", command=lambda: mostrar_historico(root, historico),
              bg="#ffffff", fg=AZUL_ESC, font=("Consolas", 10),
              padx=14, pady=8, relief="flat", cursor="hand2",
              activebackground=BORDA).pack(side="left", padx=10)
    tk.Button(frame_btn, text="  AJUDA  ", command=lambda: abrir_ajuda(root),
              bg="#ffffff", fg=AZUL_ESC, font=("Consolas", 10),
              padx=14, pady=8, relief="flat", cursor="hand2",
              activebackground=BORDA).pack(side="left", padx=10)
    tk.Button(frame_btn, text="  SAIR  ", command=sair,
              bg="#E2E8F0", fg=APOIO, font=("Consolas", 10),
              padx=14, pady=8, relief="flat", cursor="hand2",
              activebackground=BORDA).pack(side="left", padx=10)

    tk.Label(root, text="Dica: pressione F para tela cheia  |  Q para voltar ao menu",
             font=("Consolas", 8), bg=FUNDO, fg=APOIO).pack(side="bottom", pady=10)

    if aviso:
        root.after(100, lambda: messagebox.showerror("Detector de EPI", aviso, parent=root))
    root.mainloop()
    return escolha["valor"]


# ─── Loop de detecção ──────────────────────────────────────────────────────────

class FalhaNaDeteccao(Exception):
    """Não deu para começar ou continuar. A mensagem diz à pessoa o que fazer."""


def rodar_deteccao(cargo, camera_idx=CAMERA_INDEX, fullscreen=False, video=None, som=False, historico=None):
    nomes = [NOME_EPI[i] for i in EPIS_POR_CARGO[cargo]]
    print(f"\n[INFO] Cargo: {cargo}  |  EPIs: {', '.join(nomes)}")
    print("[INFO] F = tela cheia/normal  |  R = registrar agora  |  Q = voltar ao menu\n")

    if not os.path.isfile(MODELO):
        raise FalhaNaDeteccao("Falta o modelo treinado em modelo/epi.pt. Veja o README.")

    from ultralytics import YOLO, settings  # demora a carregar: só quando vai usar
    settings.update({"sync": False})  # sem estatística de uso para o fabricante
    model = YOLO(MODELO)
    epis_obrigatorios = EPIS_POR_CARGO[cargo]

    cap = cv2.VideoCapture(video or camera_idx)
    if not video:
        cap.set(cv2.CAP_PROP_FRAME_WIDTH,  LARGURA_CAM)
        cap.set(cv2.CAP_PROP_FRAME_HEIGHT, ALTURA_CAM)

    if not cap.isOpened():
        raise FalhaNaDeteccao(f"Não foi possível abrir o vídeo {video}." if video else
                              "A câmera não abriu. Confira o cabo, feche outros programas que a usam "
                              "ou rode com --camera 1.")

    confirmador = Confirmador(len(CLASS_NAMES))

    passagem = Passagem(epis_obrigatorios)
    # Em outra thread: um banco lento não pode travar o vídeo.
    gravador = ThreadPoolExecutor(max_workers=1)
    recado = {"texto": "", "ate": 0.0}

    def gravar(faltando):
        try:
            historico.registrar(cargo, faltando)
            recado["texto"] = "Registrado: " + ("BLOQUEADO" if faltando else "LIBERADO")
        except Exception as erro:
            print(f"[ERRO] Não gravou no histórico: {erro}")
            recado["texto"] = "Nao gravou no historico"
        recado["ate"] = time.time() + 2.5

    def registrar(falta):
        if falta is not None and historico is not None:
            gravador.submit(gravar, [NOME_NO_HISTORICO[i] for i in sorted(falta)])

    ultimo_log   = 0.0
    voltar       = False
    camera_caiu  = False
    btn_rect     = None
    is_fullscreen = fullscreen
    clicou       = {"flag": False}
    ultimo_beep  = 0.0
    ultimo_ok    = 0.0
    estava_bloqueado = True

    def on_mouse(event, x, y, flags, param):
        if event == cv2.EVENT_LBUTTONDOWN and btn_rect:
            if ponto_no_botao(x, y, btn_rect):
                clicou["flag"] = True

    titulo = f"Detector de EPI  |  {cargo}"
    cv2.namedWindow(titulo, cv2.WINDOW_NORMAL)
    cv2.resizeWindow(titulo, 1280, 720)
    if is_fullscreen:
        cv2.setWindowProperty(titulo, cv2.WND_PROP_FULLSCREEN, cv2.WINDOW_FULLSCREEN)
    cv2.setMouseCallback(titulo, on_mouse)

    t_ant = time.time()
    fps_atual = 0.0

    while True:
        ok, frame = cap.read()
        if not ok:
            camera_caiu = not video
            if video:
                print("[INFO] Fim do video.")
            break

        agora = time.time()
        fps_atual = 0.9 * fps_atual + 0.1 * (1.0 / max(agora - t_ant, 1e-6))
        t_ant = agora

        area_frame = frame.shape[0] * frame.shape[1]
        results = model(frame, stream=True, verbose=False)

        deteccoes_brutas = []
        for r in results:
            for box in r.boxes:
                conf = float(box.conf[0])
                cls  = int(box.cls[0])
                if cls >= len(CLASS_NAMES):
                    continue
                x1, y1, x2, y2 = map(int, box.xyxy[0])
                if cls in EPIS_COM_AREA_MINIMA:
                    if (x2-x1) * (y2-y1) < area_frame * LUVA_AREA_MINIMA_PCT:
                        continue
                deteccoes_brutas.append((cls, conf, x1, y1, x2, y2))

        deteccoes_filtradas = nms_por_classe(deteccoes_brutas, iou_threshold=0.45)

        conf_frame = {}
        for cls, conf, x1, y1, x2, y2 in deteccoes_filtradas:
            limiar = CONFIANCA_POR_CLASSE.get(cls, 0.55)
            if conf >= limiar:
                if cls not in conf_frame or conf > conf_frame[cls]:
                    conf_frame[cls] = conf

        epis_conf, epis_aguardando = confirmador.atualizar(agora, conf_frame, epis_obrigatorios)
        registrar(passagem.atualizar(agora, conf_frame, epis_conf))

        for cls, conf, x1, y1, x2, y2 in deteccoes_filtradas:
            limiar = CONFIANCA_POR_CLASSE.get(cls, 0.55)
            label  = f"{CLASS_NAMES[cls]} {conf:.0%}"
            if conf < limiar:
                cv2.rectangle(frame, (x1, y1), (x2, y2), COR_FRACO, 1)
                texto(frame, f"? {label}", x1+4, y1-6, 0.38, COR_FRACO)
            else:
                if cls in epis_obrigatorios:
                    cor = COR_OK if cls in epis_conf else (
                          COR_AGUARDANDO if cls in epis_aguardando else COR_ALERTA)
                else:
                    cor = COR_APOIO   # neutro para EPIs fora do cargo
                desenhar_caixa(frame, x1, y1, x2, y2, label, cor, conf)

        desenhar_painel(frame, cargo, epis_obrigatorios, epis_conf, epis_aguardando,
                        fps=fps_atual, conf_suave=confirmador.conf_suave)
        btn_rect = desenhar_botao_voltar(frame)
        if agora < recado["ate"]:
            desenhar_recado(frame, recado["texto"])

        bloqueado = situacao(epis_obrigatorios, epis_conf, epis_aguardando) != "liberado"
        if bloqueado:
            if som and agora - ultimo_beep >= INTERVALO_BEEP:
                tocar("alerta")
                ultimo_beep = agora
        else:
            if som and (estava_bloqueado or agora - ultimo_ok >= INTERVALO_OK):
                tocar("ok")
                ultimo_ok = agora
        estava_bloqueado = bloqueado

        if agora - ultimo_log >= 3:
            for idx, c in sorted(epis_conf.items()):
                print(f"  {NOME_EPI[idx]}: {c:.0%}")
            falt = [NOME_EPI[i] for i in epis_obrigatorios if i not in epis_conf]
            print(f"[ALERTA] Faltando: {', '.join(falt)}" if falt
                  else "[OK] Todos os EPIs confirmados.")
            ultimo_log = agora

        cv2.imshow(titulo, frame)

        tecla = cv2.waitKey(1) & 0xFF
        if tecla == ord("q") or clicou["flag"]:
            voltar = True
            break
        elif tecla in (ord("r"), ord("R")):
            registrar(passagem.registrar_agora(epis_conf))
        elif tecla in (ord("f"), ord("F")):
            is_fullscreen = not is_fullscreen
            prop = cv2.WINDOW_FULLSCREEN if is_fullscreen else cv2.WINDOW_NORMAL
            cv2.setWindowProperty(titulo, cv2.WND_PROP_FULLSCREEN, prop)
            if not is_fullscreen:
                cv2.resizeWindow(titulo, 1280, 720)

    registrar(passagem.encerrar())
    gravador.shutdown()  # espera a última gravação
    cap.release()
    cv2.destroyAllWindows()
    if camera_caiu:
        raise FalhaNaDeteccao("A câmera parou de responder. Confira o cabo e clique em INICIAR de novo.")
    return voltar


# ─── Ponto de entrada ──────────────────────────────────────────────────────────

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Detector de EPI pela webcam")
    parser.add_argument("--cargo",      type=str, default=None,
                        choices=list(EPIS_POR_CARGO.keys()))
    parser.add_argument("--camera",     type=int, default=CAMERA_INDEX)
    parser.add_argument("--video",      type=str, default=None,
                        help="usa um arquivo de video no lugar da camera")
    parser.add_argument("--fullscreen", action="store_true")
    parser.add_argument("--som",        action="store_true",
                        help="toca um bipe quando falta EPI e quando libera")
    args = parser.parse_args()
    historico = abrir_historico()

    if args.cargo:
        try:
            rodar_deteccao(args.cargo, camera_idx=args.camera, fullscreen=args.fullscreen,
                           video=args.video, som=args.som, historico=historico)
        except FalhaNaDeteccao as erro:
            sys.exit(f"[ERRO] {erro}")
    else:
        aviso = None
        while True:
            cargo = selecionar_cargo(historico, aviso)
            aviso = None
            if cargo is None:
                print("[INFO] Encerrando.")
                break
            try:
                if not rodar_deteccao(cargo, camera_idx=args.camera,
                                      fullscreen=args.fullscreen,
                                      video=args.video, som=args.som, historico=historico):
                    break
            except FalhaNaDeteccao as erro:
                print(f"[ERRO] {erro}")
                aviso = str(erro)
