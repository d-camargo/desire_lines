# coding=utf-8
"""Testes da importação/exportação GMNS (traffic/gmns.py, decisão 9, #18)."""

import csv
import os
import tempfile
import unittest

from desire_lines.traffic import gmns
from desire_lines.traffic.assignment import assign
from desire_lines.traffic.graph import build_graph
from desire_lines.traffic.movimentos import expandir
from desire_lines.traffic.network import MOVIMENTO_SCOPE, anchor_centroids, build_network


def _escreve(pasta, nome, colunas, linhas):
    with open(os.path.join(pasta, nome), 'w', encoding='utf-8', newline='') as fh:
        w = csv.writer(fh)
        w.writerow(colunas)
        w.writerows(linhas)


def _rede_grade():
    """Grade 3x3 (1 km) com classes, faixas, velocidades, mão única e capacidade própria."""
    xy = {(i, j): (i * 1000.0, j * 1000.0) for i in range(3) for j in range(3)}
    feats = []
    n = 0
    for i in range(3):
        for j in range(3):
            for di, dj in ((1, 0), (0, 1)):
                if (i + di, j + dj) not in xy:
                    continue
                n += 1
                attrs = {
                    'classe_funcional': ('primary', 'secondary', 'residential')[n % 3],
                    'lanes': 1 + n % 2,
                    'vel_livre': (40.0, 60.0)[n % 2],
                    'mao_unica': n % 4 == 0,
                }
                if n % 5 == 0:
                    attrs['capacidade'] = 1234.0
                feats.append({
                    'id': n, 'attributes': attrs,
                    'geometry': [xy[(i, j)], xy[(i + di, j + dj)]],
                })
    return feats


def _por_extremos(arcs, valores=None):
    out = {}
    for k, a in enumerate(arcs):
        out[(a.from_node, a.to_node)] = a if valores is None else valores[k]
    return out


class TestIdaEVolta(unittest.TestCase):
    """Exportar -> importar reproduz a rede e os fluxos (passo 13)."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.pasta = self.tmp.name
        self.arcs1 = build_network(_rede_grade())
        self.nos = [(0.0, 0.0), (2000.0, 0.0), (0.0, 2000.0), (2000.0, 2000.0)]
        self.od = [(a, b, 400.0) for a in self.nos for b in self.nos if a != b]

    def tearDown(self):
        self.tmp.cleanup()

    def _aloca(self, arcs, metodo):
        grafo = build_graph(arcs)
        fluxos, _, _ = assign(grafo, od_pairs=self.od, method=metodo, max_iter=30, gap_tol=1e-9)
        return fluxos

    def test_rede_identica(self):
        fluxos = self._aloca(self.arcs1, 'aon')
        resumo = gmns.escrever_gmns(self.pasta, self.arcs1, fluxos=fluxos)
        self.assertEqual(resumo['links'], len(self.arcs1))
        for nome in ('node.csv', 'link.csv'):
            self.assertTrue(os.path.isfile(os.path.join(self.pasta, nome)))
        self.assertFalse(os.path.isfile(os.path.join(self.pasta, 'movement.csv')))

        feats, regras, rel = gmns.ler_gmns(self.pasta)
        self.assertEqual(regras, [])
        self.assertEqual(rel['links_importados'], len(self.arcs1))
        self.assertEqual(rel['descartados_allowed_uses'], 0)
        arcs2 = build_network(feats)
        self.assertEqual(len(arcs2), len(self.arcs1))
        self.assertEqual(set(a.from_node for a in arcs2) | set(a.to_node for a in arcs2),
                         set(a.from_node for a in self.arcs1) | set(a.to_node for a in self.arcs1))
        d1, d2 = _por_extremos(self.arcs1), _por_extremos(arcs2)
        self.assertEqual(set(d1), set(d2))
        for chave, a1 in d1.items():
            a2 = d2[chave]
            self.assertAlmostEqual(a1.capacity, a2.capacity, places=6)
            self.assertAlmostEqual(a1.t0, a2.t0, places=9)
            self.assertAlmostEqual(a1.length, a2.length, places=6)
            self.assertEqual(a1.params['lanes'], a2.params['lanes'])
            self.assertEqual(a1.params['vel_livre'], a2.params['vel_livre'])
            self.assertEqual(a1.geometry, a2.geometry)

    def test_mesmos_fluxos_aon_e_bfw(self):
        feats, _, _ = self._exporta_e_le()
        arcs2 = build_network(feats)
        for metodo in ('aon', 'bfw'):
            f1 = self._aloca(self.arcs1, metodo)
            f2 = self._aloca(arcs2, metodo)
            d1, d2 = _por_extremos(self.arcs1, f1), _por_extremos(arcs2, f2)
            self.assertEqual(set(d1), set(d2))
            for chave in d1:
                self.assertAlmostEqual(d1[chave], d2[chave], places=5, msg=metodo)
            self.assertAlmostEqual(sum(f1), sum(f2), places=5)
            self.assertGreater(sum(f1), 0.0)

    def _exporta_e_le(self):
        fluxos = self._aloca(self.arcs1, 'bfw')
        gmns.escrever_gmns(self.pasta, self.arcs1, fluxos=fluxos)
        return gmns.ler_gmns(self.pasta)

    def test_colunas_extras_volume_vc_escopo(self):
        fluxos = self._aloca(self.arcs1, 'aon')
        gmns.escrever_gmns(self.pasta, self.arcs1, fluxos=fluxos)
        with open(os.path.join(self.pasta, 'link.csv'), encoding='utf-8') as fh:
            linhas = list(csv.DictReader(fh))
        for col in ('volume', 'vc', 'escopo', 'allowed_uses', 'dir_flag', 'directed'):
            self.assertIn(col, linhas[0])
        for lin, arc, vol in zip(linhas, self.arcs1, fluxos):
            self.assertAlmostEqual(float(lin['volume']), vol)
            self.assertAlmostEqual(float(lin['vc']), vol / arc.capacity)
            self.assertEqual(lin['escopo'], 'urbano')
            self.assertEqual(lin['allowed_uses'], 'auto')

    def test_vc_explicito(self):
        vc = {a.arc_id: 0.5 for a in self.arcs1}
        gmns.escrever_gmns(self.pasta, self.arcs1, vc=vc)
        with open(os.path.join(self.pasta, 'link.csv'), encoding='utf-8') as fh:
            linhas = list(csv.DictReader(fh))
        self.assertTrue(all(float(lin['vc']) == 0.5 and lin['volume'] == '' for lin in linhas))

    def test_proveniencia_usuario(self):
        self.arcs1 = build_network(_rede_grade())
        gmns.escrever_gmns(self.pasta, self.arcs1)
        feats, _, rel = gmns.ler_gmns(self.pasta)
        arcs2 = build_network(feats)
        self.assertEqual(arcs2[0].sources['lanes'], 'oficial')
        n = gmns.marcar_proveniencia_usuario(arcs2, rel)
        self.assertEqual(n, len(arcs2))
        for a in arcs2:
            for p in ('lanes', 'vel_livre', 'classe_funcional', 'mao_unica'):
                self.assertEqual(a.sources[p], 'usuario')

    def test_arcos_virtuais_nao_sao_exportados(self):
        from desire_lines.traffic.network import anchor_centroids
        net, conectores, _, _ = anchor_centroids(self.arcs1, [(100.0, 100.0), (1900.0, 1900.0)], 5000.0)
        resumo = gmns.escrever_gmns(self.pasta, net + conectores)
        self.assertEqual(resumo['links'], len(net))

    def test_projecao_ida_e_volta_em_graus(self):
        tf, inv = gmns.projecao_equiretangular(-43.94, -19.94)
        gmns.escrever_gmns(self.pasta, self.arcs1, inversa=inv)
        with open(os.path.join(self.pasta, 'node.csv'), encoding='utf-8') as fh:
            nos = list(csv.DictReader(fh))
        self.assertTrue(all(abs(float(n['x_coord']) + 43.94) < 0.1 for n in nos))
        feats, _, rel = gmns.ler_gmns(self.pasta, transformar=tf)
        self.assertEqual(rel['crs'], 'projetado (transformar)')
        arcs2 = build_network(feats)
        d1, d2 = _por_extremos(self.arcs1), _por_extremos(arcs2)
        self.assertEqual(len(d1), len(d2))
        a1 = next(iter(d1.values()))
        self.assertAlmostEqual(a1.length, [a for a in arcs2 if a.link_id == a1.link_id][0].length, places=2)


class TestMapeamento(unittest.TestCase):
    """Regras de mapeamento de link.csv/node.csv (decisão 9)."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.pasta = self.tmp.name
        _escreve(self.pasta, 'node.csv', ['node_id', 'x_coord', 'y_coord'],
                 [[1, 0, 0], [2, 1000, 0], [3, 2000, 0], [4, 2000, 1000]])

    def tearDown(self):
        self.tmp.cleanup()

    COL = ['link_id', 'from_node_id', 'to_node_id', 'directed', 'dir_flag', 'geometry',
           'facility_type', 'link_type', 'free_speed', 'lanes', 'capacity', 'allowed_uses']

    def test_allowed_uses_sem_auto_descartado_e_contado(self):
        _escreve(self.pasta, 'link.csv', self.COL, [
            [1, 1, 2, 1, 1, '', 'residential', 6, 30, 1, '', 'auto'],
            [2, 2, 3, 1, 1, '', 'residential', 6, 30, 1, '', 'bike;walk'],
            [3, 3, 4, 1, 1, '', 'residential', 6, 30, 1, '', 'walk'],
            [4, 1, 3, 1, 1, '', 'primary', 3, 60, 2, '', 'auto;bus'],
            [5, 1, 4, 1, 1, '', 'primary', 3, 60, 2, '', ''],
        ])
        feats, _, rel = gmns.ler_gmns(self.pasta)
        self.assertEqual(rel['links_lidos'], 5)
        self.assertEqual(rel['descartados_allowed_uses'], 2)
        self.assertEqual(sorted(f['id'] for f in feats), [1, 4, 5])
        self.assertTrue(any('allowed_uses' in av for av in rel['avisos']))

    def test_classe_velocidade_faixas_capacidade(self):
        _escreve(self.pasta, 'link.csv', self.COL, [
            [1, 1, 2, 1, 1, '', 'primary_link', 3, 50, 2, 900, 'auto'],
            [2, 2, 3, 1, 1, '', '', 77, '', '', '', 'auto'],
            [3, 3, 4, 1, 1, '', 'busway', '', '', 3, 600, 'auto'],
        ])
        feats, _, rel = gmns.ler_gmns(self.pasta)
        a1, a2, a3 = (f['attributes'] for f in feats)
        self.assertEqual(a1['classe_funcional'], 'primary_link')
        self.assertEqual((a1['vel_livre'], a1['lanes'], a1['capacidade']), (50.0, 2, 1800.0))
        # link_type numérico não é interpretado; vazios não viram valor
        self.assertNotIn('classe_funcional', a2)
        for k in ('vel_livre', 'lanes', 'capacidade'):
            self.assertNotIn(k, a2)
        self.assertNotIn('classe_funcional', a3)
        self.assertEqual(a3['capacidade'], 1800.0)
        self.assertEqual(rel['sem_classe'], 2)
        self.assertEqual(rel['sem_free_speed'], 2)
        arcs = build_network(feats)
        # classe primary_link usa o padrão urbano; sem classe cai no padrão HCM
        self.assertEqual(arcs[0].scope, 'urbano')
        self.assertEqual(arcs[0].capacity, 1800.0)

    def test_sentido_dir_flag_e_directed(self):
        _escreve(self.pasta, 'link.csv', self.COL, [
            [1, 1, 2, 1, 1, '', 'residential', '', '', '', '', 'auto'],
            [2, 2, 3, 0, 0, '', 'residential', '', '', '', '', 'auto'],
            [3, 3, 4, '', -1, 'LINESTRING (2000 0, 2000 1000)', 'residential', '', '', '', '', 'auto'],
            [4, 1, 3, '', '', '', 'residential', '', '', '', '', 'auto'],
        ])
        feats, _, _ = gmns.ler_gmns(self.pasta)
        por_id = {f['id']: f for f in feats}
        self.assertTrue(por_id[1]['attributes']['mao_unica'])
        self.assertFalse(por_id[2]['attributes']['mao_unica'])
        self.assertTrue(por_id[3]['attributes']['mao_unica'])
        self.assertEqual(por_id[3]['geometry'], [(2000.0, 1000.0), (2000.0, 0.0)])
        self.assertTrue(por_id[4]['attributes']['mao_unica'])
        arcs = build_network(feats)
        self.assertEqual(len(arcs), 1 + 2 + 1 + 1)

    def test_geometria_wkt_e_reta_entre_nos(self):
        _escreve(self.pasta, 'link.csv', self.COL, [
            [1, 1, 2, 1, 1, 'LINESTRING (0 0, 500 100, 1000 0)', '', '', '', '', '', 'auto'],
            [2, 2, 3, 1, 1, '', '', '', '', '', '', 'auto'],
            [3, 3, 99, 1, 1, '', '', '', '', '', '', 'auto'],
            [4, 1, 2, 1, 1, 'MULTILINESTRING ((0 0, 10 0), (10 0, 20 5))', '', '', '', '', '', 'auto'],
        ])
        feats, _, rel = gmns.ler_gmns(self.pasta)
        por_id = {f['id']: f for f in feats}
        self.assertEqual(por_id[1]['geometry'], [(0.0, 0.0), (500.0, 100.0), (1000.0, 0.0)])
        self.assertEqual(por_id[2]['geometry'], [(1000.0, 0.0), (2000.0, 0.0)])
        self.assertEqual(por_id[4]['geometry'], [(0.0, 0.0), (10.0, 0.0), (10.0, 0.0), (20.0, 5.0)])
        self.assertNotIn(3, por_id)
        self.assertEqual(rel['descartados_sem_geometria'], 1)

    def test_id_duplicado_e_arquivo_ausente(self):
        _escreve(self.pasta, 'link.csv', self.COL, [
            [1, 1, 2, 1, 1, '', '', '', '', '', '', 'auto'],
            [1, 2, 3, 1, 1, '', '', '', '', '', '', 'auto'],
        ])
        feats, _, rel = gmns.ler_gmns(self.pasta)
        self.assertEqual(len(feats), 1)
        self.assertEqual(rel['descartados_id_duplicado'], 1)
        with tempfile.TemporaryDirectory() as vazio:
            with self.assertRaises(FileNotFoundError):
                gmns.ler_gmns(vazio)
        _escreve(self.pasta, 'link.csv', ['link_id'], [[1]])
        with self.assertRaises(ValueError):
            gmns.ler_gmns(self.pasta)


class TestMovimentos(unittest.TestCase):
    """movement.csv <-> regras de movimentos (D15)."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.pasta = self.tmp.name
        # cruzamento em T no nó (1000, 0): links 1 (chega), 2 (segue reto), 3 (vira)
        self.feats = [
            {'id': 1, 'geometry': [(0.0, 0.0), (1000.0, 0.0)], 'attributes': {'mao_unica': True}},
            {'id': 2, 'geometry': [(1000.0, 0.0), (2000.0, 0.0)], 'attributes': {'mao_unica': True}},
            {'id': 3, 'geometry': [(1000.0, 0.0), (1000.0, 1000.0)], 'attributes': {'mao_unica': True}},
        ]
        self.arcs = build_network(self.feats)

    def tearDown(self):
        self.tmp.cleanup()

    def _virtuais(self, arcs):
        return [a for a in arcs if a.scope == MOVIMENTO_SCOPE]

    def test_proibicao_vira_regra_aceita_por_movimentos(self):
        gmns.escrever_gmns(self.pasta, self.arcs,
                           regras=[{'de': 1, 'para': 3, 'proibido': True}])
        with open(os.path.join(self.pasta, 'movement.csv'), encoding='utf-8') as fh:
            linhas = list(csv.DictReader(fh))
        self.assertEqual(len(linhas), 1)
        self.assertEqual((linhas[0]['ib_link_id'], linhas[0]['ob_link_id']), ('1', '3'))
        self.assertEqual(linhas[0]['prohibited'], '1')

        feats, regras, rel = gmns.ler_gmns(self.pasta)
        self.assertEqual(rel['movimentos_lidos'], 1)
        self.assertEqual(rel['regras'], 1)
        self.assertTrue(regras[0]['proibido'])
        arcs = build_network(feats)
        sem_regra, _ = expandir(arcs, regras=[])
        self.assertEqual(self._virtuais(sem_regra), [])
        expandido, avisos = expandir(arcs, regras=regras)
        self.assertEqual(avisos, [])
        virtuais = self._virtuais(expandido)
        pares = {(a.from_node, a.to_node) for a in virtuais}
        # só o movimento 1 -> 2 foi criado; 1 -> 3 está proibido
        self.assertEqual(len(virtuais), 1)
        self.assertEqual(sum(1 for a in expandido if a.arc_id == (3, 'fw')), 1)
        self.assertEqual(len(pares), 1)
        self.assertEqual(virtuais[0].params['movimento'], 'frente')

    def test_penalidade_e_linhas_sem_efeito(self):
        _escreve(self.pasta, 'node.csv', ['node_id', 'x_coord', 'y_coord'], [[1, 0, 0], [2, 1, 0]])
        _escreve(self.pasta, 'link.csv', ['link_id', 'from_node_id', 'to_node_id', 'allowed_uses'],
                 [[1, 1, 2, 'auto'], [2, 2, 1, 'auto']])
        _escreve(self.pasta, 'movement.csv', ['mvmt_id', 'ib_link_id', 'ob_link_id', 'penalty', 'allowed_uses'],
                 [[1, 1, 2, 12, 'auto'], [2, 2, 1, '', 'auto'], [3, 1, 2, '', 'walk'], [4, 9, 2, 5, 'auto']])
        _, regras, rel = gmns.ler_gmns(self.pasta)
        self.assertEqual(rel['movimentos_lidos'], 4)
        self.assertEqual(len(regras), 2)
        self.assertEqual(regras[0], {'de': 1, 'para': 2, 'proibido': False,
                                     'penalidade_s': 12.0, 'origem': 'usuario'})
        self.assertTrue(regras[1]['proibido'])
        self.assertEqual(rel['regras_descartadas'], 2)

    def test_regras_em_forma_de_dict_e_penalidade(self):
        gmns.escrever_gmns(self.pasta, self.arcs, regras={(1, 2): 20.0, (1, 3): None})
        _, regras, _ = gmns.ler_gmns(self.pasta)
        por_para = {r['para']: r for r in regras}
        self.assertEqual(por_para[2]['penalidade_s'], 20.0)
        self.assertTrue(por_para[3]['proibido'])


FIXTURE_OSM2GMNS = os.path.join(os.path.dirname(__file__), 'data', 'gmns_osm2gmns')
# Recorte do centro de Belo Horizonte (ver README.md da fixture); o centro do bbox
# serve de origem da projeção local.
_CENTRO_LON, _CENTRO_LAT = -43.938, -19.9365
# Quatro nós da maior componente fortemente conexa da malha (a rede é de mão única
# em boa parte e o recorte corta ruas na borda: nós fora dela não se alcançam).
_CENTROIDES_LONLAT = [
    (-43.9414608, -19.9394077), (-43.9344167, -19.9399341),
    (-43.9377492, -19.9331754), (-43.9342483, -19.9332679),
]


class TestFixtureOsm2gmns(unittest.TestCase):
    """Saída real do osm2gmns importada, ancorada e alocada (passo 14)."""

    @classmethod
    def setUpClass(cls):
        tf, inv = gmns.projecao_equiretangular(_CENTRO_LON, _CENTRO_LAT)
        cls.tf, cls.inv = staticmethod(tf), staticmethod(inv)
        cls.feats, cls.regras, cls.rel = gmns.ler_gmns(FIXTURE_OSM2GMNS, transformar=tf)
        cls.arcs = build_network(cls.feats)

    def test_importacao(self):
        rel = self.rel
        self.assertEqual(rel['links_lidos'], 240)
        self.assertEqual(rel['links_importados'], 240)
        self.assertEqual(rel['descartados_allowed_uses'], 0)
        self.assertEqual(rel['nos_lidos'], 182)
        self.assertEqual(self.regras, [])
        # osm2gmns 1.0.1 deixa capacity vazio e free_speed/lanes parcialmente vazios
        self.assertEqual(rel['sem_capacity'], 240)
        self.assertGreater(rel['sem_free_speed'], 0)
        classes = {f['attributes'].get('classe_funcional') for f in self.feats}
        self.assertEqual(classes, {'primary', 'secondary', 'tertiary', 'residential'})
        self.assertTrue(all(f['attributes']['mao_unica'] for f in self.feats))
        self.assertEqual(len(self.arcs), 240)
        self.assertTrue(all(a.scope == 'urbano' for a in self.arcs))
        # comprimento da geometria projetada ~ coluna length (m) do osm2gmns
        with open(os.path.join(FIXTURE_OSM2GMNS, 'link.csv'), encoding='utf-8') as fh:
            comp = {int(lin['link_id']): float(lin['length']) for lin in csv.DictReader(fh)}
        for a in self.arcs:
            self.assertAlmostEqual(a.length, comp[a.link_id], delta=comp[a.link_id] * 0.01 + 0.5)

    def test_proveniencia_usuario(self):
        n = gmns.marcar_proveniencia_usuario(self.arcs, self.rel)
        self.assertEqual(n, 240)
        self.assertEqual({a.sources['classe_funcional'] for a in self.arcs}, {'usuario'})

    def test_ancora_e_aloca_bfw_conservando_fluxo(self):
        centroides = [self.tf(x, y) for x, y in _CENTROIDES_LONLAT]
        net, conectores, zona_no, rep = anchor_centroids(self.arcs, centroides, 300.0)
        self.assertEqual(rep['unconnected'], [])
        self.assertEqual(len(zona_no), 4)
        demanda = 500.0
        od = [(o, d, demanda) for o in range(4) for d in range(4) if o != d]
        todos = net + conectores
        fluxos, _, stats = assign(build_graph(todos), od_pairs=od, method='bfw',
                                  zone_node=zona_no, max_iter=30)
        self.assertEqual(stats['inalcancaveis'], 0)
        self.assertEqual(stats['alocados'], len(od))
        total = demanda * len(od)
        saem = sum(f for f, a in zip(fluxos, todos)
                   if a.scope == 'conector' and a.from_node[0] == 'conector')
        entram = sum(f for f, a in zip(fluxos, todos)
                     if a.scope == 'conector' and a.to_node[0] == 'conector')
        self.assertAlmostEqual(saem, total, places=4)
        self.assertAlmostEqual(entram, total, places=4)
        self.assertTrue(all(f >= -1e-9 for f in fluxos))
        self.assertGreater(sum(f * a.length for f, a in zip(fluxos, todos)
                               if a.scope != 'conector'), 0.0)

    def test_ida_e_volta_da_fixture(self):
        with tempfile.TemporaryDirectory() as pasta:
            gmns.escrever_gmns(pasta, self.arcs, inversa=self.inv)
            feats, _, rel = gmns.ler_gmns(pasta, transformar=self.tf)
        self.assertEqual(rel['links_importados'], 240)
        arcs2 = build_network(feats)
        d1, d2 = _por_extremos(self.arcs), _por_extremos(arcs2)
        self.assertEqual(len(d1), len(d2))


class TestPassoPainel(unittest.TestCase):
    """Auxiliares usados pelo painel (passo 15)."""

    def test_extensao_nos(self):
        with tempfile.TemporaryDirectory() as pasta:
            with open(os.path.join(pasta, 'node.csv'), 'w') as fh:
                fh.write('node_id,x_coord,y_coord\n1,-43.5,-19.9\n2,-43.1,-19.2\n3,,\n')
            self.assertEqual(gmns.extensao_nos(pasta), (-43.5, -19.9, -43.1, -19.2))
            with open(os.path.join(pasta, 'node.csv'), 'w') as fh:
                fh.write('node_id,x_coord,y_coord\n')
            self.assertIsNone(gmns.extensao_nos(pasta))
        with tempfile.TemporaryDirectory() as pasta:
            with self.assertRaises(FileNotFoundError):
                gmns.extensao_nos(pasta)

    def test_arcos_de_link_dividido_tem_id_proprio_no_link_csv(self):
        feats = [{'id': 7, 'geometry': [(0.0, 0.0), (100.0, 0.0), (200.0, 0.0)],
                  'attributes': {'mao_unica': True}}]
        arcs = network_split_um_link(feats)
        with tempfile.TemporaryDirectory() as pasta:
            gmns.escrever_gmns(pasta, arcs)
            with open(os.path.join(pasta, 'link.csv'), newline='') as fh:
                ids = [lin['link_id'] for lin in csv.DictReader(fh)]
        self.assertEqual(len(ids), len(set(ids)))
        self.assertGreater(len(ids), 1)
        self.assertTrue(all(i.startswith('7_p') for i in ids), ids)


def network_split_um_link(feats):
    """Rede de um link dividido por uma âncora no meio (pedaços ``(link, sentido, k)``)."""
    arcs = build_network(feats)
    net, _conectores, _zn, _rel = anchor_centroids(arcs, [(100.0, 1.0)], 50.0)
    return net


if __name__ == '__main__':
    unittest.main()
