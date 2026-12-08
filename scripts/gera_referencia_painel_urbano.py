# coding=utf-8
"""Gera a referência de fluxos do painel de macrossimulação urbana (#31).

Roda alocações urbanas com o painel (classe passada em ``executa_cenarios``) e
grava os fluxos por arco em ``test/data/referencia_painel_urbano.json``. A
referência foi gerada com o ``TrafficAssignmentPanel`` ANTES da separação em
``HighwayPanel``/``UrbanPanel``; o teste de equivalência
(``test/test_urban_panel.py``) reexecuta os mesmos cenários com o ``UrbanPanel``
e exige os mesmos fluxos (tolerância de 1e-6).

Uso (da raiz do repositório)::

    QT_QPA_PLATFORM=offscreen python3 scripts/gera_referencia_painel_urbano.py

Cada cenário é uma chave do JSON; o valor é ``{chave do arco: fluxo}`` com a
chave ``<link_id>|<sentido>`` e o fluxo arredondado a 1e-6.
"""

import json
import os
import shutil
import sys
import tempfile
from unittest.mock import MagicMock, patch

AQUI = os.path.dirname(os.path.abspath(__file__))
RAIZ = os.path.abspath(os.path.join(AQUI, os.pardir))
CAMINHO_JSON = os.path.join(RAIZ, 'test', 'data', 'referencia_painel_urbano.json')

METODO_AON = 0
METODO_BFW = 4


# --------------------------------------------------------------------------
# Fixtures (mesmos padrões de test/test_traffic_panel.py)
# --------------------------------------------------------------------------

def _camadas_losango(demanda):
    """Rede em losango com interseção C=(700100, 4830000) e duas rotas C -> D.

    Padrão de ``_intersection_setup`` de test_traffic_panel.py.
    """
    from qgis.core import (
        QgsFeature, QgsGeometry, QgsPointXY, QgsVectorLayer,
    )

    via = QgsVectorLayer(
        'LineString?crs=EPSG:32614&field=link_id:string&field=vel_livre:double',
        'malha_inter', 'memory')
    segs = [
        ('L_in', [(700000.0, 4830000.0), (700100.0, 4830000.0)], 60.0),
        ('L_fast', [(700100.0, 4830000.0), (700200.0, 4830000.0)], 60.0),
        ('L_alt1', [(700100.0, 4830000.0), (700100.0, 4830150.0)], 60.0),
        ('L_alt2', [(700100.0, 4830150.0), (700200.0, 4830000.0)], 60.0),
    ]
    feats = []
    for lid, pts, vel in segs:
        feat = QgsFeature(via.fields())
        feat.setGeometry(QgsGeometry.fromPolylineXY(
            [QgsPointXY(x, y) for x, y in pts]))
        feat.setAttribute('link_id', lid)
        feat.setAttribute('vel_livre', vel)
        feats.append(feat)
    via.dataProvider().addFeatures(feats)
    via.updateExtents()

    cent = QgsVectorLayer(
        'Point?crs=EPSG:32614&field=zone_id:int', 'cent_inter', 'memory')
    cfeats = []
    for zid, (x, y) in [(1, (700000.0, 4830000.0)), (2, (700200.0, 4830000.0))]:
        feat = QgsFeature(cent.fields())
        feat.setGeometry(QgsGeometry.fromPointXY(QgsPointXY(x, y)))
        feat.setAttribute('zone_id', zid)
        cfeats.append(feat)
    cent.dataProvider().addFeatures(cfeats)
    cent.updateExtents()

    od = QgsVectorLayer(
        'None?field=origem:int&field=destino:int&field=fluxo:double',
        'od_inter', 'memory')
    mf = QgsFeature(od.fields())
    mf.setAttribute('origem', 1)
    mf.setAttribute('destino', 2)
    mf.setAttribute('fluxo', float(demanda))
    od.dataProvider().addFeatures([mf])
    return [via, cent, od]


def _camadas_laco(extra_campos='', atributos=None, spur=False):
    """Rede em laço com duas rotas A (400 m) e B (600 m), nós de grau 2.

    Padrão de ``_run_assignment_contracao``. ``atributos`` = lista com
    ``(highway, classe_funcional)`` por linha (8 linhas); ``spur`` acrescenta
    uma via ``motorway`` desconectada colada ao centróide da zona 1.
    """
    from qgis.core import (
        QgsFeature, QgsGeometry, QgsPointXY, QgsVectorLayer,
    )

    y0, y1 = 4830000.0, 4830100.0
    x0 = 700000.0
    linhas = [[(x0 + 100.0 * i, y0), (x0 + 100.0 * (i + 1), y0)] for i in range(4)]
    linhas += [
        [(x0, y0), (x0, y1)],
        [(x0, y1), (x0 + 200.0, y1)],
        [(x0 + 200.0, y1), (x0 + 400.0, y1)],
        [(x0 + 400.0, y1), (x0 + 400.0, y0)],
    ]
    campos = 'LineString?crs=EPSG:32614' + extra_campos
    via = QgsVectorLayer(campos, 'roads', 'memory')
    feats = []
    for i, ln in enumerate(linhas):
        feat = QgsFeature(via.fields())
        feat.setGeometry(QgsGeometry.fromPolylineXY(
            [QgsPointXY(x, y) for x, y in ln]))
        if atributos:
            feat.setAttributes(list(atributos[i]))
        feats.append(feat)
    if spur:
        feat = QgsFeature(via.fields())
        feat.setGeometry(QgsGeometry.fromPolylineXY(
            [QgsPointXY(x0 - 100.0, y0 - 3.0), QgsPointXY(x0 + 50.0, y0 - 3.0)]))
        feat.setAttributes(['motorway', 'motorway'])
        feats.append(feat)
    via.dataProvider().addFeatures(feats)
    via.updateExtents()

    cent = QgsVectorLayer(
        'Point?crs=EPSG:32614&field=zone_id:int', 'centroids', 'memory')
    cfeats = []
    for zid, (x, y) in [(1, (x0, y0 - 5.0)), (2, (x0 + 400.0, y0 - 5.0))]:
        feat = QgsFeature(cent.fields())
        feat.setGeometry(QgsGeometry.fromPointXY(QgsPointXY(x, y)))
        feat.setAttribute('zone_id', zid)
        cfeats.append(feat)
    cent.dataProvider().addFeatures(cfeats)
    cent.updateExtents()

    od = QgsVectorLayer(
        'None?field=origem:int&field=destino:int&field=fluxo:double',
        'od', 'memory')
    mf = QgsFeature(od.fields())
    mf.setAttributes([1, 2, 4000.0])
    od.dataProvider().addFeatures([mf])
    return [via, cent, od]


def _camadas_paralelas():
    """Duas rotas paralelas de 1 km (secondary e residential) entre as zonas."""
    from qgis.core import (
        QgsFeature, QgsGeometry, QgsPointXY, QgsVectorLayer,
    )

    x0, y0 = 300000.0, 7400000.0
    via = QgsVectorLayer(
        'LineString?crs=EPSG:31983&field=link_id:string&field=classe_funcional:string',
        'malha_urb_cls', 'memory')
    segs = [
        ('A1', 'secondary', [(x0, y0), (x0 + 500.0, y0 + 100.0)]),
        ('A2', 'secondary', [(x0 + 500.0, y0 + 100.0), (x0 + 1000.0, y0)]),
        ('B1', 'residential', [(x0, y0), (x0 + 500.0, y0 - 100.0)]),
        ('B2', 'residential', [(x0 + 500.0, y0 - 100.0), (x0 + 1000.0, y0)]),
    ]
    feats = []
    for lid, cls, pts in segs:
        feat = QgsFeature(via.fields())
        feat.setGeometry(QgsGeometry.fromPolylineXY(
            [QgsPointXY(x, y) for x, y in pts]))
        feat.setAttributes([lid, cls])
        feats.append(feat)
    via.dataProvider().addFeatures(feats)
    via.updateExtents()

    cent = QgsVectorLayer(
        'Point?crs=EPSG:31983&field=zone_id:int', 'cents_cls', 'memory')
    cfeats = []
    for zid, x in ((1, x0), (2, x0 + 1000.0)):
        feat = QgsFeature(cent.fields())
        feat.setGeometry(QgsGeometry.fromPointXY(QgsPointXY(x, y0)))
        feat.setAttributes([zid])
        cfeats.append(feat)
    cent.dataProvider().addFeatures(cfeats)
    cent.updateExtents()

    od = QgsVectorLayer(
        'None?field=origem:int&field=destino:int&field=fluxo:double',
        'od_cls', 'memory')
    mf = QgsFeature(od.fields())
    mf.setAttributes([1, 2, 3000.0])
    od.dataProvider().addFeatures([mf])
    return [via, cent, od]


# --------------------------------------------------------------------------
# Execução
# --------------------------------------------------------------------------

def _configura(painel, camadas, metodo, tmpdir, campo_id=None):
    via, cent, od = camadas
    painel.taOutputFile.setFilePath(os.path.join(tmpdir, 'out.gpkg'))
    painel.taNetFromLayer.setChecked(True)
    painel.taNetworkCombo.setLayer(via)
    if campo_id:
        painel.taIdField.setField(campo_id)
    painel.taCentroidsCombo.setLayer(cent)
    painel.taZoneIdField.setField('zone_id')
    painel.taMatrixCombo.setLayer(od)
    painel.taOriginField.setField('origem')
    painel.taDestField.setField('destino')
    painel.taValueField.setField('fluxo')
    painel.taMethod.setCurrentIndex(metodo)
    painel.taMaxIter.setValue(30)
    painel.taScenarioName.setText('')
    painel.taContractCheck.setChecked(False)
    painel.taIntersectionsCombo.setLayer(None)
    painel.taTurnsCombo.setLayer(None)
    painel.taOsmRestrictionsFile.setFilePath('')
    painel.taIntersectionFlowDelayCheck.setChecked(False)
    painel.taClassTableFile.setFilePath('')
    painel.taConectoresPorZona.setValue(1)
    painel.taClassesProibidasConector.setText('')


def _aloca(painel):
    """Roda ``run_assignment`` e devolve ``{arco: fluxo}`` da camada de arcos."""
    publicadas = []

    def _grava(camada, tabela):
        publicadas.append((tabela, camada))
        return camada

    painel._write_layer_to_gpkg = _grava
    mock_iface = MagicMock()
    with patch('desire_lines.traffic_panel.iface', mock_iface), \
         patch('desire_lines.ui_common.iface', mock_iface), \
         patch('desire_lines.ui_common.write_layer_to_gpkg_file'):
        painel.run_assignment()
    tipo, msg = painel.last_message
    if tipo not in ('success', 'warning'):
        raise RuntimeError('alocação falhou: {} {}'.format(tipo, msg))
    camada = None
    for tabela, lyr in publicadas:
        if not tabela.endswith(('_movimentos', '_skim')):
            camada = lyr
            break
    if camada is None:
        raise RuntimeError('camada de arcos não publicada: {}'.format(publicadas))
    fluxos = {}
    for feat in camada.getFeatures():
        chave = '{}|{}'.format(feat['link_id'], feat['sentido'])
        fluxos[chave] = round(float(feat['volume']), 6)
    return fluxos


def _roda(criar_painel, configurar, camadas, metodo, campo_id=None):
    """Cria o painel, configura, aloca e limpa."""
    from qgis.core import QgsProject
    from qgis.PyQt import sip

    projeto = QgsProject.instance()
    projeto.addMapLayers(camadas)
    tmpdir = tempfile.mkdtemp(prefix='desire_ref_')
    painel = criar_painel()
    try:
        _configura(painel, camadas, metodo, tmpdir, campo_id)
        configurar(painel)
        return _aloca(painel)
    finally:
        sip.delete(painel)
        projeto.removeAllMapLayers()
        shutil.rmtree(tmpdir, True)


def _ponto_c():
    return 700100.0, 4830000.0


def _cenario_1(criar_painel):
    """Controle de interseção (semáforo) + regras de conversão (proibição + penalidade)."""
    from qgis.core import (
        QgsFeature, QgsGeometry, QgsPointXY, QgsProject, QgsVectorLayer,
    )

    camadas = _camadas_losango(200.0)
    ctrl = QgsVectorLayer(
        'Point?crs=EPSG:32614&field=controle:string', 'controles', 'memory')
    cf = QgsFeature(ctrl.fields())
    cf.setGeometry(QgsGeometry.fromPointXY(QgsPointXY(*_ponto_c())))
    cf.setAttribute('controle', 'semaforo')
    ctrl.dataProvider().addFeatures([cf])
    ctrl.updateExtents()
    regras = QgsVectorLayer(
        'None?field=de_link:string&field=para_link:string'
        '&field=proibido:int&field=penalidade_s:double',
        'conversoes', 'memory')
    r1 = QgsFeature(regras.fields())
    r1.setAttributes(['L_in', 'L_alt1', 0, 35.0])
    r2 = QgsFeature(regras.fields())
    r2.setAttributes(['L_in', 'L_fast', 0, 10.0])
    regras.dataProvider().addFeatures([r1, r2])
    QgsProject.instance().addMapLayers([ctrl, regras])

    def cfg(p):
        p.taIntersectionsCombo.setLayer(ctrl)
        p.taTurnsCombo.setLayer(regras)

    return _roda(criar_painel, cfg, camadas, METODO_BFW, 'link_id')


def _cenario_2(criar_painel):
    """Restrição OSM no_straight_on (L_in -> L_fast proibido) desvia o fluxo."""
    from qgis.core import (
        QgsCoordinateReferenceSystem, QgsCoordinateTransform, QgsPointXY,
        QgsProject,
    )

    camadas = _camadas_losango(100.0)
    xf = QgsCoordinateTransform(
        QgsCoordinateReferenceSystem('EPSG:32614'),
        QgsCoordinateReferenceSystem('EPSG:4326'),
        QgsProject.instance())
    p_in = xf.transform(QgsPointXY(700000.0, 4830000.0))
    p_via = xf.transform(QgsPointXY(*_ponto_c()))
    p_fast = xf.transform(QgsPointXY(700200.0, 4830000.0))
    xml = """<?xml version="1.0" encoding="UTF-8"?>
<osm version="0.6">
  <node id="1" lat="{:.8f}" lon="{:.8f}"/>
  <node id="2" lat="{:.8f}" lon="{:.8f}"/>
  <node id="3" lat="{:.8f}" lon="{:.8f}"/>
  <way id="10"><nd ref="1"/><nd ref="2"/></way>
  <way id="20"><nd ref="2"/><nd ref="3"/></way>
  <relation id="99">
    <member type="way" ref="10" role="from"/>
    <member type="node" ref="2" role="via"/>
    <member type="way" ref="20" role="to"/>
    <tag k="type" v="restriction"/>
    <tag k="restriction" v="no_straight_on"/>
  </relation>
</osm>
""".format(p_in.y(), p_in.x(), p_via.y(), p_via.x(), p_fast.y(), p_fast.x())
    tmpdir = tempfile.mkdtemp(prefix='desire_ref_osm_')
    try:
        caminho = os.path.join(tmpdir, 'restrictions.osm')
        with open(caminho, 'w', encoding='utf-8') as fh:
            fh.write(xml)

        def cfg(p):
            p.taOsmRestrictionsFile.setFilePath(caminho)

        return _roda(criar_painel, cfg, camadas, METODO_BFW, 'link_id')
    finally:
        shutil.rmtree(tmpdir, True)


def _define_linha(painel, chave, valor):
    editor, fix, _campo = painel._traffic_param_widgets[chave]
    fix.setChecked(True)
    if hasattr(editor, 'setText'):
        editor.setText(str(valor))
    else:
        editor.setValue(float(valor))


def _cenario_3(criar_painel):
    """Atraso Akçelik de aproximação + VDF cônica e akcelik pelas linhas de parâmetro."""
    from qgis.core import (
        QgsFeature, QgsGeometry, QgsPointXY, QgsProject, QgsVectorLayer,
    )

    saida = {}
    for funcao in ('conica', 'akcelik'):
        camadas = _camadas_losango(3000.0)
        ctrl = QgsVectorLayer(
            'Point?crs=EPSG:32614&field=controle:string', 'controles', 'memory')
        cf = QgsFeature(ctrl.fields())
        cf.setGeometry(QgsGeometry.fromPointXY(QgsPointXY(*_ponto_c())))
        cf.setAttribute('controle', 'semaforo')
        ctrl.dataProvider().addFeatures([cf])
        ctrl.updateExtents()
        QgsProject.instance().addMapLayer(ctrl)

        def cfg(p, funcao=funcao, ctrl=ctrl):
            p.taIntersectionsCombo.setLayer(ctrl)
            p.taIntersectionFlowDelayCheck.setChecked(True)
            _define_linha(p, 'funcao_atraso', funcao)
            _define_linha(p, 'capacidade', 1200.0)
            if funcao == 'conica':
                _define_linha(p, 'conica_alpha', 6.0)
            else:
                _define_linha(p, 'akcelik_j', 0.3)
                _define_linha(p, 'akcelik_t', 1.5)

        fluxos = _roda(criar_painel, cfg, camadas, METODO_BFW, 'link_id')
        for k, v in fluxos.items():
            saida['{}:{}'.format(funcao, k)] = v
    return saida


def _cenario_4(criar_painel):
    """Tabela de classes CSV (inverte a atratividade das duas rotas)."""
    camadas = _camadas_paralelas()
    tmpdir = tempfile.mkdtemp(prefix='desire_ref_cls_')
    try:
        caminho = os.path.join(tmpdir, 'classes.csv')
        with open(caminho, 'w', encoding='utf-8') as fh:
            fh.write('classe,lanes,vel_livre,cap_faixa\n')
            fh.write('secondary,1,15,600\n')
            fh.write('residential,2,70,1500\n')

        def cfg(p):
            p.taClassTableFile.setFilePath(caminho)

        return _roda(criar_painel, cfg, camadas, METODO_BFW, 'link_id')
    finally:
        shutil.rmtree(tmpdir, True)


def _cenario_5(criar_painel):
    """2 conectores por zona + classes proibidas (via motorway colada ao centróide 1)."""
    camadas = _camadas_laco(
        extra_campos='&field=highway:string&field=classe_funcional:string',
        atributos=[('residential', 'residential')] * 8, spur=True)

    def cfg(p):
        p.taConectoresPorZona.setValue(2)
        p.taClassesProibidasConector.setText('motorway')

    return _roda(criar_painel, cfg, camadas, METODO_BFW)


def _cenario_6(criar_painel):
    """Contração de nós de grau 2 ligada com BFW."""
    camadas = _camadas_laco()

    def cfg(p):
        p.taContractCheck.setChecked(True)

    return _roda(criar_painel, cfg, camadas, METODO_BFW)


CENARIOS = {
    'controle_e_conversoes': _cenario_1,
    'restricoes_osm': _cenario_2,
    'atraso_akcelik_e_vdf': _cenario_3,
    'tabela_classes_csv': _cenario_4,
    'conectores_e_classes_proibidas': _cenario_5,
    'contracao_bfw': _cenario_6,
}


def executa_cenarios(criar_painel):
    """Roda todos os cenários com ``criar_painel()`` e devolve ``{cenario: fluxos}``."""
    return {nome: fn(criar_painel) for nome, fn in CENARIOS.items()}


def main():
    sys.path.insert(0, RAIZ)
    os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
    from test.utilities import get_qgis_app
    get_qgis_app()
    from desire_lines.traffic_panel import TrafficAssignmentPanel

    ref = executa_cenarios(lambda: TrafficAssignmentPanel(None))
    os.makedirs(os.path.dirname(CAMINHO_JSON), exist_ok=True)
    with open(CAMINHO_JSON, 'w', encoding='utf-8') as fh:
        json.dump(ref, fh, indent=1, sort_keys=True, ensure_ascii=False)
        fh.write('\n')
    for nome, fluxos in ref.items():
        print('{}: {} arcos, soma {:.3f}'.format(
            nome, len(fluxos), sum(fluxos.values())))
    print('gravado em', CAMINHO_JSON)


if __name__ == '__main__':
    main()
