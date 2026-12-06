# coding=utf-8
"""Testes unitários para o módulo de rede (network.py)."""

import math
import unittest
from unittest.mock import MagicMock, patch
from desire_lines.traffic import assignment, graph, network
from desire_lines.traffic.network import (
    Arc,
    node_key,
    extract_points,
    calculate_length_m,
    calculate_free_flow_time,
    build_directed_arcs,
    build_network,
    clip_and_clean,
    anchor_centroids,
    reproject_layer,
    coords_crs_mismatch,
    DEGREES_SUSPECT_SPAN,
)


class TestNetworkModule(unittest.TestCase):
    """Testes unitários do módulo network.py."""

    def test_node_key(self):
        """Testa o arredondamento de coordenadas em node_key."""
        pt1 = (100.12345, 200.67891)
        self.assertEqual(node_key(pt1, precision=3), (100.123, 200.679))
        self.assertEqual(node_key(pt1, precision=1), (100.1, 200.7))

    def test_extract_points(self):
        """Testa extração de pontos a partir de listas e dicts GeoJSON."""
        pts = [(0, 0), (100, 0), (100, 100)]
        self.assertEqual(extract_points(pts), [(0.0, 0.0), (100.0, 0.0), (100.0, 100.0)])

        geojson_line = {
            'type': 'LineString',
            'coordinates': [[0, 0], [10, 20]],
        }
        self.assertEqual(extract_points(geojson_line), [(0.0, 0.0), (10.0, 20.0)])

    def test_calculate_length_m(self):
        """Testa cálculo de comprimento em metros."""
        pts = [(0.0, 0.0), (300.0, 400.0)]
        self.assertAlmostEqual(calculate_length_m(pts), 500.0)

    def test_calculate_free_flow_time(self):
        """Testa tempo de viagem a fluxo livre (t0 em minutos)."""
        # 10 km a 100 km/h = 0.1h = 6 minutos
        t0 = calculate_free_flow_time(10000.0, 100.0)
        self.assertAlmostEqual(t0, 6.0)

    def test_build_directed_arcs(self):
        """Testa criação de arcos direto e reverso para um link (D5)."""
        pts = [(0.0, 0.0), (1000.0, 0.0)]
        feature = {
            'tipo_pista': 'duplicada',
            'faixas': 2,
            'vel_livre': 100.0,
        }
        fw, bw = build_directed_arcs(link_id=1, points=pts, feature=feature)

        self.assertEqual(fw.link_id, 1)
        self.assertEqual(fw.from_node, (0.0, 0.0))
        self.assertEqual(fw.to_node, (1000.0, 0.0))
        self.assertTrue(fw.forward)

        self.assertEqual(bw.link_id, 1)
        self.assertEqual(bw.from_node, (1000.0, 0.0))
        self.assertEqual(bw.to_node, (0.0, 0.0))
        self.assertFalse(bw.forward)

        # 1 km a 100 km/h = 0.6 minutos
        self.assertAlmostEqual(fw.t0, 0.6)
        self.assertAlmostEqual(bw.t0, 0.6)
        self.assertEqual(fw.sources['vel_livre'], 'oficial')

    def test_build_network(self):
        """Testa a construção da rede completa a partir de uma lista de feições."""
        features = [
            {
                'id': 10,
                'geometry': [(0, 0), (1000, 0)],
                'pista': 'simples',
            },
            {
                'id': 20,
                'geometry': [(1000, 0), (2000, 0)],
                'pista': 'duplicada',
                'faixas': 2,
            },
        ]

        arcs = build_network(features)
        # 2 links * 2 sentidos = 4 arcos
        self.assertEqual(len(arcs), 4)

        fw_ids = [arc.arc_id for arc in arcs if arc.forward]
        self.assertEqual(fw_ids, [(10, 'fw'), (20, 'fw')])

    def test_build_network_missing_id_field_raises_value_error(self):
        """Feição com attribute() que levanta KeyError para id_field inexistente -> ValueError com nome do campo."""
        class FakeFeature:
            def geometry(self):
                return [(0, 0), (1000, 0)]

            def attribute(self, name):
                raise KeyError(name)

        feat = FakeFeature()
        with self.assertRaises(ValueError) as ctx:
            build_network([feat], id_field='nao_existe')
        self.assertIn('nao_existe', str(ctx.exception))
        self.assertIsInstance(ctx.exception.__cause__, KeyError)

    def test_build_network_existing_id_field_sets_link_id(self):
        """Feição com attribute() e id_field existente -> link_id vem do campo."""
        class FakeFeature:
            def geometry(self):
                return [(0, 0), (1000, 0)]

            def id(self):
                return 42

            def attribute(self, name):
                if name == 'custom_id':
                    return 'RODOVIA_01'
                raise KeyError(name)

        feat = FakeFeature()
        arcs = build_network([feat], id_field='custom_id')
        self.assertEqual(len(arcs), 2)
        for arc in arcs:
            self.assertEqual(arc.link_id, 'RODOVIA_01')

    @patch('desire_lines.traffic.network._run_processing_alg')
    def test_reproject_layer(self, mock_run):
        """Testa que reproject_layer chama native:reprojectlayer com TARGET_CRS."""
        mock_run.return_value = {'OUTPUT': 'camada_reprojetada'}
        result = reproject_layer('camada_orig', 'EPSG:32614')

        self.assertEqual(result, 'camada_reprojetada')
        mock_run.assert_called_once_with('native:reprojectlayer', {
            'INPUT': 'camada_orig',
            'TARGET_CRS': 'EPSG:32614',
            'OUTPUT': 'TEMPORARY_OUTPUT',
        })

    @patch('desire_lines.traffic.network._run_processing_alg')
    def test_clip_and_clean_raises_value_error_on_geographic_crs(self, mock_run):
        """Testa que clip_and_clean com camada de crs().isGeographic() == True levanta ValueError e não chama Processing."""
        mock_layer = MagicMock()
        mock_layer.crs.return_value.isGeographic.return_value = True

        with self.assertRaises(ValueError):
            clip_and_clean(
                road_layer=mock_layer,
                bbox=(0, 0, 100, 100),
            )

        mock_run.assert_not_called()

    @patch('desire_lines.traffic.network._run_processing_alg')
    def test_clip_and_clean_pipeline_order(self, mock_run):
        """Testa que clip_and_clean encadeia recorte -> snap -> multipart->single, com o bbox expandido pelo buffer."""
        mock_run.side_effect = [
            {'OUTPUT': 'clipped'},
            {'OUTPUT': 'snapped'},
            {'OUTPUT': 'single'},
        ]

        result = clip_and_clean(
            road_layer='malha_bruta', bbox=(0, 0, 100, 100), buffer_m=10, snap_tol_m=0.5,
        )

        self.assertEqual(result, 'single')
        alg_ids = [call.args[0] for call in mock_run.call_args_list]
        self.assertEqual(alg_ids, [
            'native:extractbyextent', 'native:snapgeometries', 'native:multiparttosingleparts',
        ])

        extent = mock_run.call_args_list[0].args[1]['EXTENT']
        self.assertAlmostEqual(extent.xMinimum(), -10)
        self.assertAlmostEqual(extent.xMaximum(), 110)

        self.assertEqual(mock_run.call_args_list[1].args[1]['TOLERANCE'], 0.5)

    def test_anchor_centroids_projects_onto_link_and_splits_it(self):
        """Centróide a 200 m do meio do link: 2 pedaços proporcionais e conector de 200 m (D1)."""
        fw, bw = build_directed_arcs(
            link_id=1, points=[(0.0, 0.0), (1000.0, 0.0)],
            feature={'vel_livre': 100.0})

        net_arcs, connector_arcs, zone_node, report = anchor_centroids(
            [fw, bw], [(500.0, -200.0)], max_dist_m=5000.0)

        # 2 pedaços x 2 sentidos, arc_id=(link_id, sentido, k) na ordem do fw
        self.assertEqual(
            [a.arc_id for a in net_arcs],
            [(1, 'fw', 0), (1, 'bw', 0), (1, 'fw', 1), (1, 'bw', 1)],
        )
        piece_fw_0, piece_bw_0, piece_fw_1, _piece_bw_1 = net_arcs
        self.assertEqual(piece_fw_0.geometry, [(0.0, 0.0), (500.0, 0.0)])
        self.assertEqual(piece_fw_1.geometry, [(500.0, 0.0), (1000.0, 0.0)])
        self.assertEqual(_piece_bw_1.geometry, [(1000.0, 0.0), (500.0, 0.0)])
        # comprimentos e t0 proporcionais: 1000 m a 100 km/h = 0,6 min -> 0,3 por metade
        for piece in (piece_fw_0, piece_fw_1):
            self.assertAlmostEqual(piece.length, 500.0)
            self.assertAlmostEqual(piece.t0, 0.3)
        self.assertAlmostEqual(piece_bw_0.t0, bw.t0 * 0.5)
        # capacidade/escopo/parâmetros vêm do arco original
        self.assertEqual(piece_fw_0.capacity, fw.capacity)
        self.assertEqual(piece_fw_0.scope, fw.scope)
        self.assertEqual(piece_fw_0.params, fw.params)
        self.assertEqual(piece_fw_0.sources, fw.sources)

        # conector de 200 m até o pé da projeção; zona aponta para o nó virtual (D2)
        self.assertEqual(zone_node, {0: (network.CONNECTOR_LINK_ID, 0)})
        conn_fw = next(a for a in connector_arcs if a.forward)
        conn_bw = next(a for a in connector_arcs if not a.forward)
        self.assertEqual(conn_fw.from_node, (network.CONNECTOR_LINK_ID, 0))
        self.assertEqual(conn_fw.to_node, (500.0, 0.0))
        self.assertEqual(conn_bw.from_node, (500.0, 0.0))
        self.assertEqual(conn_bw.to_node, (network.CONNECTOR_LINK_ID, 0))
        self.assertAlmostEqual(conn_fw.length, 200.0)
        self.assertEqual(conn_fw.geometry, [(500.0, -200.0), (500.0, 0.0)])

        self.assertEqual(report['anchors'], {0: (500.0, 0.0)})
        self.assertEqual(report['unconnected'], [])
        self.assertEqual(report['fallback'], [])
        self.assertEqual(report['far'], [])
        self.assertEqual(report['shared_node'], [])
        self.assertEqual(report['shared_link'], {})

    def test_anchor_centroids_near_link_end_anchors_at_node_without_splitting(self):
        """Centróide a 0,3 m da ponta ancora no nó da ponta, sem dividir o link (D1)."""
        fw, bw = build_directed_arcs(
            link_id=1, points=[(0.0, 0.0), (1000.0, 0.0)],
            feature={'vel_livre': 100.0})

        net_arcs, connector_arcs, zone_node, report = anchor_centroids(
            [fw, bw], [(1000.3, 0.0)], max_dist_m=50.0)

        # link sai intacto, com os mesmos objetos
        self.assertEqual(len(net_arcs), 2)
        self.assertIs(net_arcs[0], fw)
        self.assertIs(net_arcs[1], bw)

        conn_fw = next(a for a in connector_arcs if a.forward)
        self.assertEqual(conn_fw.to_node, (1000.0, 0.0))
        self.assertAlmostEqual(conn_fw.length, 0.3)
        self.assertEqual(report['anchors'], {0: (1000.0, 0.0)})

    def test_anchor_centroids_two_zones_same_link_three_pieces_and_shared_link(self):
        """Dois centróides em pontos distintos do mesmo link: 3 pedaços e shared_link (D1)."""
        fw, bw = build_directed_arcs(
            link_id=1, points=[(0.0, 0.0), (1000.0, 0.0)],
            feature={'vel_livre': 100.0})

        net_arcs, connector_arcs, zone_node, report = anchor_centroids(
            [fw, bw], [(300.0, 10.0), (600.0, 20.0)], max_dist_m=5000.0)

        fw_ids = [a.arc_id for a in net_arcs if a.forward]
        self.assertEqual(fw_ids, [(1, 'fw', 0), (1, 'fw', 1), (1, 'fw', 2)])
        pieces = {a.arc_id: a for a in net_arcs}
        self.assertAlmostEqual(pieces[(1, 'fw', 0)].length, 300.0)
        self.assertAlmostEqual(pieces[(1, 'fw', 1)].length, 300.0)
        self.assertAlmostEqual(pieces[(1, 'fw', 2)].length, 400.0)
        # t0 proporcional: 0,18 / 0,18 / 0,24 min
        self.assertAlmostEqual(pieces[(1, 'fw', 0)].t0, 0.18)
        self.assertAlmostEqual(pieces[(1, 'fw', 2)].t0, 0.24)

        self.assertEqual(report['shared_link'], {1: [0, 1]})
        self.assertEqual(report['shared_node'], [])
        conn_by_zone = {
            z: [a for a in connector_arcs if a.forward
                and a.arc_id == (f'{network.CONNECTOR_LINK_ID}-{z}', 'fw')]
            for z in (0, 1)
        }
        self.assertAlmostEqual(conn_by_zone[0][0].length, 10.0)
        self.assertAlmostEqual(conn_by_zone[1][0].length, 20.0)

    def test_anchor_centroids_same_point_single_node_and_shared_node(self):
        """Dois centróides no mesmo ponto: um único nó de âncora e shared_node (D1)."""
        fw, bw = build_directed_arcs(
            link_id=1, points=[(0.0, 0.0), (1000.0, 0.0)],
            feature={'vel_livre': 100.0})

        net_arcs, connector_arcs, zone_node, report = anchor_centroids(
            [fw, bw], [(500.0, 30.0), (500.0, 30.0)], max_dist_m=5000.0)

        fw_ids = [a.arc_id for a in net_arcs if a.forward]
        self.assertEqual(fw_ids, [(1, 'fw', 0), (1, 'fw', 1)])
        self.assertEqual(net_arcs[0].to_node, (500.0, 0.0))
        self.assertEqual(net_arcs[2].from_node, (500.0, 0.0))
        self.assertEqual(report['shared_node'], [[0, 1]])
        self.assertEqual(report['shared_link'], {})
        self.assertEqual(report['anchors'], {0: (500.0, 0.0), 1: (500.0, 0.0)})
        self.assertEqual(len(connector_arcs), 4)   # 2 por zona
        for arc in connector_arcs:
            self.assertAlmostEqual(arc.length, 30.0)

    def test_anchor_centroids_close_nodes_case_anchors_on_l2(self):
        """Caso N1/N2 do D5: (5001.5, 320) projeta em L2 a 1,5 m, não em N1/N2."""
        l2_fw, l2_bw = build_directed_arcs(
            link_id='L2', points=[(5000.0, 300.0), (5000.0, 5000.0)])
        l3_fw, l3_bw = build_directed_arcs(
            link_id='L3', points=[(5003.0, 300.0), (10000.0, 5000.0)])

        net_arcs, connector_arcs, zone_node, report = anchor_centroids(
            [l2_fw, l2_bw, l3_fw, l3_bw], [(5001.5, 320.0)], max_dist_m=5000.0)

        # âncora no pé da projeção sobre L2, não nos nós N1 (5000,300)/N2 (5003,300)
        self.assertEqual(report['anchors'], {0: (5000.0, 320.0)})
        conn_fw = next(a for a in connector_arcs if a.forward)
        self.assertEqual(conn_fw.to_node, (5000.0, 320.0))
        self.assertAlmostEqual(conn_fw.length, 1.5)

        # L2 dividido em 2 pedaços; L3 intacto, com os mesmos objetos
        self.assertEqual(
            [a.arc_id for a in net_arcs],
            [('L2', 'fw', 0), ('L2', 'bw', 0), ('L2', 'fw', 1), ('L2', 'bw', 1),
             ('L3', 'fw'), ('L3', 'bw')],
        )
        self.assertIs(net_arcs[4], l3_fw)
        self.assertIs(net_arcs[5], l3_bw)
        self.assertEqual(report['fallback'], [])

    def test_anchor_centroids_equidistant_parallel_links_fall_back_to_node(self):
        """Links paralelos equidistantes: fallback no nó mais próximo (D1)."""
        a1_fw, a1_bw = build_directed_arcs(
            link_id=1, points=[(0.0, 0.0), (1000.0, 0.0)])
        a2_fw, a2_bw = build_directed_arcs(
            link_id=2, points=[(500.0, 100.0), (1000.0, 100.0)])

        net_arcs, connector_arcs, zone_node, report = anchor_centroids(
            [a1_fw, a1_bw, a2_fw, a2_bw], [(600.0, 50.0)], max_dist_m=5000.0)

        self.assertEqual(report['fallback'], [0])
        self.assertEqual(report['anchors'], {0: (500.0, 100.0)})
        # malha intacta (mesmos objetos) e conector até o nó mais próximo
        self.assertIs(net_arcs[0], a1_fw)
        self.assertIs(net_arcs[1], a1_bw)
        self.assertIs(net_arcs[2], a2_fw)
        self.assertIs(net_arcs[3], a2_bw)
        conn_fw = next(a for a in connector_arcs if a.forward)
        self.assertEqual(conn_fw.to_node, (500.0, 100.0))
        self.assertAlmostEqual(conn_fw.length, math.hypot(100.0, 50.0))

    def test_anchor_centroids_beyond_max_dist_is_unconnected_without_exception(self):
        """Centróide além de max_dist_m é reportado em unconnected, sem lançar exceção (D1)."""
        fw, bw = build_directed_arcs(
            link_id=1, points=[(0.0, 0.0), (1000.0, 0.0)])

        net_arcs, connector_arcs, zone_node, report = anchor_centroids(
            [fw, bw], [(0.0, 500.0)], max_dist_m=50.0)

        self.assertEqual(connector_arcs, [])
        self.assertEqual(zone_node, {})
        self.assertIs(net_arcs[0], fw)
        self.assertIs(net_arcs[1], bw)
        self.assertEqual(len(report['unconnected']), 1)
        zone_idx, dist = report['unconnected'][0]
        self.assertEqual(zone_idx, 0)
        self.assertAlmostEqual(dist, 500.0)
        self.assertEqual(report['anchors'], {})

    def test_anchor_centroids_connector_longer_than_warn_m_is_far(self):
        """Conector de 1500 m (> CONNECTOR_WARN_M) vira report['far'] (D1)."""
        fw, bw = build_directed_arcs(
            link_id=1, points=[(0.0, 0.0), (1000.0, 0.0)])

        net_arcs, connector_arcs, zone_node, report = anchor_centroids(
            [fw, bw], [(500.0, -1500.0)], max_dist_m=5000.0)

        self.assertEqual(zone_node, {0: (network.CONNECTOR_LINK_ID, 0)})
        self.assertEqual(report['far'], [(0, 1500.0)])
        self.assertEqual(report['unconnected'], [])
        conn_fw = next(a for a in connector_arcs if a.forward)
        self.assertAlmostEqual(conn_fw.length, 1500.0)

    def test_anchor_centroids_connector_routes_and_pieces_carry_the_flow(self):
        """assign() com method='aon': fluxo nos 2 conectores e nos pedaços certos (D2)."""
        fw, bw = build_directed_arcs(
            link_id=1, points=[(0.0, 0.0), (1000.0, 0.0)],
            feature={'vel_livre': 100.0})

        net_arcs, connector_arcs, zone_node, report = anchor_centroids(
            [fw, bw], [(300.0, -100.0), (700.0, 100.0)], max_dist_m=5000.0)

        self.assertEqual(zone_node,
                         {0: (network.CONNECTOR_LINK_ID, 0),
                          1: (network.CONNECTOR_LINK_ID, 1)})

        all_arcs = net_arcs + connector_arcs
        g = graph.build_graph(all_arcs)
        flows, _historico, stats = assignment.assign(
            g, all_arcs, od_pairs=[(0, 1, 100.0)], method='aon',
            zone_node=zone_node)

        self.assertEqual(stats['allocated'], 1)

        def flow_of(arc_id):
            return flows[g.index_of(arc_id)]

        self.assertEqual(
            flow_of((f'{network.CONNECTOR_LINK_ID}-0', 'fw')), 100.0)
        self.assertEqual(flow_of((1, 'fw', 1)), 100.0)   # pedaço 300 m -> 700 m
        self.assertEqual(
            flow_of((f'{network.CONNECTOR_LINK_ID}-1', 'bw')), 100.0)
        for arc_id in [
            (1, 'fw', 0), (1, 'fw', 2),
            (1, 'bw', 0), (1, 'bw', 1), (1, 'bw', 2),
            (f'{network.CONNECTOR_LINK_ID}-0', 'bw'),
            (f'{network.CONNECTOR_LINK_ID}-1', 'fw'),
        ]:
            self.assertEqual(flow_of(arc_id), 0.0, arc_id)

    def test_anchor_centroids_link_without_centroid_keeps_same_arcs(self):
        """Link sem centróide sai como o mesmo objeto Arc (D1)."""
        a_fw, a_bw = build_directed_arcs(
            link_id=1, points=[(0.0, 0.0), (100.0, 0.0)])
        b_fw, b_bw = build_directed_arcs(
            link_id=2, points=[(100.0, 0.0), (100.0, 100.0)])

        net_arcs, _connectors, _zone_node, _report = anchor_centroids(
            [a_fw, a_bw, b_fw, b_bw], [(50.0, -20.0)], max_dist_m=5000.0)

        # link 1 dividido (2 pedaços x 2 sentidos); link 2 sai com os mesmos objetos
        self.assertEqual(len(net_arcs), 6)
        self.assertIs(net_arcs[4], b_fw)
        self.assertIs(net_arcs[5], b_bw)

    def test_anchor_centroids_coincident_zones_do_not_bridge_disconnected_nodes(self):
        """Zonas coincidentes não criam caminho entre nós de malhas desconectadas (D2)."""
        # Malha sem ligação entre os nós (10.0, 0.0) e (100.0, 0.0)
        arcs1 = build_directed_arcs(link_id=1, points=[(0.0, 0.0), (10.0, 0.0)])
        arcs2 = build_directed_arcs(link_id=2, points=[(100.0, 0.0), (110.0, 0.0)])
        road_arcs = list(arcs1) + list(arcs2)

        # Dois centróides na MESMA coordenada (50.0, 0.0): ambos ancoram na
        # ponta (10, 0) do link 1, cada um no seu nó virtual.
        _net, connectors, zone_node, report = anchor_centroids(
            road_arcs, [(50.0, 0.0), (50.0, 0.0)], max_dist_m=60.0)

        self.assertEqual(len(connectors), 4)
        self.assertEqual(
            sorted(zone_node.values()),
            [(network.CONNECTOR_LINK_ID, 0), (network.CONNECTOR_LINK_ID, 1)])
        self.assertEqual(report['shared_node'], [[0, 1]])

        g = graph.build_graph(road_arcs + connectors)
        path, _cost = g.path_to((10.0, 0.0), (100.0, 0.0))
        self.assertIsNone(path)

    def test_coords_crs_mismatch(self):
        """Testa guarda de incompatibilidade entre CRS e coordenadas (D8)."""
        self.assertEqual(DEGREES_SUSPECT_SPAN, 10.0)

        # Lon/lat com CRS projetado (False) -> 'degrees_in_projected', com geográfico (True) -> None
        self.assertEqual(
            coords_crs_mismatch((-96.84, 43.49, -96.69, 43.62), False),
            'degrees_in_projected',
        )
        self.assertIsNone(
            coords_crs_mismatch((-96.84, 43.49, -96.69, 43.62), True)
        )

        # Metros com CRS geográfico (True) -> 'out_of_geographic_range', com projetado (False) -> None
        self.assertEqual(
            coords_crs_mismatch((50000, 50000, 420000, 510000), True),
            'out_of_geographic_range',
        )
        self.assertIsNone(
            coords_crs_mismatch((50000, 50000, 420000, 510000), False)
        )

        # Metros normais em CRS projetado (False) -> None
        self.assertIsNone(
            coords_crs_mismatch((680000, 4820000, 700000, 4835000), False)
        )

        # Extent degenerado (ponto) em projetado (False) -> None
        self.assertIsNone(
            coords_crs_mismatch((-96.7, 43.6, -96.7, 43.6), False)
        )

        # Extent com span grande fora do limite geográfico em projetado (False) -> None
        self.assertIsNone(
            coords_crs_mismatch((0, 0, 500, 300), False)
        )

    def test_build_directed_arcs_capacidade_and_scope(self):
        """Capacidade > 0 substitui HCM e mantém scope; 0 cai no HCM (D1)."""
        # Rural com capacidade informada > 0
        fw, bw = build_directed_arcs(
            link_id=1, points=[(0.0, 0.0), (1000.0, 0.0)],
            feature={'capacidade': 2500.0})
        self.assertEqual(fw.capacity, 2500.0)
        self.assertEqual(bw.capacity, 2500.0)
        self.assertEqual(fw.scope, 'rodoviario')
        self.assertEqual(bw.scope, 'rodoviario')

        # Trecho urbano com capacidade informada > 0 mantém scope 'urbano'
        fw_u, bw_u = build_directed_arcs(
            link_id=2, points=[(0.0, 0.0), (1000.0, 0.0)],
            feature={'capacidade': 3000.0, 'urbano': True})
        self.assertEqual(fw_u.capacity, 3000.0)
        self.assertEqual(fw_u.scope, 'urbano')
        self.assertEqual(bw_u.capacity, 3000.0)
        self.assertEqual(bw_u.scope, 'urbano')

        # Capacidade = 0 cai no HCM
        fw_0, _ = build_directed_arcs(
            link_id=3, points=[(0.0, 0.0), (1000.0, 0.0)],
            feature={'capacidade': 0.0})
        fw_def, _ = build_directed_arcs(
            link_id=4, points=[(0.0, 0.0), (1000.0, 0.0)],
            feature={})
        self.assertEqual(fw_0.capacity, fw_def.capacity)
        self.assertGreater(fw_0.capacity, 0.0)
        self.assertEqual(fw_0.scope, 'rodoviario')

    def test_build_directed_arcs_tempo_livre(self):
        """tempo_livre > 0 vira t0 exato; 0 cai em comprimento ÷ vel_livre (D1)."""
        # tempo_livre > 0
        fw, bw = build_directed_arcs(
            link_id=1, points=[(0.0, 0.0), (1000.0, 0.0)],
            feature={'tempo_livre': 4.5, 'vel_livre': 60.0})
        self.assertAlmostEqual(fw.t0, 4.5)
        self.assertAlmostEqual(bw.t0, 4.5)

        # tempo_livre = 0 calcula via comprimento ÷ vel_livre (1 km a 60 km/h = 1.0 min)
        fw_0, _ = build_directed_arcs(
            link_id=2, points=[(0.0, 0.0), (1000.0, 0.0)],
            feature={'tempo_livre': 0.0, 'vel_livre': 60.0})
        self.assertAlmostEqual(fw_0.t0, 1.0)

    def test_build_directed_arcs_mao_unica_and_build_network(self):
        """mao_unica=True gera só fw; build_network não anexa None (D1)."""
        fw, bw = build_directed_arcs(
            link_id=1, points=[(0.0, 0.0), (1000.0, 0.0)],
            feature={'mao_unica': True})
        self.assertIsNotNone(fw)
        self.assertIsNone(bw)
        self.assertEqual(fw.arc_id, (1, 'fw'))
        self.assertTrue(fw.forward)

        # build_network não anexa None
        features = [
            {'id': 1, 'geometry': [(0.0, 0.0), (1000.0, 0.0)], 'mao_unica': True},
            {'id': 2, 'geometry': [(1000.0, 0.0), (2000.0, 0.0)], 'mao_unica': False},
        ]
        arcs = build_network(features)
        self.assertEqual(len(arcs), 3)
        self.assertNotIn(None, arcs)
        self.assertEqual([a.arc_id for a in arcs], [(1, 'fw'), (2, 'fw'), (2, 'bw')])

    def test_build_network_complemento_por_id_vai_so_ao_link_certo(self):
        """complementos {fid: attrs} só chegam ao link de mesmo fid (D4)."""
        features = [
            {'fid': 1, 'id': 10, 'geometry': [(0.0, 0.0), (1000.0, 0.0)]},
            {'fid': 2, 'id': 20, 'geometry': [(1000.0, 0.0), (2000.0, 0.0)]},
        ]
        arcs = build_network(features, complementos={2: {'lanes': '3', 'oneway': 'yes'}},
                             defaults={'pct_veic_pesados': 35})
        por_link = {a.link_id: a for a in arcs if a.forward}
        self.assertEqual(por_link[20].params['lanes'], 3)
        self.assertEqual(por_link[20].sources['lanes'], 'complementar')
        self.assertEqual([a.arc_id for a in arcs], [(10, 'fw'), (10, 'bw'), (20, 'fw')])
        self.assertEqual(por_link[10].params['lanes'], 1)
        self.assertEqual(por_link[10].sources['lanes'], 'padrao')
        self.assertNotIn('complementar', por_link[10].sources.values())
        for arc in arcs:
            self.assertEqual(arc.params['pct_veic_pesados'], 35.0)
            self.assertEqual(arc.sources['pct_veic_pesados'], 'usuario')

    def test_build_network_complemento_por_qgsfeature_id(self):
        """Em QgsFeature a chave do complemento é feat.id() (D4)."""
        class FakeFeature:
            def __init__(self, fid, pts):
                self._fid, self._pts = fid, pts

            def geometry(self):
                return self._pts

            def id(self):
                return self._fid

        feats = [FakeFeature(7, [(0, 0), (1000, 0)]), FakeFeature(8, [(1000, 0), (2000, 0)])]
        arcs = build_network(feats, complementos={8: {'maxspeed': '100'}})
        vel = {a.link_id: (a.params['vel_livre'], a.sources['vel_livre']) for a in arcs}
        self.assertEqual(vel[8], (108.0, 'complementar'))
        self.assertEqual(vel[7], (80.0, 'padrao'))

    def test_anchor_centroids_oneway_split_and_aon_routing(self):
        """anchor_centroids com link só-fw dividido no meio gera só pedaços fw
        e o AoN atravessa no sentido certo e não no oposto (D1)."""
        fw, bw = build_directed_arcs(
            link_id=1, points=[(0.0, 0.0), (1000.0, 0.0)],
            feature={'mao_unica': True, 'vel_livre': 100.0})
        self.assertIsNone(bw)

        # Link dividido em 3 pedaços por centróides projetados em x=300 e x=700
        net_arcs, connector_arcs, zone_node, report = anchor_centroids(
            [fw], [(300.0, -100.0), (700.0, 100.0)], max_dist_m=5000.0)

        self.assertEqual(len(net_arcs), 3)
        self.assertTrue(all(a.forward for a in net_arcs))
        self.assertEqual([a.arc_id for a in net_arcs],
                         [(1, 'fw', 0), (1, 'fw', 1), (1, 'fw', 2)])

        all_arcs = net_arcs + connector_arcs
        g = graph.build_graph(all_arcs)

        # Sentido direto (0 -> 1): deve alocar com sucesso pelo pedaço (1, 'fw', 1)
        flows_fwd, _hist, stats_fwd = assignment.assign(
            g, all_arcs, od_pairs=[(0, 1, 100.0)], method='aon',
            zone_node=zone_node)
        self.assertEqual(stats_fwd['allocated'], 1)
        self.assertEqual(stats_fwd['unreachable'], 0)
        idx_fw1 = g.index_of((1, 'fw', 1))
        self.assertEqual(flows_fwd[idx_fw1], 100.0)

        # Sentido oposto (1 -> 0): sem caminho reverso numa via de mão única
        flows_rev, _hist, stats_rev = assignment.assign(
            g, all_arcs, od_pairs=[(1, 0, 100.0)], method='aon',
            zone_node=zone_node)
        self.assertEqual(stats_rev['allocated'], 0)
        self.assertEqual(stats_rev['unreachable'], 1)
        self.assertEqual(flows_rev[idx_fw1], 0.0)
        self.assertEqual(sum(flows_rev), 0.0)

    def test_anchor_centroids_default_connector_params(self):
        """Sem argumentos de conector, valem as constantes 999 km/h e 999999 vph (D4)."""
        self.assertEqual(network.CONNECTOR_FFS_KMH, 999.0)
        self.assertEqual(network.CONNECTOR_CAPACITY_VPH, 999999.0)

        fw, bw = build_directed_arcs(
            link_id=1, points=[(0.0, 0.0), (1000.0, 0.0)])

        _net, connector_arcs, _zone_node, _report = anchor_centroids(
            [fw, bw], [(500.0, -200.0)], max_dist_m=5000.0)

        self.assertEqual(len(connector_arcs), 2)
        expected_t0 = calculate_free_flow_time(200.0, 999.0)
        for conn in connector_arcs:
            self.assertAlmostEqual(conn.t0, expected_t0)
            self.assertEqual(conn.capacity, 999999.0)

    def test_anchor_centroids_explicit_connector_params(self):
        """Valores explícitos de velocidade e capacidade aplicam-se nos dois sentidos (D4)."""
        fw, bw = build_directed_arcs(
            link_id=1, points=[(0.0, 0.0), (1000.0, 0.0)])

        _net, connector_arcs, _zone_node, _report = anchor_centroids(
            [fw, bw], [(500.0, -200.0)], max_dist_m=5000.0,
            connector_ffs_kmh=60.0, connector_capacity_vph=1500.0)

        self.assertEqual(len(connector_arcs), 2)
        self.assertEqual({conn.forward for conn in connector_arcs}, {True, False})
        expected_t0 = calculate_free_flow_time(200.0, 60.0)
        for conn in connector_arcs:
            self.assertAlmostEqual(conn.t0, expected_t0)
            self.assertEqual(conn.capacity, 1500.0)

    def test_anchor_centroids_non_positive_connector_params_raise_value_error(self):
        """Velocidade ou capacidade do conector <= 0 levanta ValueError (D4)."""
        fw, bw = build_directed_arcs(
            link_id=1, points=[(0.0, 0.0), (1000.0, 0.0)])

        for bad_ffs in (0, 0.0, -50.0):
            with self.assertRaises(ValueError):
                anchor_centroids(
                    [fw, bw], [(500.0, -200.0)], max_dist_m=5000.0,
                    connector_ffs_kmh=bad_ffs)

        for bad_cap in (0, 0.0, -100.0):
            with self.assertRaises(ValueError):
                anchor_centroids(
                    [fw, bw], [(500.0, -200.0)], max_dist_m=5000.0,
                    connector_capacity_vph=bad_cap)


class TestCapacidadeEmUcp(unittest.TestCase):
    """Capacidade em UCP/h no modo multiclasse (issue #4)."""

    PTS = [(0.0, 0.0), (1000.0, 0.0)]

    def test_sem_fhv_e_proveniencia_multiclasse(self):
        """Com 20 % de pesados, a capacidade é c_base·PHF (f_HV = 1)."""
        feature = {'pct_veic_pesados': 20.0, 'phf': 0.92, 'faixas': 1,
                   'tipo_pista': 'simples'}
        normal, _ = build_directed_arcs(1, self.PTS, feature=feature)
        ucp, _ = build_directed_arcs(1, self.PTS, feature=feature, capacidade_em_ucp=True)
        c_base = 1600.0 * 0.92  # min(1700, 3200 * 50 %) * PHF
        self.assertAlmostEqual(ucp.capacity, c_base, places=6)
        self.assertLess(normal.capacity, ucp.capacity)
        self.assertEqual(ucp.sources['pct_veic_pesados'], 'multiclasse')
        self.assertNotEqual(normal.sources.get('pct_veic_pesados'), 'multiclasse')

    def test_capacidade_informada_nao_muda(self):
        fw, _ = build_directed_arcs(1, self.PTS, feature={'capacidade': 1234.0},
                                    capacidade_em_ucp=True)
        self.assertEqual(fw.capacity, 1234.0)

    def test_build_network_repassa_e_resumo_ignora(self):
        from desire_lines.traffic.outputs import provenance_summary
        feats = [{'id': 1, 'geometry': self.PTS, 'attributes': {'pct_veic_pesados': 20.0}}]
        arcs = build_network(feats, capacidade_em_ucp=True)
        self.assertTrue(all(a.sources['pct_veic_pesados'] == 'multiclasse' for a in arcs))
        resumo = provenance_summary(arcs)
        self.assertEqual(set(resumo), {'oficial', 'complementar', 'padrao', 'usuario'})


class TestClasseFuncionalUrbanaNetwork(unittest.TestCase):
    """Capacidade e FFS urbanas por classe funcional em build_directed_arcs (A4)."""

    PTS = [(0.0, 0.0), (1000.0, 0.0)]

    def test_highway_primary_sem_outros_dados(self):
        """highway=primary sem outros dados ⇒ 2 faixas, 60 km/h, 1800 veíc/h, 'padrao', 'urbano'."""
        fw, bw = build_directed_arcs(1, self.PTS, feature={'highway': 'primary'})
        for arc in (fw, bw):
            self.assertEqual(arc.params['lanes'], 2)
            self.assertEqual(arc.sources['lanes'], 'padrao')
            self.assertAlmostEqual(arc.params['vel_livre'], 60.0)
            self.assertEqual(arc.sources['vel_livre'], 'padrao')
            self.assertAlmostEqual(arc.capacity, 1800.0)
            self.assertEqual(arc.sources['capacidade'], 'padrao')
            self.assertAlmostEqual(arc.t0, 1.0)  # 1 km a 60 km/h = 1 min
            self.assertEqual(arc.scope, 'urbano')
            self.assertEqual(arc.sources['classe_funcional'], 'oficial')

    def test_classes_e_links_tabela_a4(self):
        """Todas as classes da tabela A4 e variantes *_link usam cap/faixa × faixas e scope='urbano'."""
        casos = [
            ('motorway', 2, 90.0, 4000.0),
            ('motorway_link', 2, 90.0, 4000.0),
            ('trunk', 2, 80.0, 3600.0),
            ('primary_link', 2, 60.0, 1800.0),
            ('secondary', 1, 50.0, 800.0),
            ('secondary_link', 1, 50.0, 800.0),
            ('tertiary', 1, 40.0, 700.0),
            ('unclassified', 1, 40.0, 600.0),
            ('residential', 1, 30.0, 500.0),
            ('living_street', 1, 20.0, 300.0),
            ('service', 1, 20.0, 400.0),
        ]
        for hw, lanes_esp, ffs_esp, cap_esp in casos:
            fw, _ = build_directed_arcs(1, self.PTS, feature={'highway': hw})
            self.assertEqual(fw.params['lanes'], lanes_esp, hw)
            self.assertAlmostEqual(fw.params['vel_livre'], ffs_esp, msg=hw)
            self.assertAlmostEqual(fw.capacity, cap_esp, msg=hw)
            self.assertAlmostEqual(fw.t0, 60.0 / ffs_esp, msg=hw)
            self.assertEqual(fw.scope, 'urbano', hw)
            self.assertEqual(fw.sources['lanes'], 'padrao', hw)
            self.assertEqual(fw.sources['vel_livre'], 'padrao', hw)
            self.assertEqual(fw.sources['capacidade'], 'padrao', hw)

    def test_lanes_e_capacidade_do_usuario_vencem(self):
        """Campo lanes/capacidade na feição ou override do usuário vence o padrão da classe."""
        # lanes na feição (3 faixas × 900 = 2700)
        fw_l, _ = build_directed_arcs(1, self.PTS, feature={'highway': 'primary', 'lanes': 3})
        self.assertEqual(fw_l.params['lanes'], 3)
        self.assertEqual(fw_l.sources['lanes'], 'oficial')
        self.assertAlmostEqual(fw_l.capacity, 2700.0)
        self.assertEqual(fw_l.scope, 'urbano')

        # lanes por override do usuário
        fw_lu, _ = build_directed_arcs(
            1, self.PTS, feature={'highway': 'primary'}, overrides={'lanes': 4}
        )
        self.assertEqual(fw_lu.params['lanes'], 4)
        self.assertEqual(fw_lu.sources['lanes'], 'usuario')
        self.assertAlmostEqual(fw_lu.capacity, 3600.0)
        self.assertEqual(fw_lu.scope, 'urbano')

        # capacidade por override do usuário vence tabela da A4 e mantém scope='urbano'
        fw_cu, _ = build_directed_arcs(
            1, self.PTS, feature={'highway': 'primary'}, overrides={'capacidade': 2500.0}
        )
        self.assertAlmostEqual(fw_cu.capacity, 2500.0)
        self.assertEqual(fw_cu.sources['capacidade'], 'usuario')
        self.assertEqual(fw_cu.scope, 'urbano')

        # capacidade na feição vence tabela da A4
        fw_cf, _ = build_directed_arcs(
            1, self.PTS, feature={'highway': 'primary', 'capacidade': 2100.0}
        )
        self.assertAlmostEqual(fw_cf.capacity, 2100.0)
        self.assertEqual(fw_cf.sources['capacidade'], 'oficial')
        self.assertEqual(fw_cf.scope, 'urbano')

    def test_malha_sem_highway_da_exatamente_mesmo_arco_de_antes(self):
        """Sem classe funcional (ou com valor desconhecido), o caminho HCM fica intocado."""
        from desire_lines.traffic.hcm import segment_capacity

        # Rodovia padrão sem atributos
        fw_vazio, bw_vazio = build_directed_arcs(1, self.PTS, feature={})
        cap_hcm, scope_hcm = segment_capacity(fw_vazio.params)
        self.assertAlmostEqual(fw_vazio.capacity, cap_hcm)
        self.assertAlmostEqual(bw_vazio.capacity, cap_hcm)
        self.assertEqual(fw_vazio.scope, 'rodoviario')
        self.assertEqual(fw_vazio.scope, scope_hcm)
        self.assertEqual(fw_vazio.params['lanes'], 1)
        self.assertAlmostEqual(fw_vazio.params['vel_livre'], 80.0)
        self.assertAlmostEqual(fw_vazio.t0, calculate_free_flow_time(1000.0, 80.0))

        # Rodovia SNV/DER pista dupla sem highway
        fw_dup, _ = build_directed_arcs(2, self.PTS, feature={'TipoPista': 'DUP'})
        cap_dup, scope_dup = segment_capacity(fw_dup.params)
        self.assertAlmostEqual(fw_dup.capacity, cap_dup)
        self.assertEqual(fw_dup.scope, 'rodoviario')
        self.assertEqual(fw_dup.scope, scope_dup)
        self.assertEqual(fw_dup.params['lanes'], 2)
        self.assertAlmostEqual(fw_dup.params['vel_livre'], 100.0)
        self.assertAlmostEqual(fw_dup.t0, 0.6)

        # highway não reconhecido cai no mesmo arco HCM que sem highway
        fw_desc, _ = build_directed_arcs(3, self.PTS, feature={'highway': 'track'})
        self.assertAlmostEqual(fw_desc.capacity, fw_vazio.capacity)
        self.assertAlmostEqual(fw_desc.t0, fw_vazio.t0)
        self.assertEqual(fw_desc.scope, fw_vazio.scope)
        self.assertEqual(fw_desc.params['lanes'], fw_vazio.params['lanes'])
        self.assertEqual(fw_desc.params['vel_livre'], fw_vazio.params['vel_livre'])


if __name__ == '__main__':
    unittest.main()
