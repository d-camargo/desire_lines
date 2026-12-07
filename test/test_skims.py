# coding=utf-8
"""Testes unitários para o núcleo puro de skims (skims.py — D1)."""

import ast
import unittest

from desire_lines.traffic import skims
from desire_lines.traffic.assignment import assign, bpr_time
from desire_lines.traffic.graph import build_graph
from desire_lines.traffic.network import (
    CONNECTOR_CAPACITY_VPH,
    CONNECTOR_LINK_ID,
    Arc,
)
from desire_lines.traffic.skims import calcular_skims, custos_equilibrio
from test.test_sioux_falls_ue import load_links_as_arcs, load_trips


def _make_arc(
    arc_id,
    link_id,
    from_node,
    to_node,
    length,
    t0,
    capacity,
    scope='rodoviario',
    params=None,
    forward=True,
):
    """Cria um network.Arc mínimo para os testes em rede pequena."""
    return Arc(
        arc_id=arc_id,
        link_id=link_id,
        from_node=from_node,
        to_node=to_node,
        length=length,
        t0=t0,
        capacity=capacity,
        scope=scope,
        params=params or {},
        sources={},
        geometry=[from_node, to_node],
        forward=forward,
    )


class _ArcStub(object):
    """Stub mínimo compatível com Graph/skims sem herdar de network.Arc."""

    def __init__(self, arc_id, from_node, to_node, t0, length, capacity, params=None):
        self.arc_id = arc_id
        self.from_node = from_node
        self.to_node = to_node
        self.t0 = t0
        self.length = length
        self.capacity = capacity
        self.params = params or {}


def _build_small_network(include_d=False):
    """Monta uma rede de 3 zonas (A, B, C) com nós virtuais próprios.

    Topologia viária (mão dupla):
    - Direta A <-> C: 12 km, t0 = 12 min, cap = 100 veíc/h (congestiona fácil)
    - Alternativa A <-> B <-> C: cada trecho 10 km, t0 = 10 min, cap = 1000 veíc/h
    Conectores de centróide (ida e volta):
    - Cada zona tem nó virtual (CONNECTOR_LINK_ID, zona) ligado à âncora
      correspondente com length = 500 m, t0 = 0.6 min, cap = CONNECTOR_CAPACITY_VPH.
    Se ``include_d=True``, acrescenta a zona 'D' em componente desconexo.
    """
    nA = (0.0, 0.0)
    nB = (10.0, 0.0)
    nC = (20.0, 0.0)

    vA = (CONNECTOR_LINK_ID, 'A')
    vB = (CONNECTOR_LINK_ID, 'B')
    vC = (CONNECTOR_LINK_ID, 'C')

    arcs = [
        # Conectores de centróide (índices 0..5)
        _make_arc('cA_out', CONNECTOR_LINK_ID, vA, nA, 500.0, 0.6, CONNECTOR_CAPACITY_VPH, CONNECTOR_LINK_ID),
        _make_arc('cA_in', CONNECTOR_LINK_ID, nA, vA, 500.0, 0.6, CONNECTOR_CAPACITY_VPH, CONNECTOR_LINK_ID, forward=False),
        _make_arc('cB_out', CONNECTOR_LINK_ID, vB, nB, 500.0, 0.6, CONNECTOR_CAPACITY_VPH, CONNECTOR_LINK_ID),
        _make_arc('cB_in', CONNECTOR_LINK_ID, nB, vB, 500.0, 0.6, CONNECTOR_CAPACITY_VPH, CONNECTOR_LINK_ID, forward=False),
        _make_arc('cC_out', CONNECTOR_LINK_ID, vC, nC, 500.0, 0.6, CONNECTOR_CAPACITY_VPH, CONNECTOR_LINK_ID),
        _make_arc('cC_in', CONNECTOR_LINK_ID, nC, vC, 500.0, 0.6, CONNECTOR_CAPACITY_VPH, CONNECTOR_LINK_ID, forward=False),
        # Rota direta A <-> C (índices 6, 7)
        _make_arc('AC_dir', 'L_AC', nA, nC, 12000.0, 12.0, 100.0),
        _make_arc('CA_dir', 'L_AC', nC, nA, 12000.0, 12.0, 100.0, forward=False),
        # Rota alternativa A <-> B <-> C (índices 8..11)
        _make_arc('AB', 'L_AB', nA, nB, 10000.0, 10.0, 1000.0),
        _make_arc('BA', 'L_AB', nB, nA, 10000.0, 10.0, 1000.0, forward=False),
        _make_arc('BC', 'L_BC', nB, nC, 10000.0, 10.0, 1000.0),
        _make_arc('CB', 'L_BC', nC, nB, 10000.0, 10.0, 1000.0, forward=False),
    ]
    zone_node = {'A': vA, 'B': vB, 'C': vC}

    if include_d:
        nD = (100.0, 100.0)
        vD = (CONNECTOR_LINK_ID, 'D')
        arcs.extend([
            _make_arc('cD_out', CONNECTOR_LINK_ID, vD, nD, 500.0, 0.6, CONNECTOR_CAPACITY_VPH, CONNECTOR_LINK_ID),
            _make_arc('cD_in', CONNECTOR_LINK_ID, nD, vD, 500.0, 0.6, CONNECTOR_CAPACITY_VPH, CONNECTOR_LINK_ID, forward=False),
        ])
        zone_node['D'] = vD

    return build_graph(arcs), arcs, zone_node


class TestSemQgis(unittest.TestCase):
    """Garante que skims.py é Python puro e não importa nem menciona qgis (D1)."""

    def test_skims_nao_contem_qgis(self):
        with open(skims.__file__, 'r', encoding='utf-8') as f:
            conteudo = f.read()

        self.assertNotIn('qgis', conteudo.lower())

        tree = ast.parse(conteudo)
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    self.assertFalse(alias.name.startswith('qgis'))
            elif isinstance(node, ast.ImportFrom):
                if node.module:
                    self.assertFalse(node.module.startswith('qgis'))

    def test_exports_em_all(self):
        self.assertIn('custos_equilibrio', skims.__all__)
        self.assertIn('calcular_skims', skims.__all__)


class TestSkimsRedePequena(unittest.TestCase):
    """Testes em rede pequena montada à mão (D1, itens a..e)."""

    def test_a_congestionamento_troca_rota_e_bate_com_conta_a_mao(self):
        """(a) Rota mais curta em t0 congestiona -> skim troca para alternativa."""
        graph, arcs, zone_node = _build_small_network()
        flows = [0.0] * len(arcs)
        # Congestiona AC_dir (índice 6): v=300, c=100 -> t = 12*(1 + 0.15*3^4) = 157.8 min
        flows[6] = 300.0
        # Fluxo moderado em AB (índice 8): v=500, c=1000 -> t = 10*(1 + 0.15*0.5^4) = 10.09375 min
        flows[8] = 500.0

        custos = custos_equilibrio(arcs, flows, method='bfw')
        self.assertAlmostEqual(custos[6], 157.8, delta=1e-9)
        self.assertAlmostEqual(custos[8], 10.09375, delta=1e-9)

        linhas, resumo = calcular_skims(graph, custos, zone_node)
        por_par = {(o, d): (th, tlh, dk, alc) for o, d, th, tlh, dk, alc in linhas}

        # A -> C deve abandonar a direta (159.0 min) e ir via B:
        # tempo = (0.6 + 10.09375 + 10.0 + 0.6) / 60 = 21.29375 / 60 h
        # tempo_livre (mesmo caminho) = (0.6 + 10.0 + 10.0 + 0.6) / 60 = 21.2 / 60 h
        # dist (com conectores) = (500 + 10000 + 10000 + 500) / 1000 = 21.0 km
        th, tlh, dk, alc = por_par[('A', 'C')]
        self.assertEqual(alc, 1)
        self.assertAlmostEqual(th, 21.29375 / 60.0, delta=1e-9)
        self.assertAlmostEqual(tlh, 21.2 / 60.0, delta=1e-9)
        self.assertAlmostEqual(dk, 21.0, delta=1e-9)

        # A -> B passa pelo arco AB congestionado:
        th_ab, tlh_ab, dk_ab, alc_ab = por_par[('A', 'B')]
        self.assertEqual(alc_ab, 1)
        self.assertAlmostEqual(th_ab, 11.29375 / 60.0, delta=1e-9)
        self.assertAlmostEqual(tlh_ab, 11.2 / 60.0, delta=1e-9)
        self.assertAlmostEqual(dk_ab, 11.0, delta=1e-9)

        # C -> A (sentido reverso sem fluxo) segue pela direta:
        # tempo = tempo_livre = (0.6 + 12.0 + 0.6) / 60 = 13.2 / 60 h, dist = 13.0 km
        th_ca, tlh_ca, dk_ca, alc_ca = por_par[('C', 'A')]
        self.assertEqual(alc_ca, 1)
        self.assertAlmostEqual(th_ca, 13.2 / 60.0, delta=1e-9)
        self.assertAlmostEqual(tlh_ca, 13.2 / 60.0, delta=1e-9)
        self.assertAlmostEqual(dk_ca, 13.0, delta=1e-9)

        self.assertEqual(resumo, {'pares': 6, 'inalcancaveis': 0})

    def test_b_metodo_aon_tempo_igual_a_tempo_livre(self):
        """(b) method='aon' ignora fluxos e produz tempo_h == tempo_livre_h."""
        graph, arcs, zone_node = _build_small_network()
        flows = [0.0] * len(arcs)
        flows[6] = 300.0
        flows[8] = 500.0

        custos = custos_equilibrio(arcs, flows, method='aon')
        linhas, resumo = calcular_skims(graph, custos, zone_node)
        por_par = {(o, d): (th, tlh, dk, alc) for o, d, th, tlh, dk, alc in linhas}

        self.assertEqual(resumo, {'pares': 6, 'inalcancaveis': 0})
        for o, d, th, tlh, dk, alc in linhas:
            self.assertEqual(alc, 1)
            self.assertEqual(th, tlh)

        # Em AoN, A -> C usa a rota direta (13.2 min = 0.22 h, 13.0 km)
        th, tlh, dk, _alc = por_par[('A', 'C')]
        self.assertAlmostEqual(th, 13.2 / 60.0, delta=1e-9)
        self.assertAlmostEqual(tlh, 13.2 / 60.0, delta=1e-9)
        self.assertAlmostEqual(dk, 13.0, delta=1e-9)

    def test_c_zona_d_desconexa_marcada_inalcancavel(self):
        """(c) Zona D desconexa -> None nos três valores, alcancavel == 0 e resumo confere."""
        graph, arcs, zone_node = _build_small_network(include_d=True)
        custos = custos_equilibrio(arcs, [0.0] * len(arcs), method='msa')

        linhas, resumo = calcular_skims(graph, custos, zone_node)

        # 4 zonas -> 4 * 3 = 12 pares; 6 envolvem D (3 saindo + 3 chegando)
        self.assertEqual(len(linhas), 12)
        self.assertEqual(resumo, {'pares': 12, 'inalcancaveis': 6})

        for o, d, th, tlh, dk, alc in linhas:
            if o == 'D' or d == 'D':
                self.assertIsNone(th)
                self.assertIsNone(tlh)
                self.assertIsNone(dk)
                self.assertEqual(alc, 0)
            else:
                self.assertIsNotNone(th)
                self.assertIsNotNone(tlh)
                self.assertIsNotNone(dk)
                self.assertEqual(alc, 1)

    def test_c_zona_sem_no_ou_no_fora_do_grafo_inalcancavel(self):
        """Zonas ausentes de zone_node ou com nó fora do grafo são marcadas como inalcançáveis."""
        graph, arcs, zone_node = _build_small_network()
        zone_node_ext = dict(zone_node)
        zone_node_ext['E'] = (CONNECTOR_LINK_ID, 'E')  # nó não existe no grafo
        custos = custos_equilibrio(arcs, [0.0] * len(arcs), method='aon')

        linhas, resumo = calcular_skims(
            graph, custos, zone_node_ext, zonas=['A', 'B', 'E', 'F']
        )
        # 4 zonas -> 12 pares; apenas A<->B (2 pares) são alcançáveis -> 10 inalcançáveis
        self.assertEqual(len(linhas), 12)
        self.assertEqual(resumo, {'pares': 12, 'inalcancaveis': 10})
        for o, d, th, tlh, dk, alc in linhas:
            if {o, d} == {'A', 'B'}:
                self.assertEqual(alc, 1)
                self.assertIsNotNone(th)
            else:
                self.assertEqual(alc, 0)
                self.assertIsNone(th)
                self.assertIsNone(tlh)
                self.assertIsNone(dk)

    def test_d_diagonal_ausente_e_contagem_n_vezes_n_menos_1(self):
        """(d) Diagonal ausente e len(linhas) == n * (n - 1)."""
        for include_d, n in ((False, 3), (True, 4)):
            graph, arcs, zone_node = _build_small_network(include_d=include_d)
            custos = custos_equilibrio(arcs, [0.0] * len(arcs), method='aon')
            linhas, resumo = calcular_skims(graph, custos, zone_node)

            self.assertEqual(len(linhas), n * (n - 1))
            self.assertEqual(resumo['pares'], n * (n - 1))
            self.assertTrue(all(o != d for o, d, *_ in linhas))

    def test_e_ids_mistos_int_e_str_ordenados_int_antes_de_str(self):
        """(e) Ids mistos int/str são ordenados int antes de str, em ordem natural."""
        # Stubs mínimos em cadeia linear: 1 <-> 2 <-> 10 <-> '10' <-> 'A' <-> 'B'
        # Nós virtuais numerados como em anchor_centroids; chaves de zone_node mistas.
        ordem_esperada = [1, 2, 10, '10', 'A', 'B']
        no_por_zona = {z: (CONNECTOR_LINK_ID, idx) for idx, z in enumerate(ordem_esperada)}
        stubs = []
        for idx in range(len(ordem_esperada) - 1):
            n1 = no_por_zona[ordem_esperada[idx]]
            n2 = no_por_zona[ordem_esperada[idx + 1]]
            stubs.append(_ArcStub(f'f_{idx}', n1, n2, 6.0, 6000.0, 1000.0))
            stubs.append(_ArcStub(f'r_{idx}', n2, n1, 6.0, 6000.0, 1000.0))

        # Insere em zone_node fora de ordem intencionalmente
        zone_node = {
            'B': no_por_zona['B'],
            10: no_por_zona[10],
            'A': no_por_zona['A'],
            2: no_por_zona[2],
            '10': no_por_zona['10'],
            1: no_por_zona[1],
        }
        graph = build_graph(stubs)
        custos = custos_equilibrio(stubs, [0.0] * len(stubs), method='bfw')
        linhas, resumo = calcular_skims(graph, custos, zone_node)

        pares_esperados = [
            (o, d)
            for o in ordem_esperada
            for d in ordem_esperada
            if o != d
        ]
        pares_obtidos = [(o, d) for o, d, *_ in linhas]
        self.assertEqual(pares_obtidos, pares_esperados)
        self.assertEqual(resumo, {'pares': 30, 'inalcancaveis': 0})

    def test_custos_equilibrio_respeita_params_bpr_por_arco_e_valida_tamanho(self):
        """custos_equilibrio usa bpr_alpha/bpr_beta por arco e rejeita tamanho inválido."""
        stubs = [
            _ArcStub('a1', 'u', 'v', 10.0, 10000.0, 100.0, params={'bpr_alpha': 0.5, 'bpr_beta': 2.0}),
            _ArcStub('a2', 'v', 'w', 10.0, 10000.0, 100.0, params={}),
        ]
        custos = custos_equilibrio(stubs, [200.0, 200.0], method='FW')
        # a1: 10 * (1 + 0.5 * 2^2) = 30.0; a2: 10 * (1 + 0.15 * 2^4) = 34.0
        self.assertAlmostEqual(custos[0], 30.0, delta=1e-9)
        self.assertAlmostEqual(custos[1], 34.0, delta=1e-9)

        with self.assertRaises(ValueError):
            custos_equilibrio(stubs, [200.0], method='bfw')

    def test_um_dijkstra_por_origem_e_atualiza_custos_no_grafo(self):
        """Executa exatamente 1 Dijkstra por origem conectada e atualiza graph.costs."""
        graph, arcs, zone_node = _build_small_network()
        orig_sp = graph.shortest_paths
        chamadas = []

        def _spy_sp(origin, targets=None):
            chamadas.append((origin, set(targets) if targets is not None else None))
            return orig_sp(origin, targets=targets)

        graph.shortest_paths = _spy_sp
        flows = [0.0] * len(arcs)
        flows[6] = 300.0
        custos = custos_equilibrio(arcs, flows, method='msa')

        calcular_skims(graph, custos, zone_node)

        self.assertEqual(len(chamadas), 3)
        self.assertEqual([o for o, _ in chamadas], [zone_node['A'], zone_node['B'], zone_node['C']])
        self.assertAlmostEqual(graph.costs[6], custos[6], delta=1e-9)


def _build_small_network_subzonas():
    """Rede de 2 zonas em que a zona A tem duas sub-zonas de conector (decisão 6).

    Conectores de comprimentos distintos (500 m / 0,6 min e 1000 m / 1,2 min)
    ancoram as sub-zonas A0 e A1 no mesmo nó da malha; B tem uma sub-zona só.
    Tempo subA0→B = 0,6 + 10 + 0,6 = 11,2 min; subA1→B = 1,2 + 10 + 0,6 =
    11,8 min; distâncias 11,0 km e 11,5 km.
    """
    nA = (0.0, 0.0)
    nB = (100.0, 0.0)
    subA0 = (CONNECTOR_LINK_ID, 'A', 0)
    subA1 = (CONNECTOR_LINK_ID, 'A', 1)
    subB = (CONNECTOR_LINK_ID, 'B', 0)

    arcs = [
        _make_arc('cA0_out', CONNECTOR_LINK_ID, subA0, nA, 500.0, 0.6, CONNECTOR_CAPACITY_VPH, CONNECTOR_LINK_ID),
        _make_arc('cA0_in', CONNECTOR_LINK_ID, nA, subA0, 500.0, 0.6, CONNECTOR_CAPACITY_VPH, CONNECTOR_LINK_ID, forward=False),
        _make_arc('cA1_out', CONNECTOR_LINK_ID, subA1, nA, 1000.0, 1.2, CONNECTOR_CAPACITY_VPH, CONNECTOR_LINK_ID),
        _make_arc('cA1_in', CONNECTOR_LINK_ID, nA, subA1, 1000.0, 1.2, CONNECTOR_CAPACITY_VPH, CONNECTOR_LINK_ID, forward=False),
        _make_arc('cB_out', CONNECTOR_LINK_ID, subB, nB, 500.0, 0.6, CONNECTOR_CAPACITY_VPH, CONNECTOR_LINK_ID),
        _make_arc('cB_in', CONNECTOR_LINK_ID, nB, subB, 500.0, 0.6, CONNECTOR_CAPACITY_VPH, CONNECTOR_LINK_ID, forward=False),
        _make_arc('AB', 'L_AB', nA, nB, 10000.0, 10.0, 1000.0),
        _make_arc('BA', 'L_AB', nB, nA, 10000.0, 10.0, 1000.0, forward=False),
    ]
    conectores_por_zona = {'A': [subA0, subA1], 'B': [subB]}
    zone_node = {'A': subA0, 'B': subB}
    return build_graph(arcs), arcs, zone_node, conectores_por_zona


class TestSkimsConectoresPorZona(unittest.TestCase):
    """Skims com várias sub-zonas de conector por zona (decisão 6)."""

    def test_k1_mapa_unitario_e_identico_ao_atual(self):
        """Mapa com uma sub-zona por zona (k=1) devolve as mesmas linhas e resumo."""
        graph, arcs, zone_node, _mapa = _build_small_network_subzonas()
        identidade = {z: [n] for z, n in zone_node.items()}
        custos = custos_equilibrio(arcs, [0.0] * len(arcs), method='aon')

        linhas_sem_mapa, resumo_sem = calcular_skims(graph, custos, zone_node)
        linhas_mapa, resumo_mapa = calcular_skims(
            graph, custos, zone_node, conectores_por_zona=identidade)

        self.assertEqual(linhas_mapa, linhas_sem_mapa)
        self.assertEqual(resumo_mapa, resumo_sem)

    def test_k2_media_igualitaria_sem_diagonal_por_zona(self):
        """k=2: linhas reagregadas por zona com média das sub-zonas, sem diagonal."""
        graph, arcs, zone_node, mapa = _build_small_network_subzonas()
        custos = custos_equilibrio(arcs, [0.0] * len(arcs), method='aon')

        linhas, resumo = calcular_skims(
            graph, custos, zone_node, conectores_por_zona=mapa)

        # 2 zonas -> 2 linhas (A→B e B→A), nenhuma diagonal nem rótulo de sub-zona
        self.assertEqual(
            [(o, d) for o, d, *_ in linhas], [('A', 'B'), ('B', 'A')])
        self.assertEqual(resumo, {'pares': 2, 'inalcancaveis': 0})

        por_par = {(o, d): (th, tlh, dk, alc) for o, d, th, tlh, dk, alc in linhas}
        for par in (('A', 'B'), ('B', 'A')):
            th, tlh, dk, alc = por_par[par]
            self.assertEqual(alc, 1)
            # média de 11,2 e 11,8 min = 11,5 min; média de 11,0 e 11,5 km
            self.assertAlmostEqual(th, 11.5 / 60.0, delta=1e-9)
            self.assertAlmostEqual(tlh, 11.5 / 60.0, delta=1e-9)
            self.assertAlmostEqual(dk, 11.25, delta=1e-9)

    def test_k2_media_ponderada_por_pesos(self):
        """k=2: pesos por sub-par mudam a média do grupo; pares sem peso ficam iguais."""
        graph, arcs, zone_node, mapa = _build_small_network_subzonas()
        custos = custos_equilibrio(arcs, [0.0] * len(arcs), method='aon')
        subA0, subA1, subB = mapa['A'][0], mapa['A'][1], mapa['B'][0]
        pesos = {(subA0, subB): 3.0, (subA1, subB): 1.0}

        linhas, _resumo = calcular_skims(
            graph, custos, zone_node, conectores_por_zona=mapa, pesos=pesos)

        por_par = {(o, d): th for o, d, th, _tl, _dk, _alc in linhas}
        # A→B: (3 * 11,2 + 1 * 11,8) / 4 = 11,35 min; B→A sem pesos: média igualitária
        self.assertAlmostEqual(por_par[('A', 'B')], 11.35 / 60.0, delta=1e-9)
        self.assertAlmostEqual(por_par[('B', 'A')], 11.5 / 60.0, delta=1e-9)

    def test_k2_zona_sem_no_no_grafo_fica_inalcancavel(self):
        """k=2: zona cuja sub-zona não está no grafo vira linha None reagregada."""
        graph, arcs, zone_node, mapa = _build_small_network_subzonas()
        subD = (CONNECTOR_LINK_ID, 'D', 0)
        zone_node = dict(zone_node)
        zone_node['D'] = subD
        mapa = dict(mapa)
        mapa['D'] = [subD]
        custos = custos_equilibrio(arcs, [0.0] * len(arcs), method='aon')

        linhas, resumo = calcular_skims(
            graph, custos, zone_node, conectores_por_zona=mapa)

        self.assertEqual(resumo, {'pares': 6, 'inalcancaveis': 4})
        for o, d, th, tlh, dk, alc in linhas:
            if 'D' in (o, d):
                self.assertEqual(alc, 0)
                self.assertIsNone(th)
                self.assertIsNone(tlh)
                self.assertIsNone(dk)
            else:
                self.assertEqual(alc, 1)
                self.assertAlmostEqual(th, 11.5 / 60.0, delta=1e-9)


def _bellman_ford(arcs, costs, origin):
    """Caminho mínimo de ``origin`` por Bellman-Ford sobre ``arcs`` e ``costs``.

    Implementação independente de ``Graph`` para conferência cruzada dos skims.
    """
    nodes = set()
    edges = []
    for arc, cost in zip(arcs, costs):
        nodes.add(arc.from_node)
        nodes.add(arc.to_node)
        edges.append((arc.from_node, arc.to_node, float(cost)))

    dist = {node: float('inf') for node in nodes}
    dist[origin] = 0.0

    for _ in range(len(nodes) - 1):
        updated = False
        for u, v, w in edges:
            du = dist[u]
            if du < float('inf') and du + w < dist[v]:
                dist[v] = du + w
                updated = True
        if not updated:
            break

    return dist


class TestSkimsSiouxFalls(unittest.TestCase):
    """Conferência de skims na rede Sioux Falls com BFW e Bellman-Ford independente."""

    @classmethod
    def setUpClass(cls):
        cls.arcs = load_links_as_arcs()
        cls.trips = load_trips()
        cls.zone_node = {z: z for z in range(1, 25)}
        cls.graph = build_graph(cls.arcs)
        cls.flows, _, cls.stats = assign(
            cls.graph,
            arcs=cls.arcs,
            od_pairs=cls.trips,
            zone_node=cls.zone_node,
            method='bfw',
            max_iter=130,
            gap_tol=1e-4,
        )
        cls.custos = custos_equilibrio(cls.arcs, cls.flows, method='bfw')
        cls.linhas, cls.resumo = calcular_skims(
            cls.graph, cls.custos, cls.zone_node
        )
        cls.por_par = {
            (o, d): (th, tlh, dk, alc)
            for o, d, th, tlh, dk, alc in cls.linhas
        }

    def test_dimensoes_alcancabilidade_e_tempo_maior_ou_igual_livre(self):
        """552 linhas (24*23), 0 inalcançáveis e tempo_h >= tempo_livre_h em todos os pares."""
        self.assertEqual(self.stats['method'], 'bfw')
        self.assertLessEqual(self.stats['gap'], 1e-4)
        self.assertEqual(len(self.linhas), 552)
        self.assertEqual(self.resumo, {'pares': 552, 'inalcancaveis': 0})

        for o, d, tempo_h, tempo_livre_h, dist_km, alcancavel in self.linhas:
            self.assertNotEqual(o, d)
            self.assertEqual(alcancavel, 1)
            self.assertIsNotNone(tempo_h)
            self.assertIsNotNone(tempo_livre_h)
            self.assertIsNotNone(dist_km)
            self.assertGreaterEqual(
                tempo_h,
                tempo_livre_h,
                f"Par ({o}->{d}): tempo_h={tempo_h} < tempo_livre_h={tempo_livre_h}",
            )

    def test_pares_fixos_batem_com_bellman_ford_independente(self):
        """Para pares fixos, tempo_h*60 bate com Bellman-Ford nos custos BPR (tol 1e-9)."""
        custos_bpr = [
            bpr_time(arc.t0, flow, arc.capacity, alpha=0.15, beta=4.0)
            for arc, flow in zip(self.arcs, self.flows)
        ]
        pares_fixos = [
            (1, 20),
            (7, 15),
            (24, 2),
            (13, 6),
            (10, 18),
        ]
        for origem, destino in pares_fixos:
            dist_bf = _bellman_ford(self.arcs, custos_bpr, origem)
            tempo_h, tempo_livre_h, _dist_km, alcancavel = self.por_par[(origem, destino)]
            self.assertEqual(alcancavel, 1)
            self.assertAlmostEqual(
                tempo_h * 60.0,
                dist_bf[destino],
                delta=1e-9,
                msg=f"Par ({origem}->{destino}): skim={tempo_h * 60.0}, bf={dist_bf[destino]}",
            )
            self.assertGreaterEqual(tempo_h, tempo_livre_h)


if __name__ == '__main__':
    unittest.main()
