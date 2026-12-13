# coding=utf-8
"""Testes unitários do módulo ``desire_lines.traffic.progresso`` (D1)."""

import math
import unittest

from desire_lines.traffic.progresso import (
    Cancelado,
    Progresso,
    interno,
    notificar,
)


class RelogioFalso:
    """Relógio determinístico para testes de tempo por iteração."""

    def __init__(self, inicial=0.0):
        self.agora = float(inicial)

    def avancar(self, segundos):
        self.agora += float(segundos)

    def __call__(self):
        return self.agora


class ProgressoTest(unittest.TestCase):
    """Testes para ``Cancelado``, ``notificar``, ``interno`` e ``Progresso``."""

    def test_notificar_callable_dois_argumentos(self):
        chamadas = []

        def callback_legado(k, total):
            chamadas.append((k, total))

        notificar(callback_legado, 3, 10)
        notificar(callback_legado, 4, 10, gap=0.025)
        self.assertEqual(chamadas, [(3, 10), (4, 10)])

    def test_notificar_objeto_aceita_gap(self):
        chamadas = []

        class CallbackComGap:
            aceita_gap = True

            def __call__(self, k, total, gap=None):
                chamadas.append((k, total, gap))

        cb = CallbackComGap()
        notificar(cb, 1, 5)
        notificar(cb, 2, 5, gap=1.5e-3)
        self.assertEqual(chamadas, [(1, 5, None), (2, 5, 1.5e-3)])

    def test_notificar_none_e_noop(self):
        self.assertIsNone(notificar(None, 1, 10))
        self.assertIsNone(notificar(None, 1, 10, gap=0.01))
        self.assertIsNone(notificar('nao-chamavel', 1, 10, gap=0.01))

    def test_interno_devolve_none_para_callable_simples_e_none(self):
        self.assertIsNone(interno(None, 'alocação', 1, 5))
        self.assertIsNone(interno(lambda k, m: None, 'alocação', 1, 5))

        class CallbackComGapSemInterno:
            aceita_gap = True

            def __call__(self, k, total, gap=None):
                return (k, total, gap)

        self.assertIsNone(interno(CallbackComGapSemInterno(), 'alocação', 1, 5))

    def test_progresso_texto_e_percentual_com_e_sem_gap(self):
        eventos = []
        p = Progresso(
            etapa='Alocação',
            atualizar=lambda pct, txt: eventos.append((pct, txt)),
            relogio=RelogioFalso(),
        )

        notificar(p, 1, 4)
        notificar(p, 2, 4, gap=0.0012)
        notificar(p, 4, 4, gap=0.0)
        notificar(p, 5, 4, gap=math.nan)

        self.assertEqual(len(eventos), 4)
        self.assertAlmostEqual(eventos[0][0], 25.0)
        self.assertEqual(eventos[0][1], 'Alocação 1/4')

        self.assertAlmostEqual(eventos[1][0], 50.0)
        self.assertEqual(eventos[1][1], 'Alocação 2/4 · gap 1.20e-03')

        self.assertAlmostEqual(eventos[2][0], 100.0)
        self.assertEqual(eventos[2][1], 'Alocação 4/4 · gap 0.00e+00')

        # Overshoot é limitado a 100% e gap não finito é omitido
        self.assertAlmostEqual(eventos[3][0], 100.0)
        self.assertEqual(eventos[3][1], 'Alocação 5/4')

    def test_progresso_etapa_e_total_zero(self):
        eventos = []
        p = Progresso(
            etapa='Início',
            atualizar=lambda pct, txt: eventos.append((pct, txt)),
            relogio=RelogioFalso(),
        )
        p(1, 0)
        p.etapa('Ajuste', pct=30.0)
        p(1, 2)

        self.assertAlmostEqual(eventos[0][0], 0.0)
        self.assertEqual(eventos[0][1], 'Início 1/0')
        self.assertAlmostEqual(eventos[1][0], 30.0)
        self.assertEqual(eventos[1][1], 'Ajuste')
        self.assertAlmostEqual(eventos[2][0], 50.0)
        self.assertEqual(eventos[2][1], 'Ajuste 1/2')

    def test_percentual_combinado_do_filho_incluindo_outer_zero(self):
        eventos = []
        p = Progresso(
            etapa='ODME',
            atualizar=lambda pct, txt: eventos.append((pct, txt)),
            relogio=RelogioFalso(),
        )

        # outer=0 (alocação inicial antes da 1ª iteração externa)
        filho0 = interno(p, 'alocação', 0, 10)
        self.assertIsNotNone(filho0)
        notificar(filho0, 25, 50)
        notificar(filho0, 50, 50, gap=2.5e-2)

        # outer=1..10
        filho1 = p.interno('alocação', 1, 10)
        notificar(filho1, 25, 50)

        filho3 = interno(p, 'alocação', 3, 10)
        notificar(filho3, 12, 50, gap=1.2e-3)

        filho10 = p.interno('alocação', 10, 10)
        notificar(filho10, 50, 50, gap=1.0e-4)

        self.assertAlmostEqual(eventos[0][0], 5.0)
        self.assertEqual(eventos[0][1], 'ODME · alocação 25/50')

        self.assertAlmostEqual(eventos[1][0], 10.0)
        self.assertEqual(eventos[1][1], 'ODME · alocação 50/50 · gap 2.50e-02')

        self.assertAlmostEqual(eventos[2][0], 5.0)
        self.assertEqual(eventos[2][1], 'ODME 1/10 · alocação 25/50')

        self.assertAlmostEqual(eventos[3][0], 22.4)
        self.assertEqual(eventos[3][1], 'ODME 3/10 · alocação 12/50 · gap 1.20e-03')

        self.assertAlmostEqual(eventos[4][0], 100.0)
        self.assertEqual(eventos[4][1], 'ODME 10/10 · alocação 50/50 · gap 1.00e-04')

    def test_tempo_por_iteracao_com_relogio_falso(self):
        relogio = RelogioFalso(100.0)
        linhas = []
        p = Progresso(
            etapa='FW',
            log=linhas.append,
            relogio=relogio,
        )

        relogio.avancar(1.25)
        p(1, 3)

        relogio.avancar(2.5)
        p(2, 3, gap=0.05)

        filho = p.interno('sub', 3, 3)
        relogio.avancar(0.4)
        filho(1, 2, gap=0.01)

        relogio.avancar(0.6)
        filho(2, 2, gap=0.002)

        relogio.avancar(0.5)
        p(3, 3, gap=0.002)

        self.assertEqual(len(linhas), 5)
        self.assertEqual(linhas[0], 'FW 1/3 · 1.25s')
        self.assertEqual(linhas[1], 'FW 2/3 · gap 5.00e-02 · 2.50s')
        self.assertEqual(linhas[2], 'FW 3/3 · sub 1/2 · gap 1.00e-02 · 0.40s')
        self.assertEqual(linhas[3], 'FW 3/3 · sub 2/2 · gap 2.00e-03 · 0.60s')
        # Tempo da iteração externa 3 mede desde o fim da iteração externa 2 (0.4 + 0.6 + 0.5 = 1.50s)
        self.assertEqual(linhas[4], 'FW 3/3 · gap 2.00e-03 · 1.50s')

    def test_cancelado_levantada_por_call_filho_e_verificar(self):
        flag = [False]
        eventos = []
        linhas = []
        p = Progresso(
            etapa='ODME',
            atualizar=lambda pct, txt: eventos.append((pct, txt)),
            cancelado=lambda: flag[0],
            log=linhas.append,
            relogio=RelogioFalso(),
        )

        # Enquanto não cancelado, todas as operações passam
        p.verificar()
        p(1, 5)
        filho = p.interno('alocação', 2, 5)
        filho.verificar()
        filho(1, 10)
        self.assertEqual(len(eventos), 2)
        self.assertEqual(len(linhas), 2)

        # Após marcar cancelamento, __call__, filho, verificar() e etapa() levantam Cancelado
        flag[0] = True
        with self.assertRaises(Cancelado):
            p.verificar()
        with self.assertRaises(Cancelado):
            p(2, 5)
        with self.assertRaises(Cancelado):
            filho.verificar()
        with self.assertRaises(Cancelado):
            filho(2, 10)
        with self.assertRaises(Cancelado):
            p.etapa('Outra')

        # Nenhuma atualização ou linha extra após cancelamento
        self.assertEqual(len(eventos), 2)
        self.assertEqual(len(linhas), 2)

    def test_cancelado_detectado_apos_atualizar(self):
        """Simula clique em Cancelar despachado durante atualizar (processEvents)."""
        flag = [False]

        def atualizar_e_cancelar(_pct, _txt):
            flag[0] = True

        p = Progresso(
            etapa='FW',
            atualizar=atualizar_e_cancelar,
            cancelado=lambda: flag[0],
            relogio=RelogioFalso(),
        )
        with self.assertRaises(Cancelado):
            p(1, 10)

    def test_log_recebe_uma_linha_por_chamada(self):
        relogio = RelogioFalso()
        linhas = []
        p = Progresso(
            etapa='ODME',
            log=linhas.append,
            relogio=relogio,
        )

        filho = p.interno('alocação', 1, 2)
        for k in range(1, 4):
            relogio.avancar(0.1)
            notificar(filho, k, 3, gap=0.1 / k)
        relogio.avancar(0.2)
        notificar(p, 1, 2)
        relogio.avancar(0.3)
        notificar(p, 2, 2, gap=0.0)

        self.assertEqual(len(linhas), 5)
        for linha in linhas:
            self.assertNotIn('\n', linha)
            self.assertTrue(linha.endswith('s'))


if __name__ == '__main__':
    unittest.main()
