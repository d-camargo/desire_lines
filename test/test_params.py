# coding=utf-8
"""Testes unitários para o módulo de parâmetros (params.py)."""

import os
import tempfile
import unittest
from desire_lines.traffic.params import (
    CAPACIDADE_POR_FAIXA_CLASSE,
    PADRAO_POR_CLASSE,
    PARAMS,
    _classe,
    _coerce_value,
    _get_attribute_from_feature,
    ler_tabela_classes,
    resolve,
)


class TestParamsCatalog(unittest.TestCase):
    """Testa a integridade do catálogo declarativo PARAMS."""

    def test_catalog_structure(self):
        """Verifica se todo item de PARAMS possui default e unidade."""
        self.assertIn('urbano', PARAMS)
        self.assertEqual(PARAMS['urbano']['default'], False)

        for param_id, spec in PARAMS.items():
            self.assertIn('default', spec, f"Parâmetro {param_id} não possui 'default'")
            self.assertIn('unidade', spec, f"Parâmetro {param_id} não possui 'unidade'")
            self.assertIn('rotulo', spec, f"Parâmetro {param_id} não possui 'rotulo'")
            self.assertIn('tipo', spec, f"Parâmetro {param_id} não possui 'tipo'")
            self.assertIn('campos_candidatos', spec, f"Parâmetro {param_id} não possui 'campos_candidatos'")
            self.assertIsInstance(spec['unidade'], str)


class TestParamsResolve(unittest.TestCase):
    """Testa a resolução de parâmetros e origens ('padrao', 'oficial', 'usuario')."""

    def test_resolve_padrao(self):
        """Quando nem a feição nem overrides possuem dados, deve usar 'padrao'."""
        valores, origens = resolve(feature={}, overrides={})
        for param_id, spec in PARAMS.items():
            self.assertEqual(origens[param_id], 'padrao')
            self.assertEqual(valores[param_id], spec['default'])

    def test_resolve_oficial(self):
        """Quando a feição traz atributos oficiais, a origem deve ser 'oficial'."""
        feature = {
            'travessia_urbana': True,
            'pista': 'duplicada',
            'faixas': 2,
            'vel_livre': 110.0,
        }
        valores, origens = resolve(feature=feature, overrides={})

        self.assertEqual(origens['urbano'], 'oficial')
        self.assertEqual(valores['urbano'], True)

        self.assertEqual(origens['lanes'], 'oficial')
        self.assertEqual(valores['lanes'], 2)

        self.assertEqual(origens['vel_livre'], 'oficial')
        self.assertEqual(valores['vel_livre'], 110.0)

        # Outros parâmetros não informados continuam como 'padrao'
        self.assertEqual(origens['largura_faixa'], 'padrao')
        self.assertEqual(valores['largura_faixa'], 3.5)

    def test_resolve_usuario(self):
        """Overrides do usuário devem ter precedência e indicar origem 'usuario'."""
        feature = {
            'travessia_urbana': False,
            'vel_livre': 80.0,
        }
        overrides = {
            'urbano': True,
            'vel_livre': 120.0,
        }
        valores, origens = resolve(feature=feature, overrides=overrides)

        self.assertEqual(origens['urbano'], 'usuario')
        self.assertEqual(valores['urbano'], True)

        self.assertEqual(origens['vel_livre'], 'usuario')
        self.assertEqual(valores['vel_livre'], 120.0)

    def test_resolve_capacidade_tempo_livre_mao_unica_candidatos(self):
        """Testa resolução de candidatos para capacidade, tempo_livre e mao_unica (D1)."""
        for cand in ['capacidade', 'capacity', 'cap', 'capacidade_vph']:
            val, orig = resolve(feature={cand: 2200.0})
            self.assertEqual(val['capacidade'], 2200.0)
            self.assertEqual(orig['capacidade'], 'oficial')

        for cand in ['tempo_livre', 'free_flow_time', 'fft', 't0']:
            val, orig = resolve(feature={cand: 4.5})
            self.assertEqual(val['tempo_livre'], 4.5)
            self.assertEqual(orig['tempo_livre'], 'oficial')

        for cand in ['mao_unica', 'oneway', 'one_way', 'sentido_unico']:
            val, orig = resolve(feature={cand: 1})
            self.assertTrue(val['mao_unica'])
            self.assertEqual(orig['mao_unica'], 'oficial')

    def test_resolve_defaults_sentinelas(self):
        """Sem atributos, capacidade e tempo_livre devem ser 0.0 e mao_unica False (D1)."""
        val, orig = resolve(feature={})
        self.assertEqual(val['capacidade'], 0.0)
        self.assertEqual(orig['capacidade'], 'padrao')
        self.assertEqual(val['tempo_livre'], 0.0)
        self.assertEqual(orig['tempo_livre'], 'padrao')
        self.assertEqual(val['mao_unica'], False)
        self.assertEqual(orig['mao_unica'], 'padrao')

    def test_resolve_field_map_campo_fora_dos_candidatos(self):
        """Campo mapeado fora dos candidatos vira valor 'oficial' (D2)."""
        self.assertNotIn('cap_x', PARAMS['capacidade']['campos_candidatos'])
        val, orig = resolve(feature={'cap_x': 1800.0},
                            field_map={'capacidade': 'cap_x'})
        self.assertEqual(val['capacidade'], 1800.0)
        self.assertEqual(orig['capacidade'], 'oficial')
        # Sem field_map o campo é ignorado (retrocompatível)
        val, orig = resolve(feature={'cap_x': 1800.0})
        self.assertEqual(orig['capacidade'], 'padrao')

    def test_resolve_field_map_null_cai_para_padrao(self):
        """NULL no campo mapeado cai para candidatos → padrão (D2)."""
        val, orig = resolve(feature={'cap_x': None},
                            field_map={'capacidade': 'cap_x'})
        self.assertEqual(val['capacidade'], PARAMS['capacidade']['default'])
        self.assertEqual(orig['capacidade'], 'padrao')


class TestParamsCascata(unittest.TestCase):
    """Cascata de resolução em 8 etapas e origem 'complementar' (D4)."""

    def _assert_pista_dupla_padrao(self, feature):
        val, orig = resolve(feature=feature)
        self.assertEqual(val['tipo_segmento'], 'pista_dupla')
        self.assertEqual(orig['tipo_segmento'], 'oficial')
        self.assertEqual(val['lanes'], 2)
        self.assertEqual(orig['lanes'], 'padrao')
        self.assertEqual(val['vel_livre'], 100)
        self.assertEqual(orig['vel_livre'], 'padrao')

    def test_a_feicao_padronizada(self):
        """(a) Malha padronizada: pista_dupla oficial, lanes/vel_livre por classe."""
        self._assert_pista_dupla_padrao({'tipo_segmento': 'pista_dupla', 'lanes': None})

    def test_b_feicao_bruta_gpkg_antigo(self):
        """(b) Atributo bruto do DER (GPKG antigo) é traduzido na hora."""
        self._assert_pista_dupla_padrao({'TipoPista': 'DUP'})

    def test_c_override_vence_dado(self):
        """(c) Parâmetro fixado vence o dado oficial."""
        val, orig = resolve(feature={'TipoPista': 'DUP', 'lanes': 3},
                            overrides={'tipo_segmento': '2_faixas', 'lanes': 1})
        self.assertEqual((val['tipo_segmento'], orig['tipo_segmento']), ('2_faixas', 'usuario'))
        self.assertEqual((val['lanes'], orig['lanes']), (1, 'usuario'))

    def test_d_field_map_vence_traducao(self):
        """(d) Campo mapeado vence a tradução automática."""
        val, orig = resolve(feature={'TipoPista': 'DUP', 'meu_tipo': '2_faixas'},
                            field_map={'tipo_segmento': 'meu_tipo'})
        self.assertEqual((val['tipo_segmento'], orig['tipo_segmento']), ('2_faixas', 'oficial'))

    def test_e_complemento(self):
        """(e) Complemento OSM preenche lanes/mao_unica como 'complementar'."""
        val, orig = resolve(feature={'tipo_segmento': '2_faixas'},
                            complemento={'lanes': '3', 'oneway': 'yes'})
        self.assertEqual((val['lanes'], orig['lanes']), (3, 'complementar'))
        self.assertEqual((val['mao_unica'], orig['mao_unica']), (True, 'complementar'))
        self.assertEqual(orig['tipo_segmento'], 'oficial')

    def test_f_oficial_vence_complemento(self):
        """(f) Dado oficial da feição vence o complemento."""
        val, orig = resolve(feature={'lanes': 2, 'vel_livre': 90},
                            complemento={'lanes': '3', 'oneway': 'yes', 'maxspeed': '110'})
        self.assertEqual((val['lanes'], orig['lanes']), (2, 'oficial'))
        self.assertEqual((val['vel_livre'], orig['vel_livre']), (90.0, 'oficial'))

    def test_g_defaults_sem_dado(self):
        """(g) Valor onde não há dado vira 'usuario'; dado oficial vence o default."""
        val, orig = resolve(feature={}, defaults={'pct_veic_pesados': 35})
        self.assertEqual((val['pct_veic_pesados'], orig['pct_veic_pesados']), (35.0, 'usuario'))
        val, orig = resolve(feature={'pct_pesados': 12}, defaults={'pct_veic_pesados': 35})
        self.assertEqual((val['pct_veic_pesados'], orig['pct_veic_pesados']), (12.0, 'oficial'))

    def test_h_sem_nada_padrao_por_classe(self):
        """(h) Sem dado: padrão por classe para lanes/vel_livre, catálogo no resto."""
        val, orig = resolve()
        cls = PADRAO_POR_CLASSE['pista_simples_pavimentada']
        self.assertEqual(val['lanes'], cls['lanes'])
        self.assertEqual(val['vel_livre'], cls['vel_livre'])
        self.assertEqual(val['terreno'], PARAMS['terreno']['default'])
        self.assertTrue(all(o == 'padrao' for o in orig.values()))
        # Não pavimentada: vel_livre 60, lanes 1
        val, orig = resolve(feature={'TipoPista': 'IMP'})
        self.assertEqual((val['pavimentado'], orig['pavimentado']), (False, 'oficial'))
        self.assertEqual((val['lanes'], val['vel_livre']), (1, 60.0))
        self.assertEqual(orig['vel_livre'], 'padrao')

    def test_i_perimetro_na(self):
        """(i) PerimetroU='Nã' (DER-SP truncado) → urbano=False."""
        val, orig = resolve(feature={'PerimetroU': 'Nã'})
        self.assertEqual((val['urbano'], orig['urbano']), (False, 'oficial'))

    def test_j_qgsfeature_null_cai_para_etapa_seguinte(self):
        """(j) QgsFeature de camada de memória com lanes NULL segue a cascata."""
        from test.utilities import get_qgis_app
        get_qgis_app()
        from qgis.core import QgsVectorLayer, QgsFeature
        layer = QgsVectorLayer(
            'LineString?crs=EPSG:31983&field=tipo_segmento:string&field=lanes:integer',
            'malha', 'memory')
        feat = QgsFeature(layer.fields())
        feat.setAttribute('tipo_segmento', 'pista_dupla')
        layer.dataProvider().addFeatures([feat])
        lida = next(layer.getFeatures())
        val, orig = resolve(feature=lida, complemento={'lanes': '3', 'oneway': 'yes'})
        self.assertEqual((val['tipo_segmento'], orig['tipo_segmento']), ('pista_dupla', 'oficial'))
        self.assertEqual((val['lanes'], orig['lanes']), (3, 'complementar'))
        val, orig = resolve(feature=lida)
        self.assertEqual((val['lanes'], orig['lanes']), (2, 'padrao'))

    def test_id_em_campos_candidatos(self):
        """Todo parâmetro tem o próprio id em campos_candidatos (malha padronizada)."""
        for param_id, spec in PARAMS.items():
            self.assertIn(param_id, spec['campos_candidatos'])

    def test_valor_que_nao_converte_segue_cascata(self):
        """Valor inválido não para a cascata: cai para o complemento."""
        val, orig = resolve(feature={'lanes': 'muitas'}, complemento={'faixas': 2})
        self.assertEqual((val['lanes'], orig['lanes']), (2, 'complementar'))


class TestParamsSrcPadrao(unittest.TestCase):
    """`src_<p>='padrao'` na feição pula as etapas 2–4 para `p` (D2)."""

    FEICAO = {'tipo_segmento': 'pista_dupla', 'src_tipo_segmento': 'oficial',
              'lanes': 1, 'src_lanes': 'padrao'}

    def test_a_padrao_por_classe_vence_valor_gravado(self):
        """(a) Padrão por classe da dupla vence o 1 gravado como 'padrao'."""
        val, orig = resolve(feature=dict(self.FEICAO))
        self.assertEqual((val['tipo_segmento'], orig['tipo_segmento']), ('pista_dupla', 'oficial'))
        self.assertEqual((val['lanes'], orig['lanes']), (2, 'padrao'))

    def test_b_defaults(self):
        """(b) Valor onde não há dado vence o gravado como 'padrao'."""
        val, orig = resolve(feature=dict(self.FEICAO), defaults={'lanes': 3})
        self.assertEqual((val['lanes'], orig['lanes']), (3, 'usuario'))

    def test_c_complemento(self):
        """(c) Complemento vence o gravado como 'padrao'."""
        val, orig = resolve(feature=dict(self.FEICAO),
                            complemento={'lanes': 4, 'oneway': 'yes'})
        self.assertEqual((val['lanes'], orig['lanes']), (4, 'complementar'))

    def test_d_src_oficial(self):
        """(d) src_lanes='oficial' mantém o valor da feição."""
        val, orig = resolve(feature={'lanes': 3, 'src_lanes': 'oficial'})
        self.assertEqual((val['lanes'], orig['lanes']), (3, 'oficial'))

    def test_e_sem_src_malha_antiga(self):
        """(e) Sem src_* (malha 0.10.0): comportamento de antes."""
        val, orig = resolve(feature={'lanes': 3})
        self.assertEqual((val['lanes'], orig['lanes']), (3, 'oficial'))

    def test_f_caixa_e_espacos(self):
        """(f) 'SRC_LANES': ' Padrao ' tem o mesmo efeito de (a)."""
        feicao = {'tipo_segmento': 'pista_dupla', 'src_tipo_segmento': 'oficial',
                  'lanes': 1, 'SRC_LANES': ' Padrao '}
        val, orig = resolve(feature=feicao)
        self.assertEqual((val['lanes'], orig['lanes']), (2, 'padrao'))

    def test_g_field_map_ignorado(self):
        """(g) Campo mapeado também é ignorado; a etapa 7 dá o valor."""
        val, orig = resolve(feature={'vel_livre': 110, 'src_vel_livre': 'padrao'},
                            field_map={'vel_livre': 'vel_livre'})
        cls = PADRAO_POR_CLASSE['pista_simples_pavimentada']
        self.assertEqual((val['vel_livre'], orig['vel_livre']), (cls['vel_livre'], 'padrao'))


class TestCoerceBool(unittest.TestCase):
    """_coerce_value(bool) (D4)."""

    def test_falsos_com_acento(self):
        for s in ('nã', 'nao', 'não', 'Não ', 'NAO'):
            self.assertFalse(_coerce_value(s, bool))

    def test_string_desconhecida_levanta(self):
        with self.assertRaises(ValueError):
            _coerce_value('talvez', bool)

    def test_numero_e_bool(self):
        self.assertTrue(_coerce_value(1, bool))
        self.assertFalse(_coerce_value(0, bool))
        self.assertTrue(_coerce_value(True, bool))


class TestGetAttributeFromFeature(unittest.TestCase):
    """Testa busca de atributos em feições com _get_attribute_from_feature."""

    def test_getitem_keyerror_fallback(self):
        """(a) Objeto com __getitem__ que levanta KeyError para um candidato e devolve valor para outro acha o segundo."""
        class ContainerWithMissingKey:
            def __getitem__(self, key):
                if key == 'campo2':
                    return 'valor_encontrado'
                raise KeyError(key)

        feat = ContainerWithMissingKey()
        val, found = _get_attribute_from_feature(feat, ['campo1', 'campo2'])
        self.assertTrue(found)
        self.assertEqual(val, 'valor_encontrado')

    def test_object_without_getitem(self):
        """(b) Objeto sem __getitem__ retorna (None, False) sem exceção."""
        class DummyObject:
            pass

        feat = DummyObject()
        val, found = _get_attribute_from_feature(feat, ['campo1', 'campo2'])
        self.assertFalse(found)
        self.assertIsNone(val)

    def test_getitem_runtimeerror_propagates(self):
        """(c) __getitem__ que levanta RuntimeError propaga a exceção."""
        class BuggyContainer:
            def __getitem__(self, key):
                raise RuntimeError("Falha interna inesperada")

        feat = BuggyContainer()
        with self.assertRaises(RuntimeError):
            _get_attribute_from_feature(feat, ['campo1'])


class TestClasseFuncionalUrbana(unittest.TestCase):
    """Classe funcional urbana na primeira passada e tabela da A4."""

    TABELA_A4 = {
        'motorway': (2, 80.0, 2000.0),
        'trunk': (2, 80.0, 1800.0),
        'primary': (2, 60.0, 900.0),
        'secondary': (1, 60.0, 800.0),
        'tertiary': (1, 40.0, 700.0),
        'unclassified': (1, 40.0, 600.0),
        'residential': (1, 30.0, 500.0),
        'living_street': (1, 30.0, 300.0),
        'service': (1, 30.0, 400.0),
    }

    def test_param_e_candidatos(self):
        """classe_funcional está no catálogo com os candidatos esperados da A4."""
        spec = PARAMS['classe_funcional']
        self.assertIs(spec['tipo'], str)
        self.assertEqual(spec['default'], '')
        self.assertEqual(
            spec['campos_candidatos'],
            ['classe_funcional', 'highway', 'fclass', 'hierarquia', 'classe_via'],
        )
        for cand in spec['campos_candidatos']:
            val, orig = resolve(feature={cand: 'primary'})
            self.assertEqual(val['classe_funcional'], 'primary')
            self.assertEqual(orig['classe_funcional'], 'oficial')

    def test_tabela_a4_padrao_e_capacidade_por_faixa(self):
        """PADRAO_POR_CLASSE e CAPACIDADE_POR_FAIXA_CLASSE batem exatamente com a A4."""
        self.assertEqual(set(CAPACIDADE_POR_FAIXA_CLASSE), set(self.TABELA_A4))
        for classe, (lanes, ffs, cap_faixa) in self.TABELA_A4.items():
            self.assertEqual(PADRAO_POR_CLASSE[classe]['lanes'], lanes)
            self.assertEqual(PADRAO_POR_CLASSE[classe]['vel_livre'], ffs)
            self.assertEqual(CAPACIDADE_POR_FAIXA_CLASSE[classe], cap_faixa)

    def test_highway_primary_sem_outros_dados(self):
        """highway=primary sem outros dados ⇒ 2 faixas, 60 km/h, proveniência 'padrao'."""
        val, orig = resolve(feature={'highway': 'primary'})
        self.assertEqual((val['classe_funcional'], orig['classe_funcional']), ('primary', 'oficial'))
        self.assertEqual((val['lanes'], orig['lanes']), (2, 'padrao'))
        self.assertEqual((val['vel_livre'], orig['vel_livre']), (60.0, 'padrao'))
        self.assertEqual((val['capacidade'], orig['capacidade']), (0.0, 'padrao'))

    def test_link_cai_na_classe_base(self):
        """Classes *_link são normalizadas para a classe base em _classe e resolve."""
        for base in ('motorway', 'trunk', 'primary', 'secondary', 'tertiary'):
            self.assertEqual(_classe({'classe_funcional': f'{base}_link'}), base)
        self.assertEqual(_classe({'classe_funcional': '  PRIMARY_LINK '}), 'primary')

        val, orig = resolve(feature={'highway': 'trunk_link'})
        self.assertEqual((val['lanes'], orig['lanes']), (2, 'padrao'))
        self.assertEqual((val['vel_livre'], orig['vel_livre']), (80.0, 'padrao'))

    def test_classe_desconhecida_ou_ausente_mantem_regra_rodoviaria(self):
        """Sem classe reconhecida, _classe cai na regra rodoviária atual."""
        self.assertEqual(
            _classe({'classe_funcional': 'track', 'tipo_segmento': 'pista_dupla', 'pavimentado': True}),
            'pista_dupla',
        )
        self.assertEqual(
            _classe({'classe_funcional': 'desconhecida_link', 'pavimentado': False}),
            'nao_pavimentada',
        )
        val, orig = resolve(feature={'highway': 'track'})
        self.assertEqual((val['lanes'], orig['lanes']), (1, 'padrao'))
        self.assertEqual((val['vel_livre'], orig['vel_livre']), (80.0, 'padrao'))

    def test_usuario_e_campo_vencem_padrao_da_classe(self):
        """lanes/vel_livre da feição ou do usuário (override/default) vencem o padrão."""
        val, orig = resolve(feature={'highway': 'primary', 'lanes': 4})
        self.assertEqual((val['lanes'], orig['lanes']), (4, 'oficial'))
        self.assertEqual((val['vel_livre'], orig['vel_livre']), (60.0, 'padrao'))

        val, orig = resolve(
            feature={'highway': 'primary'},
            overrides={'lanes': 3, 'vel_livre': 70.0},
        )
        self.assertEqual((val['lanes'], orig['lanes']), (3, 'usuario'))
        self.assertEqual((val['vel_livre'], orig['vel_livre']), (70.0, 'usuario'))

        val, orig = resolve(feature={'highway': 'primary'}, defaults={'lanes': 3})
        self.assertEqual((val['lanes'], orig['lanes']), (3, 'usuario'))

        # Override de classe_funcional na primeira passada guia a segunda passada
        val, orig = resolve(feature={}, overrides={'classe_funcional': 'residential'})
        self.assertEqual((val['classe_funcional'], orig['classe_funcional']), ('residential', 'usuario'))
        self.assertEqual((val['lanes'], orig['lanes']), (1, 'padrao'))
        self.assertEqual((val['vel_livre'], orig['vel_livre']), (30.0, 'padrao'))


class TestTabelaClasses(unittest.TestCase):
    """Leitura de CSV de tabela por classe e resolução com origem 'usuario' (decisão 5)."""

    def _escrever_csv(self, conteudo):
        fd, caminho = tempfile.mkstemp(suffix='.csv')
        os.close(fd)
        self.addCleanup(lambda: os.path.exists(caminho) and os.remove(caminho))
        with open(caminho, 'w', encoding='utf-8', newline='') as fh:
            fh.write(conteudo)
        return caminho

    def test_ler_tabela_classes_valida(self):
        """Lê CSV válido (incluindo espaços, caixa mista, linha em branco e colunas parciais)."""
        caminho = self._escrever_csv(
            "\ufeffClasse, Lanes, Vel_Livre, Cap_Faixa\n"
            "primary, 3, 70, 1100\n"
            "\n"
            "SECONDARY, 2, 55.5, 850\n"
            "residential, , 25, \n"
        )
        tabela = ler_tabela_classes(caminho)
        self.assertEqual(
            tabela,
            {
                'primary': {'lanes': 3, 'vel_livre': 70.0, 'cap_faixa': 1100.0},
                'secondary': {'lanes': 2, 'vel_livre': 55.5, 'cap_faixa': 850.0},
                'residential': {'vel_livre': 25.0},
            },
        )

    def test_ler_tabela_classes_separador_ponto_virgula(self):
        """Aceita CSV com separador ';' e vírgula decimal."""
        caminho = self._escrever_csv(
            "classe;lanes;vel_livre;cap_faixa\n"
            "tertiary;2;45,5;750,5\n"
        )
        tabela = ler_tabela_classes(caminho)
        self.assertEqual(
            tabela,
            {'tertiary': {'lanes': 2, 'vel_livre': 45.5, 'cap_faixa': 750.5}},
        )

    def test_ler_tabela_classes_classe_desconhecida_levanta_com_linha(self):
        """Classe desconhecida levanta ValueError citando o número da linha."""
        caminho = self._escrever_csv(
            "classe,lanes,vel_livre,cap_faixa\n"
            "primary,2,60,900\n"
            "avenida_especial,2,50,800\n"
        )
        with self.assertRaises(ValueError) as ctx:
            ler_tabela_classes(caminho)
        msg = str(ctx.exception)
        self.assertIn('3', msg)
        self.assertIn('avenida_especial', msg)

    def test_ler_tabela_classes_valores_invalidos_levantam_com_linha(self):
        """Valores inválidos em lanes/vel_livre/cap_faixa levantam ValueError com a linha."""
        casos = [
            "primary,0,60,900\n",
            "primary,-1,60,900\n",
            "primary,1.5,60,900\n",
            "primary,duas,60,900\n",
            "primary,2,0,900\n",
            "primary,2,-40,900\n",
            "primary,2,rapido,900\n",
            "primary,2,nan,900\n",
            "primary,2,inf,900\n",
            "primary,2,60,0\n",
            "primary,2,60,-100\n",
            "primary,2,60,alta\n",
            "primary,,,\n",
            "primary,2,60\n",
        ]
        for linha_ruim in casos:
            caminho = self._escrever_csv(
                "classe,lanes,vel_livre,cap_faixa\n"
                "secondary,1,60,800\n"
                + linha_ruim
            )
            with self.assertRaises(ValueError, msg=linha_ruim) as ctx:
                ler_tabela_classes(caminho)
            self.assertIn('3', str(ctx.exception), linha_ruim)

    def test_ler_tabela_classes_cabecalho_invalido_ou_vazio(self):
        """Arquivo vazio ou sem colunas obrigatórias levanta ValueError com a linha."""
        vazio = self._escrever_csv("   \n\n")
        with self.assertRaises(ValueError) as ctx:
            ler_tabela_classes(vazio)
        self.assertIn('1', str(ctx.exception))

        sem_cap = self._escrever_csv("classe,lanes,vel_livre\nprimary,2,60\n")
        with self.assertRaises(ValueError) as ctx:
            ler_tabela_classes(sem_cap)
        self.assertIn('1', str(ctx.exception))
        self.assertIn('cap_faixa', str(ctx.exception))

    def test_resolve_com_tabela_classes_origem_e_precedencia(self):
        """tabela_classes dá origem 'usuario'; feição ('oficial') e override vencem; ausentes ficam 'padrao'."""
        tabela = {
            'primary': {'lanes': 3, 'vel_livre': 70.0, 'cap_faixa': 1100.0},
            'secondary': {'vel_livre': 50.0},
        }

        # Sem atributos na feição: tabela do usuário vence PADRAO_POR_CLASSE com origem 'usuario'
        val, orig = resolve(feature={'highway': 'primary'}, tabela_classes=tabela)
        self.assertEqual((val['lanes'], orig['lanes']), (3, 'usuario'))
        self.assertEqual((val['vel_livre'], orig['vel_livre']), (70.0, 'usuario'))

        # Variante *_link cai na classe base e também usa a tabela do usuário
        val, orig = resolve(feature={'highway': 'primary_link'}, tabela_classes=tabela)
        self.assertEqual((val['lanes'], orig['lanes']), (3, 'usuario'))
        self.assertEqual((val['vel_livre'], orig['vel_livre']), (70.0, 'usuario'))

        # Entrada parcial: apenas vel_livre vem da tabela ('usuario'), lanes fica 'padrao'
        val, orig = resolve(feature={'highway': 'secondary'}, tabela_classes=tabela)
        self.assertEqual((val['lanes'], orig['lanes']), (1, 'padrao'))
        self.assertEqual((val['vel_livre'], orig['vel_livre']), (50.0, 'usuario'))

        # Classe fora da tabela mantém PADRAO_POR_CLASSE ('padrao')
        val, orig = resolve(feature={'highway': 'residential'}, tabela_classes=tabela)
        self.assertEqual((val['lanes'], orig['lanes']), (1, 'padrao'))
        self.assertEqual((val['vel_livre'], orig['vel_livre']), (30.0, 'padrao'))

        # Atributos na feição vencem tabela_classes com origem 'oficial'
        val, orig = resolve(
            feature={'highway': 'primary', 'lanes': 4, 'vel_livre': 55.0},
            tabela_classes=tabela,
        )
        self.assertEqual((val['lanes'], orig['lanes']), (4, 'oficial'))
        self.assertEqual((val['vel_livre'], orig['vel_livre']), (55.0, 'oficial'))

        # Override vence feição e tabela_classes com origem 'usuario'
        val, orig = resolve(
            feature={'highway': 'primary', 'lanes': 4},
            overrides={'lanes': 5, 'vel_livre': 80.0},
            tabela_classes=tabela,
        )
        self.assertEqual((val['lanes'], orig['lanes']), (5, 'usuario'))
        self.assertEqual((val['vel_livre'], orig['vel_livre']), (80.0, 'usuario'))

        # Feição sem classe urbana não é afetada pela tabela urbana
        val, orig = resolve(feature={'TipoPista': 'DUP'}, tabela_classes=tabela)
        self.assertEqual((val['lanes'], orig['lanes']), (2, 'padrao'))
        self.assertEqual((val['vel_livre'], orig['vel_livre']), (100.0, 'padrao'))


if __name__ == '__main__':
    unittest.main()
