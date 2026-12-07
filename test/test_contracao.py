# coding=utf-8
"""Testes unitários para contração de cadeias de grau 2 (traffic/contracao.py, decisão 8).

Módulo em Python puro: roda sem interface gráfica do QGIS.
"""

import unittest

from desire_lines.traffic import assignment, contracao, graph, network


def _arco(
    arc_id,
    from_node,
    to_node,
    length=100.0,
    t0=0.1,
    capacity=1000.0,
    scope='rodoviario',
    params=None,
    sources=None,
    geometry=None,
    forward=True,
    link_id=None,
):
    """Cria um ``network.Arc`` sintético para testes de contração."""
    return network.Arc(
        arc_id=arc_id,
        link_id=arc_id if link_id is None else link_id,
        from_node=from_node,
        to_node=to_node,
        length=length,
        t0=t0,
        capacity=capacity,
        scope=scope,
        params=dict(params) if params else {},
        sources=dict(sources) if sources else {},
        geometry=list(geometry) if geometry is not None else [from_node, to_node],
        forward=forward,
    )


def _cadeia_mao_unica(
    prefixo,
    nos,
    capacity=1000.0,
    t0_seg=0.5,
    length_seg=500.0,
    params=None,
):
    """Cria uma cadeia direcionada em mão única ao longo de ``nos``."""
    arcos = []
    for i in range(len(nos) - 1):
        u, v = nos[i], nos[i + 1]
        mid = ((u[0] + v[0]) * 0.5, (u[1] + v[1]) * 0.5 + 1.0)
        arcos.append(
            _arco(
                f'{prefixo}_{i}',
                u,
                v,
                length=length_seg,
                t0=t0_seg,
                capacity=capacity,
                params=params,
                geometry=[u, mid, v],
                forward=True,
            )
        )
    return arcos


def _cadeia_mao_dupla(
    prefixo,
    nos,
    cap_fw=1000.0,
    cap_bw=None,
    t0_seg=0.5,
    length_seg=500.0,
    params_fw=None,
    params_bw=None,
):
    """Cria uma cadeia em mão dupla (ida e volta) ao longo de ``nos``."""
    if cap_bw is None:
        cap_bw = cap_fw
    if params_bw is None:
        params_bw = params_fw
    arcos = []
    for i in range(len(nos) - 1):
        u, v = nos[i], nos[i + 1]
        lid = f'{prefixo}_{i}'
        arcos.append(
            _arco(
                (lid, 'fw'),
                u,
                v,
                length=length_seg,
                t0=t0_seg,
                capacity=cap_fw,
                params=params_fw,
                geometry=[u, v],
                forward=True,
                link_id=lid,
            )
        )
        arcos.append(
            _arco(
                (lid, 'bw'),
                v,
                u,
                length=length_seg,
                t0=t0_seg,
                capacity=cap_bw,
                params=params_bw,
                geometry=[v, u],
                forward=False,
                link_id=lid,
            )
        )
    return arcos


class TestContracaoBasica(unittest.TestCase):
    """Soma de length/t0, geometria concatenada, arc_id originais e expandir_fluxos."""

    def test_cadeia_mao_unica_soma_length_t0_geometria_e_originais(self):
        n0, n1, n2, n3 = (0.0, 0.0), (100.0, 0.0), (250.0, 50.0), (400.0, 50.0)
        a0 = _arco('a0', n0, n1, length=100.0, t0=0.10, geometry=[n0, (50.0, 5.0), n1])
        a1 = _arco('a1', n1, n2, length=160.0, t0=0.25, geometry=[n1, (180.0, 20.0), n2])
        a2 = _arco('a2', n2, n3, length=150.0, t0=0.15, geometry=[n2, n3])
        entrada = [a0, a1, a2]

        contraidos, mapa = contracao.contrair(entrada)

        self.assertEqual(len(contraidos), 1)
        self.assertEqual(mapa['n_originais'], 3)
        self.assertEqual(mapa['n_contraidos'], 1)
        self.assertEqual(mapa['nos_removidos'], 2)

        c = contraidos[0]
        self.assertEqual(c.from_node, n0)
        self.assertEqual(c.to_node, n3)
        self.assertAlmostEqual(c.length, 410.0, places=12)
        self.assertAlmostEqual(c.t0, 0.50, places=12)
        self.assertEqual(c.capacity, 1000.0)
        # Geometria concatenada sem duplicar vértices de junção (n1 e n2).
        self.assertEqual(
            c.geometry,
            [n0, (50.0, 5.0), n1, (180.0, 20.0), n2, n3],
        )
        # Lista ordenada dos arc_id originais no arco e no mapa.
        self.assertEqual(c.arcos_originais, ['a0', 'a1', 'a2'])
        self.assertEqual(c.params['arcos_originais'], ['a0', 'a1', 'a2'])
        self.assertEqual(mapa['por_arc_id'][c.arc_id], ['a0', 'a1', 'a2'])
        self.assertEqual(mapa['por_indice'], [[0, 1, 2]])
        for oid in ('a0', 'a1', 'a2'):
            self.assertEqual(mapa['original_para_contraido'][oid], c.arc_id)

        # Os arcos originais não são mutados.
        self.assertEqual(a0.to_node, n1)
        self.assertEqual(a0.length, 100.0)
        self.assertNotIn('arcos_originais', a0.params)

    def test_cadeia_mao_dupla_funde_ambos_sentidos_com_geometria_e_ordem_corretas(self):
        nos = [(0.0, 0.0), (100.0, 0.0), (200.0, 0.0), (300.0, 0.0)]
        # Sentidos opostos podem ter capacidades diferentes entre si, desde que
        # cada sentido seja uniforme ao longo da cadeia.
        arcos = _cadeia_mao_dupla('l', nos, cap_fw=1800.0, cap_bw=900.0, t0_seg=0.2, length_seg=100.0)

        contraidos, mapa = contracao.contrair(arcos)

        self.assertEqual(len(contraidos), 2)
        self.assertEqual(mapa['nos_removidos'], 2)

        por_par = {(a.from_node, a.to_node): a for a in contraidos}
        fw = por_par[(nos[0], nos[-1])]
        bw = por_par[(nos[-1], nos[0])]

        self.assertAlmostEqual(fw.length, 300.0, places=12)
        self.assertAlmostEqual(fw.t0, 0.6, places=12)
        self.assertEqual(fw.capacity, 1800.0)
        self.assertEqual(fw.geometry, nos)
        self.assertEqual(fw.arcos_originais, [('l_0', 'fw'), ('l_1', 'fw'), ('l_2', 'fw')])

        self.assertAlmostEqual(bw.length, 300.0, places=12)
        self.assertAlmostEqual(bw.t0, 0.6, places=12)
        self.assertEqual(bw.capacity, 900.0)
        self.assertEqual(bw.geometry, list(reversed(nos)))
        self.assertEqual(bw.arcos_originais, [('l_2', 'bw'), ('l_1', 'bw'), ('l_0', 'bw')])

    def test_expandir_fluxos_lista_e_dict_e_validacao(self):
        nos = [(0.0, 0.0), (100.0, 0.0), (200.0, 0.0)]
        arcos = _cadeia_mao_dupla('l', nos)
        contraidos, mapa = contracao.contrair(arcos)
        self.assertEqual(len(contraidos), 2)

        # Fluxo por posição: identifica qual arco contraído é fw e qual é bw.
        fluxos_c = [
            123.5 if a.from_node == nos[0] else 456.25
            for a in contraidos
        ]
        fluxos_orig = contracao.expandir_fluxos(fluxos_c, mapa)
        self.assertEqual(len(fluxos_orig), len(arcos))
        for arc, val in zip(arcos, fluxos_orig):
            esperado = 123.5 if arc.forward else 456.25
            self.assertEqual(val, esperado)

        # Fluxo por dict {arc_id_contraido: fluxo}.
        fluxos_dict = {
            a.arc_id: (123.5 if a.from_node == nos[0] else 456.25)
            for a in contraidos
        }
        exp_dict = contracao.expandir_fluxos(fluxos_dict, mapa)
        self.assertEqual(set(exp_dict.keys()), {a.arc_id for a in arcos})
        for arc in arcos:
            esperado = 123.5 if arc.forward else 456.25
            self.assertEqual(exp_dict[arc.arc_id], esperado)

        # Tamanho incompatível levanta ValueError.
        with self.assertRaises(ValueError):
            contracao.expandir_fluxos([1.0], mapa)

    def test_entrada_vazia_e_arc_id_duplicado(self):
        contraidos, mapa = contracao.contrair([])
        self.assertEqual(contraidos, [])
        self.assertEqual(mapa['n_originais'], 0)
        self.assertEqual(mapa['n_contraidos'], 0)
        self.assertEqual(mapa['nos_removidos'], 0)
        self.assertEqual(contracao.expandir_fluxos([], mapa), [])
        self.assertEqual(contracao.expandir_fluxos({}, mapa), {})

        with self.assertRaises(ValueError):
            contracao.contrair([
                _arco('dup', (0.0, 0.0), (1.0, 0.0)),
                _arco('dup', (1.0, 0.0), (2.0, 0.0)),
            ])


class TestCondicoesDecisao8(unittest.TestCase):
    """Só funde quando todas as condições da decisão 8 valem."""

    def test_capacidade_diferente_nao_funde(self):
        n0, n1, n2 = (0.0, 0.0), (100.0, 0.0), (200.0, 0.0)
        arcos = [
            _arco('a0', n0, n1, capacity=1000.0),
            _arco('a1', n1, n2, capacity=1500.0),
        ]
        contraidos, mapa = contracao.contrair(arcos)
        self.assertEqual(len(contraidos), 2)
        self.assertEqual(mapa['nos_removidos'], 0)
        self.assertEqual([a.arc_id for a in contraidos], ['a0', 'a1'])

    def test_vdf_akcelik_nao_funde(self):
        n0, n1, n2 = (0.0, 0.0), (100.0, 0.0), (200.0, 0.0)
        # Ambos Akçelik -> não funde (atraso aditivo, não linear em t0).
        arcos_ak = [
            _arco('a0', n0, n1, params={'funcao_atraso': 'akcelik', 'akcelik_j': 0.2, 'akcelik_t': 1.0}),
            _arco('a1', n1, n2, params={'funcao_atraso': 'Akçelik', 'akcelik_j': 0.2, 'akcelik_t': 1.0}),
        ]
        contraidos, mapa = contracao.contrair(arcos_ak)
        self.assertEqual(len(contraidos), 2)
        self.assertEqual(mapa['nos_removidos'], 0)

        # Um BPR e um Akçelik -> também não funde.
        arcos_misto = [
            _arco('b0', n0, n1, params={'funcao_atraso': 'bpr'}),
            _arco('b1', n1, n2, params={'funcao_atraso': 'akcelik'}),
        ]
        contraidos2, mapa2 = contracao.contrair(arcos_misto)
        self.assertEqual(len(contraidos2), 2)
        self.assertEqual(mapa2['nos_removidos'], 0)

    def test_vdf_parametros_ou_funcao_diferentes_nao_fundem_mas_conica_igual_funde(self):
        n0, n1, n2 = (0.0, 0.0), (100.0, 0.0), (200.0, 0.0)

        # BPR com alpha diferente -> não funde.
        c1, _ = contracao.contrair([
            _arco('a0', n0, n1, params={'bpr_alpha': 0.15, 'bpr_beta': 4.0}),
            _arco('a1', n1, n2, params={'bpr_alpha': 0.25, 'bpr_beta': 4.0}),
        ])
        self.assertEqual(len(c1), 2)

        # BPR com beta diferente -> não funde.
        c2, _ = contracao.contrair([
            _arco('a0', n0, n1, params={'bpr_alpha': 0.15, 'bpr_beta': 4.0}),
            _arco('a1', n1, n2, params={'bpr_alpha': 0.15, 'bpr_beta': 3.0}),
        ])
        self.assertEqual(len(c2), 2)

        # BPR explícito vs herdado do global -> não funde (pode divergir sob alpha/beta globais).
        c3, _ = contracao.contrair([
            _arco('a0', n0, n1, params={}),
            _arco('a1', n1, n2, params={'bpr_alpha': 0.15, 'bpr_beta': 4.0}),
        ])
        self.assertEqual(len(c3), 2)

        # BPR vs cônica -> não funde.
        c4, _ = contracao.contrair([
            _arco('a0', n0, n1, params={'funcao_atraso': 'bpr'}),
            _arco('a1', n1, n2, params={'funcao_atraso': 'conica'}),
        ])
        self.assertEqual(len(c4), 2)

        # Cônica com conica_alpha diferente -> não funde.
        c5, _ = contracao.contrair([
            _arco('a0', n0, n1, params={'funcao_atraso': 'conica', 'conica_alpha': 3.0}),
            _arco('a1', n1, n2, params={'funcao_atraso': 'conica', 'conica_alpha': 5.0}),
        ])
        self.assertEqual(len(c5), 2)

        # Cônica com mesmo conica_alpha (explícito vs padrão 4.0) -> funde!
        c6, mapa6 = contracao.contrair([
            _arco('a0', n0, n1, t0=0.3, params={'funcao_atraso': 'cônica'}),
            _arco('a1', n1, n2, t0=0.7, params={'funcao_atraso': 'conica', 'conica_alpha': 4.0}),
        ])
        self.assertEqual(len(c6), 1)
        self.assertEqual(mapa6['nos_removidos'], 1)
        self.assertAlmostEqual(c6[0].t0, 1.0, places=12)

    def test_arco_virtual_conector_e_movimento_nao_funde(self):
        n0, n1, n2 = (0.0, 0.0), (100.0, 0.0), (200.0, 0.0)
        z0 = (network.CONNECTOR_LINK_ID, 0)

        # Conector + arco real no mesmo nó de grau 2 -> não funde.
        c_con, m_con = contracao.contrair([
            _arco('c0', z0, n1, scope=network.CONNECTOR_LINK_ID, link_id=network.CONNECTOR_LINK_ID),
            _arco('r0', n1, n2, scope='rodoviario'),
        ])
        self.assertEqual(len(c_con), 2)
        self.assertEqual(m_con['nos_removidos'], 0)

        # Arco virtual de movimento + arco real -> não funde.
        c_mov, m_mov = contracao.contrair([
            _arco('m0', n0, n1, scope=network.MOVIMENTO_SCOPE, link_id=network.MOVIMENTO_SCOPE),
            _arco('r0', n1, n2, scope='urbano'),
        ])
        self.assertEqual(len(c_mov), 2)
        self.assertEqual(m_mov['nos_removidos'], 0)

        # Dois arcos virtuais em série -> também não funde.
        c_vv, m_vv = contracao.contrair([
            _arco('m0', n0, n1, scope=network.MOVIMENTO_SCOPE, link_id=network.MOVIMENTO_SCOPE),
            _arco('m1', n1, n2, scope=network.MOVIMENTO_SCOPE, link_id=network.MOVIMENTO_SCOPE),
        ])
        self.assertEqual(len(c_vv), 2)
        self.assertEqual(m_vv['nos_removidos'], 0)

    def test_no_protegido_e_arco_protegido_nao_fundem(self):
        nos = [(0.0, 0.0), (100.0, 0.0), (200.0, 0.0), (300.0, 0.0)]
        arcos = _cadeia_mao_unica('c', nos)

        # Protege apenas o nó intermediário nos[1]: nos[2] continua contraindo.
        c_no, m_no = contracao.contrair(arcos, nos_protegidos=[nos[1]])
        self.assertEqual(len(c_no), 2)
        self.assertEqual(m_no['nos_removidos'], 1)
        self.assertEqual(c_no[0].arc_id, 'c_0')
        self.assertEqual(c_no[0].to_node, nos[1])
        self.assertEqual(c_no[1].from_node, nos[1])
        self.assertEqual(c_no[1].to_node, nos[3])
        self.assertEqual(c_no[1].arcos_originais, ['c_1', 'c_2'])

        # Protege o arco do meio por arc_id: nenhum nó adjacente contrai.
        c_arc, m_arc = contracao.contrair(arcos, arcos_protegidos=['c_1'])
        self.assertEqual(len(c_arc), 3)
        self.assertEqual(m_arc['nos_removidos'], 0)

        # Protege o primeiro arco passando o próprio objeto Arc: c_1 + c_2 fundem.
        c_obj, m_obj = contracao.contrair(arcos, arcos_protegidos=[arcos[0]])
        self.assertEqual(len(c_obj), 2)
        self.assertEqual(m_obj['nos_removidos'], 1)
        self.assertEqual(c_obj[0].arc_id, 'c_0')
        self.assertEqual(c_obj[1].arcos_originais, ['c_1', 'c_2'])

    def test_bifurcacao_confluencia_paralelos_transicao_e_ponta_solta_nao_fundem(self):
        n0, n1, n2, n3 = (0.0, 0.0), (100.0, 0.0), (200.0, 50.0), (200.0, -50.0)

        # Bifurcação em T: n0 -> n1 -> n2 e n1 -> n3.
        c_bif, m_bif = contracao.contrair([
            _arco('a0', n0, n1),
            _arco('a1', n1, n2),
            _arco('a2', n1, n3),
        ])
        self.assertEqual(len(c_bif), 3)
        self.assertEqual(m_bif['nos_removidos'], 0)

        # Confluência: n0 -> n1, n3 -> n1, n1 -> n2.
        c_conf, m_conf = contracao.contrair([
            _arco('a0', n0, n1),
            _arco('a1', n3, n1),
            _arco('a2', n1, n2),
        ])
        self.assertEqual(len(c_conf), 3)
        self.assertEqual(m_conf['nos_removidos'], 0)

        # Arcos paralelos entre n0 e n1 seguidos por n1 -> n2.
        c_par, m_par = contracao.contrair([
            _arco('p0', n0, n1),
            _arco('p1', n0, n1),
            _arco('p2', n1, n2),
        ])
        self.assertEqual(len(c_par), 3)
        self.assertEqual(m_par['nos_removidos'], 0)

        # Transição mão única <-> mão dupla em n1 (in_n0=1, out_n2=1, in_n2=1, out_n0=0).
        c_tr, m_tr = contracao.contrair([
            _arco('t0', n0, n1),
            _arco('t1', n1, n2),
            _arco('t2', n2, n1),
        ])
        self.assertEqual(len(c_tr), 3)
        self.assertEqual(m_tr['nos_removidos'], 0)

        # Ponta solta mão dupla n0 <-> n1 (apenas 1 vizinho).
        c_dead, m_dead = contracao.contrair([
            _arco('d0', n0, n1),
            _arco('d1', n1, n0),
        ])
        self.assertEqual(len(c_dead), 2)
        self.assertEqual(m_dead['nos_removidos'], 0)

        # Auto-laço em n1 impede contração de n1.
        c_loop, m_loop = contracao.contrair([
            _arco('l0', n0, n1),
            _arco('l1', n1, n2),
            _arco('self', n1, n1),
        ])
        self.assertEqual(len(c_loop), 3)
        self.assertEqual(m_loop['nos_removidos'], 0)

    def test_ciclo_puro_nao_cria_autolaco_nem_perde_arcos(self):
        n0, n1, n2, n3 = (0.0, 0.0), (100.0, 0.0), (100.0, 100.0), (0.0, 100.0)
        arcos = [
            _arco('e0', n0, n1, length=100.0, t0=1.0),
            _arco('e1', n1, n2, length=100.0, t0=1.0),
            _arco('e2', n2, n3, length=100.0, t0=1.0),
            _arco('e3', n3, n0, length=100.0, t0=1.0),
        ]
        contraidos, mapa = contracao.contrair(arcos)

        # Para em 2 arcos (sem auto-laços), cobrindo exatamente os 4 arcos originais.
        self.assertEqual(len(contraidos), 2)
        for arc in contraidos:
            self.assertNotEqual(arc.from_node, arc.to_node)
        self.assertAlmostEqual(sum(a.t0 for a in contraidos), 4.0, places=12)
        self.assertAlmostEqual(sum(a.length for a in contraidos), 400.0, places=12)
        cobertos = [oid for ids in mapa['por_arc_id'].values() for oid in ids]
        self.assertEqual(sorted(cobertos), ['e0', 'e1', 'e2', 'e3'])

    def test_contracao_em_cascata_em_pista_dupla_assimetrica(self):
        # x <-> u, u -> w -> z (com nó intermediário w) e z -> u (direto).
        # Ao contrair w, u passa a ter exatamente 2 vizinhos {x, z} em mão dupla
        # e também contrai na fila de trabalho.
        x, u, w, z = (0.0, 0.0), (100.0, 0.0), (150.0, 10.0), (200.0, 0.0)
        arcos = [
            _arco('xu', x, u, length=100.0, t0=1.0),
            _arco('ux', u, x, length=100.0, t0=1.0),
            _arco('uw', u, w, length=60.0, t0=0.6),
            _arco('wz', w, z, length=60.0, t0=0.6),
            _arco('zu', z, u, length=100.0, t0=1.0),
        ]
        contraidos, mapa = contracao.contrair(arcos)

        self.assertEqual(len(contraidos), 2)
        self.assertEqual(mapa['nos_removidos'], 2)
        por_par = {(a.from_node, a.to_node): a for a in contraidos}
        self.assertEqual(por_par[(x, z)].arcos_originais, ['xu', 'uw', 'wz'])
        self.assertAlmostEqual(por_par[(x, z)].t0, 2.2, places=12)
        self.assertEqual(por_par[(z, x)].arcos_originais, ['zu', 'ux'])
        self.assertAlmostEqual(por_par[(z, x)].t0, 2.0, places=12)


class TestEquivalenciaAlocacao(unittest.TestCase):
    """Fluxos AoN e BFW por arco original iguais com e sem contração."""

    def _montar_rede_mista(self, vdf_params=None):
        """Rede com cadeias de grau 2 em mão única e dupla, rotas concorrentes e conectores.

        Topologia entre interseções A(0,0), B(500,0), C(1000,0), D(500,500), E(500,-500):
        - Corredor central A <-> B <-> C em mão dupla (4 segmentos por trecho, grau 2)
        - Ramo norte A -> D -> C em mão única (3 segmentos por trecho, grau 2)
        - Ramo sul A <-> E <-> C em mão dupla (3 segmentos por trecho, grau 2)
        - Ligação transversal B <-> D em mão dupla (2 segmentos, sendo um trecho com
          capacidade distinta para exercitar preservação parcial)
        - Bypass curto E -> B em mão única (2 segmentos, grau 2)
        """
        a = (0.0, 0.0)
        b = (500.0, 0.0)
        c = (1000.0, 0.0)
        d = (500.0, 500.0)
        e = (500.0, -500.0)

        arcos = []
        # A <-> B (4 segmentos mão dupla, cap 1000)
        nos_ab = [(i * 125.0, 0.0) for i in range(5)]
        arcos.extend(_cadeia_mao_dupla('ab', nos_ab, cap_fw=1000.0, cap_bw=1000.0,
                                       t0_seg=0.4, length_seg=125.0, params_fw=vdf_params))
        # B <-> C (4 segmentos mão dupla, cap 1000)
        nos_bc = [(500.0 + i * 125.0, 0.0) for i in range(5)]
        arcos.extend(_cadeia_mao_dupla('bc', nos_bc, cap_fw=1000.0, cap_bw=1000.0,
                                       t0_seg=0.45, length_seg=125.0, params_fw=vdf_params))
        # A -> D (3 segmentos mão única, cap 800)
        nos_ad = [a, (160.0, 170.0), (330.0, 340.0), d]
        arcos.extend(_cadeia_mao_unica('ad', nos_ad, capacity=800.0,
                                       t0_seg=0.65, length_seg=240.0, params=vdf_params))
        # D -> C (3 segmentos mão única, cap 800)
        nos_dc = [d, (660.0, 340.0), (830.0, 170.0), c]
        arcos.extend(_cadeia_mao_unica('dc', nos_dc, capacity=800.0,
                                       t0_seg=0.70, length_seg=240.0, params=vdf_params))
        # A <-> E (3 segmentos mão dupla, cap 900 ida / 750 volta)
        nos_ae = [a, (160.0, -170.0), (330.0, -340.0), e]
        arcos.extend(_cadeia_mao_dupla('ae', nos_ae, cap_fw=900.0, cap_bw=750.0,
                                       t0_seg=0.60, length_seg=240.0, params_fw=vdf_params))
        # E <-> C (3 segmentos mão dupla, cap 900 ida / 750 volta)
        nos_ec = [e, (660.0, -340.0), (830.0, -170.0), c]
        arcos.extend(_cadeia_mao_dupla('ec', nos_ec, cap_fw=900.0, cap_bw=750.0,
                                       t0_seg=0.62, length_seg=240.0, params_fw=vdf_params))
        # B <-> D (2 segmentos com capacidades diferentes no meio -> não funde!)
        mid_bd = (500.0, 250.0)
        arcos.extend(_cadeia_mao_dupla('bd0', [b, mid_bd], cap_fw=600.0, cap_bw=600.0,
                                       t0_seg=0.5, length_seg=250.0, params_fw=vdf_params))
        arcos.extend(_cadeia_mao_dupla('bd1', [mid_bd, d], cap_fw=1200.0, cap_bw=1200.0,
                                       t0_seg=0.5, length_seg=250.0, params_fw=vdf_params))
        # E -> B (2 segmentos mão única, cap 700)
        nos_eb = [e, (500.0, -250.0), b]
        arcos.extend(_cadeia_mao_unica('eb', nos_eb, capacity=700.0,
                                       t0_seg=0.55, length_seg=250.0, params=vdf_params))

        # Ancoragem de 4 zonas com conectores virtuais.
        centroides = [(-10.0, 0.0), (1010.0, 0.0), (500.0, 510.0), (500.0, -510.0)]
        net_arcs, conn_arcs, zone_node, report = network.anchor_centroids(
            arcos, centroides, max_dist_m=100.0
        )
        self.assertEqual(report['unconnected'], [])
        todos_arcos = net_arcs + conn_arcs

        # Demandas altas o suficiente para provocar congestionamento e divisão de rotas no BFW.
        od_pairs = [
            (0, 1, 2200.0),
            (1, 0, 1500.0),
            (0, 2, 700.0),
            (3, 1, 900.0),
            (3, 2, 600.0),
            (1, 3, 800.0),
        ]
        return todos_arcos, od_pairs, zone_node

    def _comparar_aon_e_bfw(self, todos_arcos, od_pairs, zone_node,
                            nos_protegidos=(), arcos_protegidos=()):
        arcos_c, mapa = contracao.contrair(
            todos_arcos,
            nos_protegidos=nos_protegidos,
            arcos_protegidos=arcos_protegidos,
        )
        self.assertLess(len(arcos_c), len(todos_arcos))
        self.assertGreater(mapa['nos_removidos'], 0)

        g_orig = graph.build_graph(todos_arcos)
        g_c = graph.build_graph(arcos_c)

        # 1. AoN — tolerância 1e-9 por arco original.
        f_orig_aon, _, st_orig_aon = assignment.assign(
            g_orig, todos_arcos, od_pairs, method='aon', zone_node=zone_node
        )
        f_c_aon, _, st_c_aon = assignment.assign(
            g_c, arcos_c, od_pairs, method='aon', zone_node=zone_node
        )
        f_exp_aon = contracao.expandir_fluxos(f_c_aon, mapa)

        self.assertEqual(st_orig_aon['allocated'], st_c_aon['allocated'])
        self.assertEqual(st_orig_aon['unreachable'], 0)
        self.assertEqual(len(f_exp_aon), len(f_orig_aon))
        max_diff_aon = max(abs(a - b) for a, b in zip(f_orig_aon, f_exp_aon))
        self.assertLessEqual(
            max_diff_aon,
            1e-9,
            f"Divergência no AoN acima de 1e-9: max_diff={max_diff_aon}",
        )

        # 2. BFW — tolerância 1e-6 por arco original.
        f_orig_bfw, hist_orig, st_orig_bfw = assignment.assign(
            g_orig, todos_arcos, od_pairs, method='bfw',
            zone_node=zone_node, max_iter=150, gap_tol=1e-6,
        )
        f_c_bfw, hist_c, st_c_bfw = assignment.assign(
            g_c, arcos_c, od_pairs, method='bfw',
            zone_node=zone_node, max_iter=150, gap_tol=1e-6,
        )
        f_exp_bfw = contracao.expandir_fluxos(f_c_bfw, mapa)

        self.assertEqual(st_orig_bfw['allocated'], st_c_bfw['allocated'])
        self.assertEqual(len(f_exp_bfw), len(f_orig_bfw))
        max_diff_bfw = max(abs(a - b) for a, b in zip(f_orig_bfw, f_exp_bfw))
        self.assertLessEqual(
            max_diff_bfw,
            1e-6,
            f"Divergência no BFW acima de 1e-6: max_diff={max_diff_bfw} "
            f"(iters orig={len(hist_orig)}, contr={len(hist_c)})",
        )
        # Garante que o BFW realmente repartiu o fluxo entre múltiplas rotas.
        self.assertGreater(max(f_orig_bfw), 0.0)
        self.assertGreater(len(hist_orig), 2)

    def test_aon_e_bfw_iguais_bpr_rede_mista_mao_unica_e_dupla(self):
        todos_arcos, od_pairs, zone_node = self._montar_rede_mista(vdf_params=None)
        self._comparar_aon_e_bfw(todos_arcos, od_pairs, zone_node)

    def test_aon_e_bfw_iguais_conica_rede_mista_mao_unica_e_dupla(self):
        todos_arcos, od_pairs, zone_node = self._montar_rede_mista(
            vdf_params={'funcao_atraso': 'conica', 'conica_alpha': 4.0}
        )
        self._comparar_aon_e_bfw(todos_arcos, od_pairs, zone_node)

    def test_aon_e_bfw_iguais_com_nos_e_arcos_protegidos_e_ramo_akcelik(self):
        todos_arcos, od_pairs, zone_node = self._montar_rede_mista(vdf_params=None)
        # Adiciona ramo paralelo A -> C com Akçelik (não deve contrair, mas deve manter exatidão).
        ak_params = {'funcao_atraso': 'akcelik', 'akcelik_j': 0.4, 'akcelik_t': 1.0}
        ramo_ak = _cadeia_mao_unica(
            'ak',
            [(0.0, 0.0), (333.0, 250.0), (666.0, 250.0), (1000.0, 0.0)],
            capacity=750.0,
            t0_seg=0.6,
            length_seg=360.0,
            params=ak_params,
        )
        todos_arcos = todos_arcos + ramo_ak

        arcos_c, mapa = contracao.contrair(
            todos_arcos,
            nos_protegidos=[(250.0, 0.0)],
            arcos_protegidos=[('ec_1', 'fw')],
        )
        ids_c = {a.arc_id for a in arcos_c}
        # Os 3 arcos Akçelik e o arco protegido permaneceram intactos.
        for aid in ('ak_0', 'ak_1', 'ak_2', ('ec_1', 'fw')):
            self.assertIn(aid, ids_c)

        self._comparar_aon_e_bfw(
            todos_arcos,
            od_pairs,
            zone_node,
            nos_protegidos=[(250.0, 0.0)],
            arcos_protegidos=[('ec_1', 'fw')],
        )

    def test_aon_e_bfw_iguais_sem_conectores_protegendo_nos_od(self):
        # Roteamento direto sobre nós da malha (sem conectores): nós OD protegidos.
        n0, n1, n2, n3 = (0.0, 0.0), (100.0, 0.0), (200.0, 0.0), (300.0, 0.0)
        m1, m2 = (100.0, 100.0), (200.0, 100.0)
        arcos = (
            _cadeia_mao_dupla('sul', [n0, n1, n2, n3], cap_fw=600.0, t0_seg=0.4)
            + _cadeia_mao_unica('norte', [n0, m1, m2, n3], capacity=500.0, t0_seg=0.5)
        )
        od_pairs = [(n0, n3, 1200.0), (n3, n0, 400.0)]
        self._comparar_aon_e_bfw(
            arcos, od_pairs, zone_node=None, nos_protegidos=[n0, n3]
        )


if __name__ == '__main__':
    unittest.main()
