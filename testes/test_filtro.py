import unittest

from filtro import JANELA_FRAMES, Confirmador, Passagem, iou, nms_por_classe, situacao

CAPACETE, LUVAS = 0, 2


class SobreposicaoTest(unittest.TestCase):
    def test_iou(self):
        self.assertEqual(iou((0, 0, 10, 10), (0, 0, 10, 10)), 1)
        self.assertEqual(iou((0, 0, 10, 10), (20, 20, 30, 30)), 0)
        self.assertAlmostEqual(iou((0, 0, 10, 10), (5, 0, 15, 10)), 1 / 3)

    def test_caixa_repetida_fica_so_a_melhor(self):
        dets = [(CAPACETE, .7, 0, 0, 10, 10), (CAPACETE, .9, 1, 0, 11, 10)]
        self.assertEqual(nms_por_classe(dets), [dets[1]])

    def test_nao_junta_epis_diferentes_nem_caixas_distantes(self):
        dets = [(CAPACETE, .9, 0, 0, 10, 10), (LUVAS, .8, 0, 0, 10, 10), (LUVAS, .7, 50, 50, 60, 60)]
        self.assertCountEqual(nms_por_classe(dets), dets)


class ConfirmadorTest(unittest.TestCase):
    def setUp(self):
        self.agora = 100.0

    def passar(self, c, quadros, conf, obrigatorios=(CAPACETE,), fps=10):
        for _ in range(quadros):
            self.agora += 1 / fps
            saida = c.atualizar(self.agora, conf, obrigatorios)
        return saida

    def test_um_quadro_nao_confirma(self):
        self.assertEqual(self.passar(Confirmador(5), 1, {CAPACETE: .9}), ({}, {CAPACETE}))

    def test_confirma_no_minimo_de_quadros(self):
        self.assertEqual(self.passar(Confirmador(5), 3, {CAPACETE: .9}), ({CAPACETE: .9}, set()))

    def test_luva_exige_mais_quadros(self):
        c = Confirmador(5)
        self.assertEqual(self.passar(c, 6, {LUVAS: .8}, (LUVAS,)), ({}, {LUVAS}))
        self.assertEqual(self.passar(c, 1, {LUVAS: .8}, (LUVAS,)), ({LUVAS: .8}, set()))

    def test_falha_curta_nao_derruba_e_saida_derruba(self):
        c = Confirmador(5)
        self.passar(c, 5, {CAPACETE: .9})
        self.assertIn(CAPACETE, self.passar(c, 3, {})[0])
        self.assertEqual(self.passar(c, JANELA_FRAMES, {}), ({}, set()))
        self.assertEqual(c.conf_suave[CAPACETE], 0)

    def test_computador_lento_nao_passa_a_liberacao_para_a_proxima_pessoa(self):
        c = Confirmador(5)
        self.assertIn(CAPACETE, self.passar(c, 6, {CAPACETE: .9}, fps=2)[0])
        self.assertEqual(self.passar(c, 3, {}, fps=2), ({}, set()))
        self.assertEqual(self.passar(c, 1, {CAPACETE: .9}, fps=2), ({}, {CAPACETE}))

    def test_menos_de_um_quadro_por_segundo_ainda_confirma(self):
        self.assertIn(CAPACETE, self.passar(Confirmador(5), 3, {CAPACETE: .9}, fps=.8)[0])


class SituacaoTest(unittest.TestCase):
    def test_so_libera_com_tudo_confirmado(self):
        self.assertEqual(situacao([0, 1], {0: .9, 1: .8}, set()), "liberado")
        self.assertEqual(situacao([0, 1], {0: .9}, {1}), "aguardando")
        self.assertEqual(situacao([0, 1], {0: .9}, set()), "bloqueado")
        self.assertEqual(situacao([0, 1], {}, {1}), "bloqueado")


class PassagemTest(unittest.TestCase):
    def passar(self, p, inicio, quadros, vistos, confirmados=()):
        """10 quadros por segundo. Devolve as decisões que saíram."""
        saidas = [p.atualizar(inicio + i / 10, vistos, confirmados) for i in range(quadros)]
        return [s for s in saidas if s is not None]

    def test_uma_decisao_por_pessoa(self):
        p = Passagem([CAPACETE, LUVAS])
        self.assertEqual(self.passar(p, 0, 30, {CAPACETE}, {CAPACETE}), [])
        self.assertEqual(self.passar(p, 3, 100, {}, {}), [{LUVAS}])
        self.assertEqual(self.passar(p, 20, 30, {CAPACETE, LUVAS}, {CAPACETE, LUVAS}), [])
        self.assertEqual(self.passar(p, 23, 100, {}, {}), [set()])

    def test_vale_o_melhor_momento(self):
        p = Passagem([CAPACETE, LUVAS])
        self.passar(p, 0, 10, {CAPACETE}, {CAPACETE})
        self.passar(p, 1, 10, {CAPACETE, LUVAS}, {CAPACETE, LUVAS})
        self.passar(p, 2, 10, {LUVAS}, {LUVAS})
        self.assertEqual(p.encerrar(), set())

    def test_sumico_curto_nao_vira_outra_pessoa(self):
        p = Passagem([CAPACETE])
        self.passar(p, 0, 10, {CAPACETE})
        self.assertEqual(self.passar(p, 1, 15, {}), [])
        self.passar(p, 2.5, 10, {CAPACETE}, {CAPACETE})
        self.assertEqual(self.passar(p, 3.5, 50, {}), [set()])

    def test_deteccao_solta_e_camera_vazia_nao_registram(self):
        p = Passagem([CAPACETE])
        self.assertEqual(self.passar(p, 0, 100, {}), [])
        self.passar(p, 10, 2, {LUVAS})
        self.assertEqual(self.passar(p, 11, 50, {}), [])
        self.assertIsNone(p.encerrar())

    def test_registro_manual_nao_repete(self):
        p = Passagem([CAPACETE])
        self.assertEqual(p.registrar_agora({}), {CAPACETE})  # ninguém com EPI na câmera
        self.passar(p, 0, 10, {CAPACETE}, {CAPACETE})
        self.assertEqual(p.registrar_agora({CAPACETE}), set())
        self.assertEqual(self.passar(p, 1, 50, {}), [])
        self.passar(p, 10, 10, {CAPACETE}, {CAPACETE})
        self.assertEqual(p.encerrar(), set())


if __name__ == "__main__":
    unittest.main()
