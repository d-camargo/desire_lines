# coding=utf-8
"""Testes unitários para expansão de movimentos em interseções (traffic/movimentos.py, A3)."""

import unittest

from desire_lines.traffic.assignment import assign
from desire_lines.traffic.graph import build_graph
from desire_lines.traffic.movimentos import (
    ANGULO_FRENTE_GRAUS,
    ANGULO_RETORNO_GRAUS,
    MOVIMENTOS,
    PENALIDADE_PADRAO_S,
    angulo_movimento,
    classificar_movimento,
    expandir,
)
from desire_lines.traffic.network import (
    Arc,
    CONNECTOR_LINK_ID,
    MOVIMENTO_SCOPE,
    anchor_centroids,
    build_directed_arcs,
)


def _arco(
    arc_id,
    link_id,
    u,
    v,
    t0=5.0,
    cap=1000.0,
    length=1000.0,
    geometry=None,
    forward=True,
    scope='rodoviario',
    params=None,
    sources=None,
):
    return Arc(
        arc_id=arc_id,
        link_id=link_id,
        from_node=u,
        to_node=v,
        length=length,
        t0=t0,
        capacity=cap,
        scope=scope,
        params=params or {},
        sources=sources or {},
        geometry=list(geometry) if geometry is not None else [u, v],
        forward=forward,
    )


def _cruzamento_4_ramos():
    """Cruzamento em '+' centrado em C=(100, 100), com 4 links bidirecionais.

    Ramos (com 100 m cada):
    - 'S': (100, 0)   <-> C (chegada indo para Norte)
    - 'N': C          <-> (100, 200) (saída indo para Norte)
    - 'L': C          <-> (200, 100) (saída indo para Leste)
    - 'O': (0, 100)   <-> C (chegada indo para Leste)
    """
    c = (100.0, 100.0)
    s = (100.0, 0.0)
    n = (100.0, 200.0)
    l = (200.0, 100.0)
    o = (0.0, 100.0)
    arcs = []
    for lid, p1, p2 in [('S', s, c), ('N', c, n), ('L', c, l), ('O', o, c)]:
        fw, bw = build_directed_arcs(lid, [p1, p2], feature={'vel_livre': 60.0})
        arcs.extend([fw, bw])
    return arcs, {'C': c, 'S': s, 'N': n, 'L': l, 'O': o}


class TestSemRegrasEDivisaoSeletiva(unittest.TestCase):
    """Sem regras a lista sai igual; com regra só os nós envolvidos são divididos (A3)."""

    def test_sem_regras_nem_controles_lista_sai_igual(self):
        arcs, _ = _cruzamento_4_ramos()

        for controles, regras in [(None, None), ({}, []), ([], [])]:
            out, avisos = expandir(arcs, controles, regras)
            self.assertEqual(avisos, [])
            self.assertEqual(len(out), len(arcs))
            self.assertEqual([a.arc_id for a in out], [a.arc_id for a in arcs])
            for orig, res in zip(arcs, out):
                self.assertEqual(res.from_node, orig.from_node)
                self.assertEqual(res.to_node, orig.to_node)
                self.assertEqual(res.t0, orig.t0)
                self.assertEqual(res.scope, orig.scope)

    def test_divisao_seletiva_so_nos_com_regra_e_copia_com_arc_id_preservado(self):
        # Rede com 4 nós em linha: A -> B -> C -> D (só B recebe regra)
        n_a, n_b, n_c, n_d = (0.0, 0.0), (100.0, 0.0), (200.0, 0.0), (300.0, 0.0)
        a1 = _arco(('L1', 'fw'), 'L1', n_a, n_b)
        a2 = _arco(('L2', 'fw'), 'L2', n_b, n_c)
        a3 = _arco(('L3', 'fw'), 'L3', n_c, n_d)
        arcs = [a1, a2, a3]

        regras = [{'de': 'L1', 'para': 'L2', 'penalidade_s': 18.0}]
        out, avisos = expandir(arcs, controles=None, regras=regras)
        self.assertEqual(avisos, [])

        # Os 3 arcos originais vêm primeiro, copiados com arc_id preservado
        orig_out = out[:3]
        mov_out = out[3:]
        self.assertEqual([a.arc_id for a in orig_out], [a.arc_id for a in arcs])

        # Objetos originais não foram mutados
        self.assertEqual(a1.to_node, n_b)
        self.assertEqual(a2.from_node, n_b)
        self.assertIsNot(orig_out[0], a1)
        self.assertIsNot(orig_out[1], a2)

        # Só o nó B foi dividido: A, C e D permanecem intactos
        self.assertEqual(orig_out[0].from_node, n_a)
        self.assertNotEqual(orig_out[0].to_node, n_b)
        self.assertNotEqual(orig_out[1].from_node, n_b)
        self.assertEqual(orig_out[1].to_node, n_c)
        self.assertEqual(orig_out[2].from_node, n_c)
        self.assertEqual(orig_out[2].to_node, n_d)

        # Apenas 1 arco virtual de movimento criado (em B, para L1 -> L2)
        self.assertEqual(len(mov_out), 1)
        mv = mov_out[0]
        self.assertEqual(mv.scope, MOVIMENTO_SCOPE)
        self.assertEqual(mv.length, 0.0)
        self.assertAlmostEqual(mv.t0, 18.0 / 60.0, places=9)
        self.assertEqual(mv.from_node, orig_out[0].to_node)
        self.assertEqual(mv.to_node, orig_out[1].from_node)
        self.assertEqual(mv.sources.get('penalidade_s'), 'usuario')

    def test_dois_nos_adjacentes_expandidos(self):
        n_a, n_b, n_c, n_d = (0.0, 0.0), (100.0, 0.0), (200.0, 0.0), (300.0, 0.0)
        a1 = _arco(('L1', 'fw'), 'L1', n_a, n_b, t0=2.0)
        a2 = _arco(('L2', 'fw'), 'L2', n_b, n_c, t0=3.0)
        a3 = _arco(('L3', 'fw'), 'L3', n_c, n_d, t0=4.0)
        regras = [
            {'de': 'L1', 'para': 'L2', 'penalidade_s': 30.0},
            {'de': 'L2', 'para': 'L3', 'penalidade_s': 60.0},
        ]
        out, avisos = expandir([a1, a2, a3], None, regras)
        self.assertEqual(avisos, [])
        graph = build_graph(out)
        path, cost = graph.path_to(n_a, n_d)
        self.assertIsNotNone(path)
        # 2 + 0.5 + 3 + 1.0 + 4 = 10.5 min
        self.assertAlmostEqual(cost, 10.5, places=9)


class TestClassificacaoPorAnguloERetorno(unittest.TestCase):
    """Classificação de movimentos por ângulo, geometria curva e detecção de retorno."""

    def test_quatro_movimentos_basicos(self):
        c = (0.0, 0.0)
        # Chegada vindo do sul (indo para norte: vetor (0, 1))
        a_in = _arco('in', 'S', (0.0, -100.0), c)

        a_frente = _arco('f', 'N', c, (0.0, 100.0))
        a_esq = _arco('e', 'O', c, (-100.0, 0.0))
        a_dir = _arco('d', 'L', c, (100.0, 0.0))
        a_ret_same = _arco('r', 'S', c, (0.0, -100.0), forward=False)

        self.assertAlmostEqual(angulo_movimento(a_in, a_frente), 0.0, places=6)
        self.assertAlmostEqual(angulo_movimento(a_in, a_esq), 90.0, places=6)
        self.assertAlmostEqual(angulo_movimento(a_in, a_dir), -90.0, places=6)
        self.assertAlmostEqual(abs(angulo_movimento(a_in, a_ret_same)), 180.0, places=6)

        self.assertEqual(classificar_movimento(a_in, a_frente), 'frente')
        self.assertEqual(classificar_movimento(a_in, a_esq), 'esquerda')
        self.assertEqual(classificar_movimento(a_in, a_dir), 'direita')
        self.assertEqual(classificar_movimento(a_in, a_ret_same), 'retorno')

    def test_retorno_geometrico_em_links_distintos_e_curva_na_chegada(self):
        c = (100.0, 0.0)
        # Chega indo para leste (+x)
        a_in = _arco('in', 'L1', (0.0, 0.0), c)
        # Pista oposta de avenida duplicada saindo quase a 180° (~174°)
        a_ret_geom = _arco('ret_g', 'L2', c, (0.0, 10.0))
        self.assertGreaterEqual(abs(angulo_movimento(a_in, a_ret_geom)), ANGULO_RETORNO_GRAUS)
        self.assertEqual(classificar_movimento(a_in, a_ret_geom), 'retorno')

        # Leve desvio de ~11° ainda é 'frente'
        a_leve = _arco('leve', 'L3', c, (200.0, 20.0))
        self.assertLessEqual(abs(angulo_movimento(a_in, a_leve)), ANGULO_FRENTE_GRAUS)
        self.assertEqual(classificar_movimento(a_in, a_leve), 'frente')

        # Geometria curva: a corda é nordeste, mas a tangente na chegada é norte (0, 1)
        a_curvo = _arco(
            'curvo', 'LC', (0.0, 0.0), (100.0, 100.0),
            geometry=[(0.0, 0.0), (100.0, 0.0), (100.0, 100.0)],
        )
        # Saindo para leste a partir de (100, 100) é conversão à direita (-90°)
        a_saida_leste = _arco('sl', 'LS', (100.0, 100.0), (200.0, 100.0))
        self.assertEqual(classificar_movimento(a_curvo, a_saida_leste), 'direita')

    def test_retorno_detectado_na_expansao_com_controle_e_proibicao(self):
        arcs, nos = _cruzamento_4_ramos()
        c = nos['C']

        # Com controle semafórico em C, o retorno S_fw -> S_bw recebe PENALIDADE_PADRAO_S['semaforo']['retorno']
        out, avisos = expandir(arcs, controles={c: 'Semáforo'}, regras=None)
        self.assertEqual(avisos, [])

        movs = [a for a in out if a.scope == MOVIMENTO_SCOPE]
        # 4 chegadas x 4 saídas = 16 movimentos em C
        self.assertEqual(len(movs), 16)

        retorno_s = [
            m for m in movs
            if m.params['de_arc_id'] == ('S', 'fw') and m.params['para_arc_id'] == ('S', 'bw')
        ]
        self.assertEqual(len(retorno_s), 1)
        self.assertEqual(retorno_s[0].params['movimento'], 'retorno')
        self.assertAlmostEqual(
            retorno_s[0].t0,
            PENALIDADE_PADRAO_S['semaforo']['retorno'] / 60.0,
            places=9,
        )
        self.assertEqual(retorno_s[0].sources['penalidade_s'], 'padrao')

        # Conferir as 4 classes saindo de S_fw
        por_para = {
            m.params['para_link_id']: (m.params['movimento'], m.params['penalidade_s'])
            for m in movs
            if m.params['de_arc_id'] == ('S', 'fw')
        }
        self.assertEqual(por_para['N'], ('frente', PENALIDADE_PADRAO_S['semaforo']['frente']))
        self.assertEqual(por_para['L'], ('direita', PENALIDADE_PADRAO_S['semaforo']['direita']))
        self.assertEqual(por_para['O'], ('esquerda', PENALIDADE_PADRAO_S['semaforo']['esquerda']))
        self.assertEqual(por_para['S'], ('retorno', PENALIDADE_PADRAO_S['semaforo']['retorno']))

        # Proibir retorno em S (de='S', para='S', proibido=True) remove S_fw -> S_bw em C
        out_proib, avisos_p = expandir(
            arcs,
            controles={c: 'semaforo'},
            regras=[{'de': 'S', 'para': 'S', 'proibido': True, 'no': c}],
        )
        self.assertEqual(avisos_p, [])
        movs_p = [a for a in out_proib if a.scope == MOVIMENTO_SCOPE]
        self.assertEqual(len(movs_p), 15)
        self.assertFalse(
            any(
                m.params['de_arc_id'] == ('S', 'fw') and m.params['para_arc_id'] == ('S', 'bw')
                for m in movs_p
            )
        )

    def test_sem_controle_expande_com_tabela_da_a3(self):
        """`sem_controle` é um controle válido (A3): frente 0, direita 2, esquerda 5, retorno 10 s."""
        arcs, nos = _cruzamento_4_ramos()
        c = nos['C']

        out, avisos = expandir(arcs, controles={c: 'sem_controle'}, regras=None)
        self.assertEqual(avisos, [])

        movs = [a for a in out if a.scope == MOVIMENTO_SCOPE]
        self.assertEqual(len(movs), 16)
        por_para = {
            m.params['para_link_id']: (m.params['movimento'], m.params['penalidade_s'])
            for m in movs
            if m.params['de_arc_id'] == ('S', 'fw')
        }
        self.assertEqual(por_para['N'], ('frente', 0.0))
        self.assertEqual(por_para['L'], ('direita', 2.0))
        self.assertEqual(por_para['O'], ('esquerda', 5.0))
        self.assertEqual(por_para['S'], ('retorno', 10.0))
        self.assertEqual(movs[0].sources.get('penalidade_s'), 'padrao')

    def test_regra_dict_da_a3_none_proibe_e_numero_penaliza(self):
        """Forma pura da A3: {(de_link, para_link): penalidade_s | None} — None proíbe."""
        a1 = _arco(('L1', 'fw'), 'L1', (0.0, 0.0), (100.0, 0.0))
        a2 = _arco(('L2', 'fw'), 'L2', (100.0, 0.0), (200.0, 0.0))
        a3 = _arco(('L3', 'fw'), 'L3', (100.0, 0.0), (100.0, 100.0))
        arcs = [a1, a2, a3]

        # None (penalidade vazia) ⇒ proibido: L1 -> L2 some
        out, avisos = expandir(arcs, controles=None, regras={('L1', 'L2'): None})
        self.assertEqual(avisos, [])
        movs = [a for a in out if a.scope == MOVIMENTO_SCOPE]
        self.assertEqual(
            sorted((m.params['de_link_id'], m.params['para_link_id']) for m in movs),
            [('L1', 'L3')],
        )
        self.assertEqual(movs[0].params['penalidade_s'], 0.0)

        # Número ⇒ penalidade em segundos
        out2, _avisos2 = expandir(arcs, controles=None, regras={('L1', 'L2'): 12.0})
        movs2 = {
            (m.params['de_link_id'], m.params['para_link_id']): m
            for m in out2 if m.scope == MOVIMENTO_SCOPE
        }
        self.assertAlmostEqual(movs2[('L1', 'L2')].t0, 12.0 / 60.0, places=9)
        self.assertEqual(movs2[('L1', 'L2')].sources.get('penalidade_s'), 'usuario')

    def test_regra_em_dict_sem_penalidade_nem_proibido_proibe(self):
        """Regra com apenas de/para (penalidade vazia) proíbe o movimento (A3)."""
        a1 = _arco(('L1', 'fw'), 'L1', (0.0, 0.0), (100.0, 0.0))
        a2 = _arco(('L2', 'fw'), 'L2', (100.0, 0.0), (200.0, 0.0))
        a3 = _arco(('L3', 'fw'), 'L3', (100.0, 0.0), (100.0, 100.0))

        out, avisos = expandir([a1, a2, a3], controles=None,
                               regras=[{'de': 'L1', 'para': 'L2'}])
        self.assertEqual(avisos, [])
        movs = [a for a in out if a.scope == MOVIMENTO_SCOPE]
        self.assertFalse(
            any(
                m.params['de_link_id'] == 'L1' and m.params['para_link_id'] == 'L2'
                for m in movs
            )
        )

        # proibido=False explícito sem penalidade segue sendo aviso de no-op
        out2, avisos2 = expandir([a1, a2, a3], controles=None,
                                 regras=[{'de': 'L1', 'para': 'L2', 'proibido': False}])
        self.assertEqual(len(avisos2), 1)
        self.assertIn('sem efeito', avisos2[0])


class TestProibicaoConversaoAoNEBFW(unittest.TestCase):
    """Proibir uma conversão desvia todo o fluxo para a alternativa em AoN e BFW."""

    def _rede_com_alternativa(self):
        """Rede pequena com conversão direta rápida (M->D) e alternativa mais longa (M->A->D).

        O=(0,0) -> M=(100,0)  [L_ent, t0=2]
        M=(100,0) -> D=(100,100)  [L_dir, t0=2] (conversão à esquerda em M)
        M=(100,0) -> A=(200,0) -> D=(100,100)  [L_alt1 t0=5, L_alt2 t0=5]
        X=(100,-100) -> M=(100,0)  [L_outro, t0=2] (chegada alternativa a M)
        """
        o = (0.0, 0.0)
        m = (100.0, 0.0)
        d = (100.0, 100.0)
        a = (200.0, 0.0)
        x = (100.0, -100.0)
        arcs = [
            _arco(('L_ent', 'fw'), 'L_ent', o, m, t0=2.0, cap=1000.0),
            _arco(('L_dir', 'fw'), 'L_dir', m, d, t0=2.0, cap=1000.0),
            _arco(('L_alt1', 'fw'), 'L_alt1', m, a, t0=5.0, cap=1000.0),
            _arco(('L_alt2', 'fw'), 'L_alt2', a, d, t0=5.0, cap=1000.0),
            _arco(('L_outro', 'fw'), 'L_outro', x, m, t0=2.0, cap=1000.0),
        ]
        return arcs, {'O': o, 'M': m, 'D': d, 'A': a, 'X': x}

    def test_proibir_conversao_desvia_todo_fluxo_aon_e_bfw(self):
        arcs, nos = self._rede_com_alternativa()
        demanda = 600.0
        od = [(nos['O'], nos['D'], demanda)]

        # Sem proibição: AoN e BFW mandam todo o fluxo pelo caminho direto L_dir (t0=2 << 10)
        g_base = build_graph(arcs)
        f_aon_base, _, _ = assign(g_base, arcs, od_pairs=od, method='aon')
        self.assertAlmostEqual(f_aon_base[1], demanda, places=6)
        self.assertAlmostEqual(f_aon_base[2], 0.0, places=6)

        # Com proibição L_ent -> L_dir: todo o fluxo vai para L_alt1 + L_alt2 (AoN e BFW)
        regras = [{'de': 'L_ent', 'para': 'L_dir', 'proibido': True}]
        exp_arcs, avisos = expandir(arcs, controles=None, regras=regras)
        self.assertEqual(avisos, [])

        for metodo in ('aon', 'bfw'):
            g_exp = build_graph(exp_arcs)
            flows, _, stats = assign(
                g_exp, exp_arcs, od_pairs=od, method=metodo, max_iter=50, gap_tol=1e-6,
            )
            self.assertEqual(stats['allocated'], 1)
            self.assertAlmostEqual(flows[0], demanda, places=6)  # L_ent
            self.assertAlmostEqual(flows[1], 0.0, places=6)      # L_dir (proibida)
            self.assertAlmostEqual(flows[2], demanda, places=6)  # L_alt1
            self.assertAlmostEqual(flows[3], demanda, places=6)  # L_alt2

        # Outro acesso a M (L_outro -> L_dir) continua permitido!
        od_outro = [(nos['X'], nos['D'], 250.0)]
        g_exp2 = build_graph(exp_arcs)
        flows_x, _, _ = assign(g_exp2, exp_arcs, od_pairs=od_outro, method='bfw')
        self.assertAlmostEqual(flows_x[4], 250.0, places=6)  # L_outro
        self.assertAlmostEqual(flows_x[1], 250.0, places=6)  # L_dir liberada para X
        self.assertAlmostEqual(flows_x[2], 0.0, places=6)    # L_alt1


class TestPenalidadeEquilibrioConferidoAMao(unittest.TestCase):
    """Penalidade de conversão muda a divisão do equilíbrio para um valor exato conferido à mão."""

    def test_penalidade_desloca_equilibrio_bfw_para_valor_exato(self):
        # Rede diamante simétrica O -> D com demanda Q = 1500 veíc/h:
        #   Rota 1 (norte): L1a (t0=5, c=1000) + L1b (t0=5, c=1000) -> T1_base(x1) = 10*(1 + 0.15*(x1/1000)^4)
        #   Rota 2 (sul):   L2a (t0=5, c=1000) + L2b (t0=5, c=1000) -> T2(x2)      = 10*(1 + 0.15*(x2/1000)^4)
        #
        # Equilíbrio de Wardrop (BPR padrão alpha=0.15, beta=4.0):
        # 1) Sem penalidade: por simetria, x1* = x2* = 750.0 veíc/h.
        # 2) Com penalidade p1 na conversão L1a -> L1b para impor x1* = 500, x2* = 1000:
        #    T2(1000)      = 10 * (1 + 0.15 * 1.0^4) = 11.5 min
        #    T1_base(500)  = 10 * (1 + 0.15 * 0.5^4) = 10 + 1.5/16 = 10.09375 min
        #    p1            = 11.5 - 10.09375 = 1.40625 min = 84.375 s (exato em ponto flutuante!)
        #    No equilíbrio único com p1 = 84.375 s: x1* = 500.0 veíc/h, x2* = 1000.0 veíc/h.
        o = (0.0, 0.0)
        n1 = (1000.0, 1000.0)
        n2 = (1000.0, -1000.0)
        d = (2000.0, 0.0)

        arcs = [
            _arco(('L1a', 'fw'), 'L1a', o, n1, t0=5.0, cap=1000.0),
            _arco(('L1b', 'fw'), 'L1b', n1, d, t0=5.0, cap=1000.0),
            _arco(('L2a', 'fw'), 'L2a', o, n2, t0=5.0, cap=1000.0),
            _arco(('L2b', 'fw'), 'L2b', n2, d, t0=5.0, cap=1000.0),
        ]
        od = [(o, d, 1500.0)]

        # Sem penalidade -> 750 / 750
        g_sem = build_graph(arcs)
        f_sem, _, _ = assign(
            g_sem, arcs, od_pairs=od, method='bfw', max_iter=150, gap_tol=1e-9,
        )
        self.assertAlmostEqual(f_sem[0], 750.0, delta=0.5)
        self.assertAlmostEqual(f_sem[2], 750.0, delta=0.5)

        # Com penalidade de 84.375 s em L1a -> L1b -> 500 / 1000
        regras = [{'de': 'L1a', 'para': 'L1b', 'penalidade_s': 84.375, 'origem': 'usuario'}]
        exp_arcs, avisos = expandir(arcs, controles=None, regras=regras)
        self.assertEqual(avisos, [])

        g_com = build_graph(exp_arcs)
        f_com, _, stats = assign(
            g_com, exp_arcs, od_pairs=od, method='bfw', max_iter=200, gap_tol=1e-9,
        )
        self.assertLessEqual(stats['gap'], 1e-6)
        self.assertAlmostEqual(f_com[0], 500.0, delta=0.5)   # L1a
        self.assertAlmostEqual(f_com[1], 500.0, delta=0.5)   # L1b
        self.assertAlmostEqual(f_com[2], 1000.0, delta=0.5)  # L2a
        self.assertAlmostEqual(f_com[3], 1000.0, delta=0.5)  # L2b
        # O arco virtual de movimento carrega exatamente o fluxo da rota 1
        self.assertAlmostEqual(f_com[4], 500.0, delta=0.5)
        self.assertEqual(exp_arcs[4].scope, MOVIMENTO_SCOPE)
        self.assertEqual(exp_arcs[4].sources['penalidade_s'], 'usuario')

    def test_regra_explicita_sobrescreve_controle_com_proveniencia(self):
        arcs, nos = _cruzamento_4_ramos()
        c = nos['C']
        regras = [
            {'de': 'S', 'para': 'O', 'penalidade_s': 0.0, 'origem': 'oficial'},
            {'de': 'S', 'para': 'L', 'penalidade_s': 42.0},
        ]
        out, avisos = expandir(arcs, controles={c: 'semaforo'}, regras=regras)
        self.assertEqual(avisos, [])

        movs = {
            (m.params['de_arc_id'], m.params['para_arc_id']): m
            for m in out if m.scope == MOVIMENTO_SCOPE
        }
        # S->O sobrescrito para 0 s com proveniência 'oficial'
        m_so = movs[(('S', 'fw'), ('O', 'bw'))]
        self.assertAlmostEqual(m_so.t0, 0.0, places=9)
        self.assertEqual(m_so.sources['penalidade_s'], 'oficial')

        # S->L sobrescrito para 42 s com proveniência padrão 'usuario'
        m_sl = movs[(('S', 'fw'), ('L', 'fw'))]
        self.assertAlmostEqual(m_sl.t0, 42.0 / 60.0, places=9)
        self.assertEqual(m_sl.sources['penalidade_s'], 'usuario')

        # S->N sem regra mantém penalidade padrão do semáforo com proveniência 'padrao'
        m_sn = movs[(('S', 'fw'), ('N', 'fw'))]
        self.assertAlmostEqual(
            m_sn.t0, PENALIDADE_PADRAO_S['semaforo']['frente'] / 60.0, places=9,
        )
        self.assertEqual(m_sn.sources['penalidade_s'], 'padrao')


class TestConectoresLivres(unittest.TestCase):
    """Conectores de centróide ancorados em nó expandido ficam livres de penalidade e proibição."""

    def test_conectores_em_no_expandido_sao_livres(self):
        # Malha em T centrada em C=(100,0): O=(0,0) <-> C <-> L=(200,0) e C <-> N=(100,100)
        c = (100.0, 0.0)
        o = (0.0, 0.0)
        l = (200.0, 0.0)
        n = (100.0, 100.0)
        arcs_base = []
        for lid, p1, p2 in [('O', o, c), ('L', c, l), ('N', c, n)]:
            fw, bw = build_directed_arcs(lid, [p1, p2], feature={'vel_livre': 60.0})
            arcs_base.extend([fw, bw])

        # Zona 0 e Zona 2 ancoradas no nó expandido C (10 m e 7 m ao sul); Zona 1 em N (10 m ao norte)
        centroids = [(100.0, -10.0), (100.0, 110.0), (100.0, -7.0)]
        net_arcs, conn_arcs, zone_node, report = anchor_centroids(
            arcs_base, centroids, max_dist_m=50.0,
        )
        self.assertEqual(report['anchors'][0], c)
        self.assertEqual(report['anchors'][1], n)
        self.assertEqual(report['anchors'][2], c)
        todos = net_arcs + conn_arcs

        # Semáforo em C + proibição O -> N
        exp_arcs, avisos = expandir(
            todos,
            controles={c: 'semaforo'},
            regras=[{'de': 'O', 'para': 'N', 'proibido': True}],
        )
        self.assertEqual(avisos, [])

        # Conectores preservam scope='conector' e arc_id
        conn_exp = [a for a in exp_arcs if a.scope == CONNECTOR_LINK_ID]
        self.assertEqual([a.arc_id for a in conn_exp], [a.arc_id for a in conn_arcs])

        t_c0 = next(a.t0 for a in conn_arcs if a.arc_id == (f'{CONNECTOR_LINK_ID}-0', 'fw'))
        t_c1 = next(a.t0 for a in conn_arcs if a.arc_id == (f'{CONNECTOR_LINK_ID}-1', 'fw'))
        t_c2 = next(a.t0 for a in conn_arcs if a.arc_id == (f'{CONNECTOR_LINK_ID}-2', 'fw'))

        g = build_graph(exp_arcs)
        # Zona 0 (em C) -> Zona 1 (em N): sai livre sem pagar semáforo!
        # Distância C->N = 100 m a 60 km/h = 0.1 min
        path_01, cost_01 = g.path_to(zone_node[0], zone_node[1])
        self.assertIsNotNone(path_01)
        self.assertAlmostEqual(cost_01, t_c0 + 0.1 + t_c1, places=9)

        # Zona 1 (em N) -> Zona 0 (em C): entra livre no conector sem pagar semáforo!
        path_10, cost_10 = g.path_to(zone_node[1], zone_node[0])
        self.assertIsNotNone(path_10)
        self.assertAlmostEqual(cost_10, t_c1 + 0.1 + t_c0, places=9)

        # Zona 0 -> Zona 2 (ambas ancoradas em C) continua alcançável sem penalidade de movimento
        path_02, cost_02 = g.path_to(zone_node[0], zone_node[2])
        self.assertIsNotNone(path_02)
        self.assertAlmostEqual(cost_02, t_c0 + t_c2, places=9)

    def test_proibicao_retorno_em_link_dividido_nao_bloqueia_seguir_em_frente(self):
        # Link único L1 de (0,0) a (1000,0) dividido por centróide no meio (500,0)
        fw, bw = build_directed_arcs('L1', [(0.0, 0.0), (1000.0, 0.0)], feature={'vel_livre': 60.0})
        net_arcs, conn_arcs, _zn, _ = anchor_centroids([fw, bw], [(500.0, 0.0)], max_dist_m=10.0)
        exp_arcs, avisos = expandir(
            net_arcs + conn_arcs,
            controles=None,
            regras=[{'de': 'L1', 'para': 'L1', 'proibido': True, 'no': (500.0, 0.0)}],
        )
        self.assertEqual(avisos, [])
        g = build_graph(exp_arcs)
        # Continuar em frente de (0,0) até (1000,0) continua funcionando
        path, cost = g.path_to((0.0, 0.0), (1000.0, 0.0))
        self.assertIsNotNone(path)
        self.assertAlmostEqual(cost, 1.0, places=6)
        # Retorno ('L1', 'fw', 0) -> ('L1', 'bw', 0) no nó (500, 0) foi removido
        movs = [a for a in exp_arcs if a.scope == MOVIMENTO_SCOPE]
        self.assertFalse(
            any(
                m.params.get('de_arc_id') == ('L1', 'fw', 0)
                and m.params.get('para_arc_id') == ('L1', 'bw', 0)
                for m in movs
            )
        )

    def test_anchor_centroids_ignora_arcos_de_movimento(self):
        arcs, nos = _cruzamento_4_ramos()
        exp_arcs, _ = expandir(arcs, controles={nos['C']: 'semaforo'}, regras=None)
        net_arcs, conn_arcs, zn, report = anchor_centroids(
            exp_arcs, [(100.0, 50.0)], max_dist_m=50.0,
        )
        self.assertEqual(report['unconnected'], [])
        self.assertIn(0, zn)
        self.assertTrue(all(a.scope != MOVIMENTO_SCOPE for a in net_arcs))
        self.assertEqual(len(conn_arcs), 2)


class TestAvisos(unittest.TestCase):
    """Regras sem nó comum, controles desconhecidos e entradas inválidas geram avisos."""

    def test_regra_sem_no_comum_gera_aviso(self):
        # Dois links desconectados: L1 em x=[0,100], L2 em x=[500,600]
        a1 = _arco(('L1', 'fw'), 'L1', (0.0, 0.0), (100.0, 0.0))
        a2 = _arco(('L2', 'fw'), 'L2', (500.0, 0.0), (600.0, 0.0))

        out, avisos = expandir(
            [a1, a2],
            controles=None,
            regras=[{'de': 'L1', 'para': 'L2', 'proibido': True}],
        )
        self.assertEqual(len(avisos), 1)
        self.assertIn('sem nó comum', avisos[0].lower())
        # Nenhum nó expandido -> lista de arcos sai igual
        self.assertEqual([a.arc_id for a in out], [a1.arc_id, a2.arc_id])
        self.assertEqual(len(out), 2)

    def test_regra_mao_unica_incompativel_e_link_inexistente_geram_aviso(self):
        # L1: A -> B; L2: C -> B (ambos chegam em B, nenhum sai de B)
        a1 = _arco(('L1', 'fw'), 'L1', (0.0, 0.0), (100.0, 0.0))
        a2 = _arco(('L2', 'fw'), 'L2', (200.0, 0.0), (100.0, 0.0))
        out, avisos = expandir(
            [a1, a2],
            controles=None,
            regras=[
                {'de': 'L1', 'para': 'L2', 'proibido': True},
                {'de': 'L1', 'para': 'INEXISTENTE', 'penalidade_s': 10.0},
                {'de': 'L1', 'para': 'L2', 'penalidade_s': -5.0},
            ],
        )
        self.assertEqual(len(avisos), 3)
        self.assertEqual(len(out), 2)

    def test_controle_desconhecido_e_no_inexistente_geram_aviso(self):
        arcs, nos = _cruzamento_4_ramos()
        out, avisos = expandir(
            arcs,
            controles={
                nos['C']: 'lombada_eletronica',
                (999.0, 999.0): 'semaforo',
            },
            regras=None,
        )
        self.assertEqual(len(avisos), 2)
        self.assertEqual(len(out), len(arcs))

    def test_constantes_e_tabela_penalidade_padrao(self):
        self.assertEqual(set(MOVIMENTOS), {'frente', 'direita', 'esquerda', 'retorno'})
        for controle, tabela in PENALIDADE_PADRAO_S.items():
            self.assertEqual(set(tabela.keys()), set(MOVIMENTOS), msg=controle)
            for mov, seg in tabela.items():
                self.assertGreaterEqual(seg, 0.0, msg=f"{controle}.{mov}")


class TestSaidasMovimentos(unittest.TestCase):
    """Integração de expandir -> assign -> saídas de links, resumo e <tabela>_movimentos (A3)."""

    @classmethod
    def setUpClass(cls):
        from test.utilities import get_qgis_app
        cls._qgis_app = get_qgis_app()

    def test_fluxo_completo_links_indicadores_resumo_e_camada_movimentos(self):
        from qgis.core import QgsWkbTypes
        from desire_lines.traffic.outputs import (
            atraso_intersecoes_veic_h,
            flows_to_layer,
            ler_resumo,
            movimentos_to_layer,
            registros_da_camada,
            resumo_to_layer,
        )
        from desire_lines.traffic.scenarios import indicadores

        # Rede diamante com penalidade exata de 84.375 s em L1a -> L1b:
        # equilíbrio BFW: 500 veíc/h pela rota norte, 1000 veíc/h pela rota sul.
        o = (0.0, 0.0)
        n1 = (1000.0, 1000.0)
        n2 = (1000.0, -1000.0)
        d = (2000.0, 0.0)
        arcs = [
            _arco(('L1a', 'fw'), 'L1a', o, n1, t0=5.0, cap=1000.0),
            _arco(('L1b', 'fw'), 'L1b', n1, d, t0=5.0, cap=1000.0),
            _arco(('L2a', 'fw'), 'L2a', o, n2, t0=5.0, cap=1000.0),
            _arco(('L2b', 'fw'), 'L2b', n2, d, t0=5.0, cap=1000.0),
        ]
        regras = [{'de': 'L1a', 'para': 'L1b', 'penalidade_s': 84.375, 'origem': 'usuario'}]
        exp_arcs, avisos = expandir(arcs, controles=None, regras=regras)
        self.assertEqual(avisos, [])

        g = build_graph(exp_arcs)
        flows, _, stats = assign(
            g, exp_arcs, od_pairs=[(o, d, 1500.0)],
            method='bfw', max_iter=200, gap_tol=1e-9,
        )

        # 1) Camada de links omite scope='movimento' e preserva indicadores por link
        links_layer = flows_to_layer(
            exp_arcs, flows, stats=stats, crs='EPSG:31983', layer_name='alocacao_bfw',
        )
        self.assertEqual(links_layer.featureCount(), 4)
        for feat in links_layer.getFeatures():
            self.assertNotEqual(feat['escopo'], MOVIMENTO_SCOPE)
            self.assertNotEqual(feat['escopo'], CONNECTOR_LINK_ID)

        regs, _geoms = registros_da_camada(links_layer)
        ind = indicadores(regs)
        self.assertEqual(ind['n_arcos'], 4)
        self.assertAlmostEqual(ind['extensao_km'], 4.0)

        # 2) atraso_intersecoes_veic_h = 500 * 84.375 / 3600 = 11.71875 veíc·h
        atraso_inter = atraso_intersecoes_veic_h(exp_arcs, flows, stats=stats)
        esperado_inter = 500.0 * (84.375 / 3600.0)
        self.assertAlmostEqual(atraso_inter, esperado_inter, delta=0.02)

        resumo_layer = resumo_to_layer(
            ind, stats, 'base', 'alocacao_bfw',
            atraso_intersecoes_veic_h=atraso_inter,
        )
        meta = ler_resumo(resumo_layer)
        self.assertAlmostEqual(meta['atraso_veic_h'], ind['atraso_veic_h'])
        self.assertAlmostEqual(meta['atraso_intersecoes_veic_h'], atraso_inter)

        # 3) Camada de pontos <tabela>_movimentos com 1 movimento em n1
        mov_layer = movimentos_to_layer(
            exp_arcs, flows, stats=stats, crs='EPSG:31983',
            layer_name='alocacao_bfw_movimentos',
        )
        self.assertTrue(mov_layer.isValid())
        self.assertEqual(mov_layer.name(), 'alocacao_bfw_movimentos')
        self.assertEqual(mov_layer.geometryType(), QgsWkbTypes.PointGeometry)
        self.assertEqual(mov_layer.featureCount(), 1)

        mf = next(mov_layer.getFeatures())
        pt = mf.geometry().asPoint()
        self.assertAlmostEqual(pt.x(), n1[0])
        self.assertAlmostEqual(pt.y(), n1[1])
        self.assertEqual(mf['de_link_id'], 'L1a')
        self.assertEqual(mf['para_link_id'], 'L1b')
        self.assertAlmostEqual(mf['penalidade_s'], 84.375)
        self.assertAlmostEqual(mf['volume'], 500.0, delta=0.5)
        self.assertAlmostEqual(mf['atraso_veic_h'], atraso_inter, places=9)
        self.assertEqual(mf['src_penalidade_s'], 'usuario')

    def test_cruzamento_com_conector_e_semaforo_omite_pontes_de_conector_na_saida(self):
        from desire_lines.traffic.outputs import (
            atraso_intersecoes_veic_h,
            flows_to_layer,
            movimentos_to_layer,
        )

        arcs_base, nos = _cruzamento_4_ramos()
        c = nos['C']
        # Ancora centróide em C para gerar pontes internas movimento='conector'
        net_arcs, conn_arcs, zn, _ = anchor_centroids(
            arcs_base, [(100.0, 99.0), (100.0, 200.0), (100.0, 0.0)], max_dist_m=50.0,
        )
        exp_arcs, avisos = expandir(
            net_arcs + conn_arcs,
            controles={c: 'semaforo'},
            regras=[{'de': 'S', 'para': 'S', 'proibido': True, 'no': c}],
        )
        self.assertEqual(avisos, [])

        g = build_graph(exp_arcs)
        # Demanda de S (zona 2) -> N (zona 1): passa pelo movimento frente S->N (15 s)
        flows, _, stats = assign(
            g, exp_arcs, od_pairs=[(zn[2], zn[1], 360.0)], method='aon',
        )

        # Camada de links tem apenas os 8 arcos reais (sem conectores nem movimentos)
        links_layer = flows_to_layer(exp_arcs, flows, stats=stats, crs='EPSG:31983')
        self.assertEqual(links_layer.featureCount(), len(net_arcs))

        # Camada de movimentos tem exatamente 15 movimentos reais (16 - 1 retorno proibido),
        # sem nenhuma ponte interna movimento='conector'
        mov_layer = movimentos_to_layer(
            exp_arcs, flows, stats=stats, crs='EPSG:31983',
            layer_name='alocacao_aon_movimentos',
        )
        self.assertEqual(mov_layer.featureCount(), 15)
        feats = list(mov_layer.getFeatures())
        self.assertTrue(all(f['movimento'] != CONNECTOR_LINK_ID for f in feats))
        self.assertTrue(all(f['controle'] == 'semaforo' for f in feats))

        # S -> N (frente, 20 s na tabela A3) recebeu 360 veíc/h -> atraso = 360 * 20 / 3600 = 2.0 veíc·h
        f_sn = next(f for f in feats if f['de_link_id'] == 'S' and f['para_link_id'] == 'N')
        self.assertEqual(f_sn['movimento'], 'frente')
        self.assertAlmostEqual(f_sn['penalidade_s'], PENALIDADE_PADRAO_S['semaforo']['frente'])
        self.assertAlmostEqual(f_sn['volume'], 360.0)
        self.assertAlmostEqual(f_sn['atraso_veic_h'], 2.0)
        self.assertEqual(f_sn['src_penalidade_s'], 'padrao')

        self.assertAlmostEqual(
            atraso_intersecoes_veic_h(exp_arcs, flows, stats=stats),
            2.0,
        )


if __name__ == '__main__':
    unittest.main()
