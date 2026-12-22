import unittest

from filtro import JANELA_FRAMES, Confirmador, iou, nms_por_classe, situacao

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
    def passar(self, c, quadros, conf, obrigatorios=(CAPACETE,)):
        for _ in range(quadros):
            saida = c.atualizar(conf, obrigatorios)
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


class SituacaoTest(unittest.TestCase):
    def test_so_libera_com_tudo_confirmado(self):
        self.assertEqual(situacao([0, 1], {0: .9, 1: .8}, set()), "liberado")
        self.assertEqual(situacao([0, 1], {0: .9}, {1}), "aguardando")
        self.assertEqual(situacao([0, 1], {0: .9}, set()), "bloqueado")
        self.assertEqual(situacao([0, 1], {}, {1}), "bloqueado")


if __name__ == "__main__":
    unittest.main()
