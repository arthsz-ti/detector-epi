import os
import tempfile
import unittest
from datetime import datetime, timedelta

from sqlalchemy import create_engine
from sqlalchemy.exc import OperationalError

import historico
from historico import Historico

try:
    import tkinter as tk
    tk.Tk().destroy()
except Exception:  # sem tkinter ou sem tela
    tk = None


class Base(unittest.TestCase):
    """Usa um arquivo novo por teste, ou o banco de BANCO_DE_TESTE, que é APAGADO."""

    def setUp(self):
        pasta = tempfile.TemporaryDirectory()
        self.addCleanup(pasta.cleanup)
        url = os.environ.get("BANCO_DE_TESTE")
        if url:
            motor = create_engine(historico._endereco(url))
            historico._tabelas.drop_all(motor)
            motor.dispose()
        self.h = Historico(url or f"sqlite:///{pasta.name}/teste.db")
        self.addCleanup(self.h.fechar)

    def encher(self):
        self.h.registrar("Soldador", [])
        self.h.registrar("Soldador", ["Luvas", "Capacete"])
        self.h.registrar("Eletricista", ["Capacete"])
        self.h.registrar("Eletricista", [], datetime.now() - timedelta(days=20))


class HistoricoTest(Base):
    def test_vazio(self):
        dados = self.h.consultar()
        self.assertEqual((dados["totais"]["total"], dados["lista"], dados["faltas"], dados["paginas"]), (0, [], [], 1))

    def test_totais_filtros_e_o_que_mais_falta(self):
        self.encher()
        dados = self.h.consultar()
        self.assertEqual(dados["totais"], {"liberado": 1, "bloqueado": 2, "total": 3})
        self.assertEqual(dados["faltas"], [("Capacete", 2), ("Luvas", 1)])
        self.assertEqual([c["faltando"] for c in dados["lista"]], [["Capacete"], ["Capacete", "Luvas"], []])
        self.assertEqual(self.h.consultar("tudo")["totais"]["total"], 4)
        self.assertEqual(self.h.consultar("hoje")["totais"]["total"], 3)
        self.assertEqual(self.h.consultar(cargo="Soldador")["faltas"], [("Capacete", 1), ("Luvas", 1)])
        bloqueadas = self.h.consultar(situacao="bloqueado")
        self.assertEqual((len(bloqueadas["lista"]), bloqueadas["totais"]["total"]), (2, 3))

    def test_paginas(self):
        for _ in range(historico.POR_PAGINA + 1):
            self.h.registrar("Soldador", [])
        self.assertEqual(len(self.h.consultar(pagina=2)["lista"]), 1)
        self.assertEqual(self.h.consultar(pagina=99)["pagina"], 2)

    def test_texto_estranho_e_so_texto(self):
        self.h.registrar("x'); DROP TABLE falta; --", ["Luvas"])
        self.assertEqual(self.h.consultar(cargo="x'); DROP TABLE falta; --")["faltas"], [("Luvas", 1)])


@unittest.skipUnless(tk, "precisa de tela")
class TelaTest(Base):
    def setUp(self):
        super().setUp()
        self.raiz = tk.Tk()
        self.addCleanup(self.raiz.destroy)

    def abrir(self):
        from tela_historico import TelaHistorico
        return TelaHistorico(self.raiz, self.h, ["Soldador", "Eletricista"])

    def test_mostra_e_filtra(self):
        self.encher()
        tela = self.abrir()
        self.assertEqual(tela.numeros["bloqueado"]["text"], 2)
        self.assertIn("67%", tela.rotulo_bloqueadas["text"])
        self.assertEqual(len(tela.lista.get_children()), 3)
        tela.combos["Situação"].current(2)
        tela.mostrar()
        self.assertEqual(len(tela.lista.get_children()), 2)
        self.assertEqual(tela.lista.item(tela.lista.get_children()[1])["values"][3], "Capacete, Luvas")

    def test_banco_fora_do_ar_avisa(self):
        tela = self.abrir()

        def cair(*_):
            raise OperationalError("select", {}, Exception("fora"))

        self.h.consultar = cair
        tela.mostrar()
        self.assertIn("não respondeu", tela.aviso["text"])


if __name__ == "__main__":
    unittest.main()
