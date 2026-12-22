"""Janela do histórico: filtros, totais, lista e os EPIs que mais faltam."""

import tkinter as tk
from tkinter import ttk

from sqlalchemy.exc import SQLAlchemyError

from cores import APOIO, AZUL, AZUL_ESC, BORDA, FUNDO, MARINHO, TEXTO, VERDE, VERMELHO
from historico import BLOQUEADO, LIBERADO, PERIODOS

SITUACOES = {"": "Todas", LIBERADO: "Liberado", BLOQUEADO: "Bloqueado"}
FONTE = "Consolas"


def botao(pai, texto, comando):
    return tk.Button(pai, text=texto, command=comando, bg="#ffffff", fg=AZUL_ESC, font=(FONTE, 10),
                     padx=12, pady=4, relief="flat", cursor="hand2", activebackground=BORDA,
                     disabledforeground=BORDA)


class TelaHistorico(tk.Toplevel):
    def __init__(self, pai, historico, cargos):
        super().__init__(pai)
        self.historico = historico
        self.pagina = 1
        self.combos = {}
        self.title("Histórico de conferências")
        self.geometry("980x640")
        self.minsize(820, 480)
        self.configure(bg=FUNDO)
        self.bind("<Escape>", lambda _e: self.destroy())

        topo = tk.Frame(self, bg=MARINHO)
        topo.pack(fill="x")
        tk.Label(topo, text="HISTÓRICO", font=(FONTE, 16, "bold"), bg=MARINHO, fg="#ffffff").pack(
            side="left", padx=20, pady=14)

        linha = tk.Frame(self, bg=FUNDO)
        linha.pack(fill="x", padx=20, pady=(14, 10))
        self.periodo = self._filtro(linha, "Período", PERIODOS, "7")
        self.cargo = self._filtro(linha, "Cargo", {"": "Todos", **{c: c for c in cargos}}, "")
        self.situacao = self._filtro(linha, "Situação", SITUACOES, "")

        self.totais = tk.Frame(self, bg=FUNDO)
        self.totais.pack(fill="x", padx=20)
        self.numeros = {}
        for chave, nome, cor in (("total", "conferências", TEXTO), (LIBERADO, "liberadas", VERDE),
                                 (BLOQUEADO, "bloqueadas", VERMELHO)):
            cartao = tk.Frame(self.totais, bg="#ffffff", highlightbackground=BORDA, highlightthickness=1)
            cartao.pack(side="left", fill="x", expand=True, padx=(0, 10 if chave != BLOQUEADO else 0))
            self.numeros[chave] = tk.Label(cartao, font=(FONTE, 24, "bold"), bg="#ffffff", fg=cor)
            self.numeros[chave].pack(anchor="w", padx=14, pady=(8, 0))
            rotulo = tk.Label(cartao, text=nome, font=(FONTE, 10), bg="#ffffff", fg=APOIO)
            rotulo.pack(anchor="w", padx=14, pady=(0, 8))
            if chave == BLOQUEADO:
                self.rotulo_bloqueadas = rotulo

        rodape = tk.Frame(self, bg=FUNDO)
        rodape.pack(side="bottom", fill="x", padx=20, pady=(6, 14))
        self.novas = botao(rodape, "Mais novas", lambda: self.mostrar(self.pagina - 1))
        self.novas.pack(side="left")
        self.antigas = botao(rodape, "Mais antigas", lambda: self.mostrar(self.pagina + 1))
        self.antigas.pack(side="left", padx=8)
        self.aviso = tk.Label(rodape, font=(FONTE, 10), bg=FUNDO, fg=APOIO)
        self.aviso.pack(side="left", padx=8)
        botao(rodape, "Atualizar", lambda: self.mostrar(self.pagina)).pack(side="right")

        corpo = tk.Frame(self, bg=FUNDO)
        corpo.pack(fill="both", expand=True, padx=20, pady=(10, 0))
        lado = tk.Frame(corpo, bg="#ffffff", width=250)
        lado.pack(side="right", fill="y", padx=(10, 0))
        lado.pack_propagate(False)
        tk.Label(lado, text="O que mais falta", font=(FONTE, 11, "bold"), bg="#ffffff", fg=TEXTO).pack(
            anchor="w", padx=14, pady=(12, 6))
        self.faltas = tk.Frame(lado, bg="#ffffff")
        self.faltas.pack(fill="x", padx=14)

        estilo = ttk.Style(self)
        estilo.configure("H.Treeview", font=(FONTE, 10), rowheight=26, background="#ffffff",
                         fieldbackground="#ffffff", foreground=TEXTO, borderwidth=0)
        estilo.configure("H.Treeview.Heading", font=(FONTE, 10), background=FUNDO, foreground=APOIO, relief="flat")
        estilo.map("H.Treeview", background=[("selected", AZUL)], foreground=[("selected", "#ffffff")])
        rolagem = ttk.Scrollbar(corpo)
        rolagem.pack(side="right", fill="y")
        self.lista = ttk.Treeview(corpo, columns=("data", "cargo", "situacao", "faltou"), show="headings",
                                  style="H.Treeview", yscrollcommand=rolagem.set)
        rolagem.configure(command=self.lista.yview)
        for coluna, nome, largura in (("data", "Data", 110), ("cargo", "Cargo", 150),
                                      ("situacao", "Situação", 100), ("faltou", "Faltou", 230)):
            self.lista.heading(coluna, text=nome, anchor="w")
            self.lista.column(coluna, width=largura, anchor="w", stretch=coluna == "faltou")
        self.lista.tag_configure(BLOQUEADO, foreground=VERMELHO)
        self.lista.tag_configure(LIBERADO, foreground=VERDE)
        self.lista.pack(side="left", fill="both", expand=True)
        self.mostrar()

    def _filtro(self, pai, nome, opcoes, inicial):
        """Devolve uma função que diz qual valor está escolhido."""
        quadro = tk.Frame(pai, bg=FUNDO)
        quadro.pack(side="left", padx=(0, 12))
        tk.Label(quadro, text=nome, font=(FONTE, 9), bg=FUNDO, fg=APOIO).pack(anchor="w")
        combo = ttk.Combobox(quadro, values=list(opcoes.values()), state="readonly", font=(FONTE, 10),
                             width=20, style="EPI.TCombobox")
        valores = list(opcoes)
        combo.current(valores.index(inicial))
        combo.bind("<<ComboboxSelected>>", lambda _e: self.mostrar())
        combo.pack()
        self.combos[nome] = combo
        return lambda: valores[combo.current()]

    def mostrar(self, pagina=1):
        try:
            dados = self.historico.consultar(self.periodo(), self.cargo(), self.situacao(), pagina)
        except SQLAlchemyError as erro:
            print(f"[ERRO] Histórico: {erro}")
            self.aviso.configure(text="O banco não respondeu. Tente Atualizar.", fg=VERMELHO)
            return
        self.pagina = dados["pagina"]
        totais = dados["totais"]
        for chave, numero in self.numeros.items():
            numero.configure(text=totais[chave])
        parte = f" ({totais[BLOQUEADO] / totais['total']:.0%})" if totais["total"] else ""
        self.rotulo_bloqueadas.configure(text="bloqueadas" + parte)

        self.lista.delete(*self.lista.get_children())
        for c in dados["lista"]:
            data = f"{c['momento'][8:10]}/{c['momento'][5:7]} {c['momento'][11:16]}"
            self.lista.insert("", "end", tags=(c["situacao"],), values=(
                data, c["cargo"], SITUACOES[c["situacao"]], ", ".join(c["faltando"])))
        self.novas.configure(state="normal" if self.pagina > 1 else "disabled")
        self.antigas.configure(state="normal" if self.pagina < dados["paginas"] else "disabled")
        self.aviso.configure(fg=APOIO, text=f"Página {self.pagina} de {dados['paginas']}" if dados["lista"]
                             else "Nenhuma conferência com esses filtros.")

        for antigo in self.faltas.winfo_children():
            antigo.destroy()
        if not dados["faltas"]:
            tk.Label(self.faltas, text="Nada faltou no período.", font=(FONTE, 10), bg="#ffffff", fg=APOIO).pack(
                anchor="w")
        for epi, quantos in dados["faltas"]:
            nome = tk.Frame(self.faltas, bg="#ffffff")
            nome.pack(fill="x", pady=(6, 2))
            tk.Label(nome, text=epi, font=(FONTE, 10), bg="#ffffff", fg=TEXTO).pack(side="left")
            tk.Label(nome, text=quantos, font=(FONTE, 10, "bold"), bg="#ffffff", fg=TEXTO).pack(side="right")
            barra = tk.Frame(self.faltas, bg="#E2E8F0", height=6)
            barra.pack(fill="x")
            tk.Frame(barra, bg=VERMELHO).place(relwidth=quantos / dados["faltas"][0][1], relheight=1)
