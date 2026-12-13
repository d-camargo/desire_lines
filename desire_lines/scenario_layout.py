# coding=utf-8
"""Layout de impressão de 5 folhas para comparação de cenários (issue #2).

Usa `qgis.core`, por isso fica fora de `traffic/`. Todo texto visível passa
por `QCoreApplication.translate('TrafficAssignmentPanel', '<literal>')`, com
literal, para o pylupdate extrair; as traduções moram em `i18n/pt.ts`.
"""

import configparser
import os
from datetime import datetime

from qgis.core import (
    Qgis,
    QgsApplication,
    QgsCoordinateTransform,
    QgsLayoutFrame,
    QgsLayoutItemLabel,
    QgsLayoutItemLegend,
    QgsLayoutItemManualTable,
    QgsLayoutItemMap,
    QgsLayoutItemPage,
    QgsLayoutItemPicture,
    QgsLayoutItemScaleBar,
    QgsLayoutPoint,
    QgsLayoutSize,
    QgsLayoutTableColumn,
    QgsMessageLog,
    QgsPrintLayout,
    QgsRectangle,
    QgsScaleBarSettings,
    QgsTableCell,
    QgsTextFormat,
)
from qgis.PyQt.QtCore import QCoreApplication, QLocale, QRectF
from qgis.PyQt.QtGui import QFont

from .traffic.scenarios import (
    LOS_ORDEM,
    diferenca_indicadores,
    maiores_variacoes,
    resumo_mudancas,
)

N_FOLHAS = 5
LARGURA = 297.0
ALTURA = 210.0
MARGEM = 10.0
TOP_N_MAX = 40
_LOG_TAG = 'Desire Lines'


def _log(mensagem):
    """Registra no log do QGIS (aba Desire Lines)."""
    QgsMessageLog.logMessage(mensagem, _LOG_TAG)


def _enum(obj, escopo, legado):
    """Resolve um enum que mudou entre Qt5/QGIS 3 e Qt6/QGIS 4.

    Tenta o caminho com escopo (`'Scoped.Name'`) e cai no nome legado, ambos
    como atributos de `obj`.

    Returns:
        O valor do enum, ou None se nenhum dos dois caminhos existir.
    """
    for caminho in (escopo, legado):
        valor = obj
        try:
            for parte in caminho.split('.'):
                valor = getattr(valor, parte)
        except AttributeError:
            continue
        return valor
    return None


def rotulos_traduzidos():
    """Rótulos traduzidos das classes de estilo (para `apply_*_style`).

    As chaves são os próprios textos em inglês aceitos por
    `outputs.apply_delta_style` e `outputs.apply_los_change_style`.

    Returns:
        dict: {texto em inglês: texto traduzido}.
    """
    return {
        'New link': QCoreApplication.translate(
            'TrafficAssignmentPanel', 'New link'),
        'Removed link': QCoreApplication.translate(
            'TrafficAssignmentPanel', 'Removed link'),
        'No change': QCoreApplication.translate(
            'TrafficAssignmentPanel', 'No change'),
        'Worse LOS': QCoreApplication.translate(
            'TrafficAssignmentPanel', 'Worse LOS'),
        'Better LOS': QCoreApplication.translate(
            'TrafficAssignmentPanel', 'Better LOS'),
        'Same LOS': QCoreApplication.translate(
            'TrafficAssignmentPanel', 'Same LOS'),
    }


def _rotulos_indicadores():
    """Rótulos traduzidos dos indicadores (literais, para extração do .ts)."""
    return {
        'extensao_km': QCoreApplication.translate(
            'TrafficAssignmentPanel', 'Network length'),
        'veic_km': QCoreApplication.translate(
            'TrafficAssignmentPanel', 'Vehicle-kilometres'),
        'veic_h': QCoreApplication.translate(
            'TrafficAssignmentPanel', 'Vehicle-hours'),
        'atraso_veic_h': QCoreApplication.translate(
            'TrafficAssignmentPanel', 'Vehicle-hours of delay'),
        'vel_media_kmh': QCoreApplication.translate(
            'TrafficAssignmentPanel', 'Average speed'),
        'km_vc_acima_1': QCoreApplication.translate(
            'TrafficAssignmentPanel', 'Length with v/c > 1'),
        'vc_max': QCoreApplication.translate(
            'TrafficAssignmentPanel', 'Maximum v/c'),
    }


def _versao_plugin():
    """Versão lida de `metadata.txt` (ao lado deste módulo); '' se falhar.

    A falha é registrada no log do QGIS, não engolida.
    """
    caminho = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                           'metadata.txt')
    try:
        cfg = configparser.ConfigParser(interpolation=None)
        with open(caminho, encoding='utf-8') as arquivo:
            cfg.read_file(arquivo)
        return cfg.get('general', 'version').strip()
    except (OSError, configparser.Error) as erro:
        _log(f'Could not read the plugin version from {caminho}: {erro}')
        return ''


# --- helpers de montagem -----------------------------------------------------

def _formato_texto(pontos, negrito=False):
    """QgsTextFormat com o tamanho (pt) e o peso pedidos."""
    fmt = QgsTextFormat()
    fonte = QFont()
    fonte.setBold(negrito)
    fmt.setFont(fonte)
    fmt.setSize(pontos)
    return fmt


def _y_pagina(layout, indice):
    """Deslocamento vertical (mm) do topo da página `indice` na cena."""
    return layout.pageCollection().page(indice).pos().y()


def _pt(layout, pagina, x, y):
    """QgsLayoutPoint (mm) na página indicada (0-based)."""
    return QgsLayoutPoint(x, y + _y_pagina(layout, pagina))


def _rotulo(layout, pagina, texto, x, y, w, h, pontos=10, negrito=False):
    """Adiciona um QgsLayoutItemLabel."""
    item = QgsLayoutItemLabel(layout)
    item.setText(texto)
    item.setTextFormat(_formato_texto(pontos, negrito))
    layout.addLayoutItem(item)
    item.attemptMove(_pt(layout, pagina, x, y))
    item.attemptResize(QgsLayoutSize(w, h))
    return item


def _tabela(layout, pagina, cabecalho, linhas, x, y, w, h, pontos=9):
    """Adiciona uma QgsLayoutItemManualTable com `linhas` (listas de str)."""
    tabela = QgsLayoutItemManualTable.create(layout)
    tabela.setHeaders([QgsLayoutTableColumn(t) for t in cabecalho])
    tabela.setIncludeTableHeader(True)
    tabela.setTableContents(
        [[QgsTableCell(str(c)) for c in linha] for linha in linhas])
    fmt = _formato_texto(pontos)
    tabela.setContentTextFormat(fmt)
    tabela.setHeaderTextFormat(_formato_texto(pontos, negrito=True))
    tabela.setCellMargin(0.8)
    layout.addMultiFrame(tabela)
    frame = QgsLayoutFrame(layout, tabela)
    frame.attemptSetSceneRect(QRectF(x, y + _y_pagina(layout, pagina), w, h))
    tabela.addFrame(frame)
    return tabela


def _extensao_uniao(project, camadas, crs):
    """União das extensões das camadas, no CRS `crs`, com 5 % de folga."""
    total = QgsRectangle()
    total.setNull()
    for camada in camadas:
        caixa = QgsCoordinateTransform(
            camada.crs(), crs, project).transformBoundingBox(camada.extent())
        if total.isNull():
            total = QgsRectangle(caixa)
        else:
            total.combineExtentWith(caixa)
    total.scale(1.05)
    return total


def _mapa(layout, pagina, camada, extensao, crs, x, y, w, h):
    """Mapa com só `camada`, camadas fixas e a extensão pedida."""
    mapa = QgsLayoutItemMap(layout)
    layout.addLayoutItem(mapa)
    mapa.attemptMove(_pt(layout, pagina, x, y))
    mapa.attemptResize(QgsLayoutSize(w, h))
    mapa.setCrs(crs)
    mapa.setLayers([camada])
    mapa.setKeepLayerSet(True)
    mapa.setFrameEnabled(True)
    mapa.zoomToExtent(extensao)
    return mapa


def _legenda(layout, pagina, mapa, camada, titulo, x, y, colunas=1):
    """Legenda manual (sem sincronia com a árvore) só com `camada`.

    Com `colunas` > 1 os itens da camada são distribuídos em colunas
    (legenda em linha).
    """
    legenda = QgsLayoutItemLegend(layout)
    legenda.setLinkedMap(mapa)
    manual = _enum(Qgis, 'LegendSyncMode.Manual', 'LegendSyncModeManual')
    if manual is not None and hasattr(legenda, 'setSyncMode'):
        legenda.setSyncMode(manual)
    else:
        legenda.setAutoUpdateModel(False)
    if colunas > 1:
        legenda.setSplitLayer(True)
        legenda.setColumnCount(colunas)
    raiz = legenda.model().rootGroup()
    raiz.clear()
    no = raiz.addLayer(camada)
    # só o título da legenda: esconde o nome da camada
    no.setCustomProperty('legend/title-style', 'hidden')
    legenda.setTitle(titulo)
    layout.addLayoutItem(legenda)
    legenda.attemptMove(_pt(layout, pagina, x, y))
    return legenda


def _escala(layout, pagina, mapa, x, y, largura):
    """Barra de escala ligada ao mapa, cabendo inteira em `largura` mm.

    O tamanho do segmento é ajustado para que a barra (sem os rótulos das
    pontas) caiba na largura, deixando margem para o rótulo final.
    """
    barra = QgsLayoutItemScaleBar(layout)
    barra.setLinkedMap(mapa)
    km = _enum(Qgis, 'DistanceUnit.Kilometers', 'DistanceKilometers')
    if km is not None:
        barra.setUnits(km)
        barra.setUnitLabel('km')
    barra.setNumberOfSegments(2)
    barra.setNumberOfSegmentsLeft(0)
    modo = _enum(QgsScaleBarSettings, 'SegmentSizeMode.SegmentSizeFitWidth',
                 'SegmentSizeFitWidth')
    if modo is not None:
        barra.setSegmentSizeMode(modo)
        barra.setMaximumBarWidth(max(10.0, largura - 18.0))
        barra.setMinimumBarWidth(max(5.0, largura - 38.0))
    layout.addLayoutItem(barra)
    barra.attemptMove(_pt(layout, pagina, x, y))
    return barra


def _seta_norte(layout, pagina, x, y, lado=12.0):
    """Seta de norte (SVG padrão do QGIS); sem o arquivo, pula e registra."""
    for base in QgsApplication.svgPaths():
        caminho = os.path.join(base, 'arrows', 'NorthArrow_02.svg')
        if os.path.isfile(caminho):
            seta = QgsLayoutItemPicture(layout)
            seta.setPicturePath(caminho)
            layout.addLayoutItem(seta)
            seta.attemptMove(_pt(layout, pagina, x, y))
            seta.attemptResize(QgsLayoutSize(lado, lado))
            return seta
    _log('North arrow SVG (arrows/NorthArrow_02.svg) not found in the SVG '
         'paths; the north arrow was skipped.')
    return None


def _cabecalho_e_rodape(layout, pagina, titulo, subtitulo, versao, data):
    """Título, subtítulo e rodapé de uma folha."""
    _rotulo(layout, pagina, titulo, MARGEM, MARGEM, LARGURA - 2 * MARGEM, 8,
            pontos=16, negrito=True)
    _rotulo(layout, pagina, subtitulo, MARGEM, MARGEM + 9,
            LARGURA - 2 * MARGEM, 6, pontos=10)
    plugin = QCoreApplication.translate(
        'TrafficAssignmentPanel', 'Desire Lines {0} — {1}').format(
            versao, data)
    folha = QCoreApplication.translate(
        'TrafficAssignmentPanel', 'Sheet {0}/{1}').format(pagina + 1, N_FOLHAS)
    _rotulo(layout, pagina, plugin, MARGEM, ALTURA - MARGEM, 150, 5,
            pontos=8)
    _rotulo(layout, pagina, folha, LARGURA - MARGEM - 40, ALTURA - MARGEM,
            40, 5, pontos=8)


# --- formatação --------------------------------------------------------------

def _num(valor, casas=1):
    """Número no locale do usuário (`QLocale`), ou '—' se None."""
    if valor is None:
        return '—'
    return QLocale().toString(float(valor), 'f', casas)


def _pct(valor):
    """Variação percentual com sinal e '%', no locale; '—' se None."""
    if valor is None:
        return '—'
    return ('+' if valor >= 0 else '') + _num(valor, 1) + '%'


def _delta(valor, casas=1):
    """Diferença com sinal, no locale; '—' se None."""
    if valor is None:
        return '—'
    return ('+' if valor >= 0 else '') + _num(valor, casas)


# --- folhas ------------------------------------------------------------------

def _unidade_capacidade(meta):
    """Normaliza ``meta['unidade_capacidade']`` para ``'dia'``, ``'hora'`` ou None."""
    raw = (meta or {}).get('unidade_capacidade')
    if raw is None:
        return None
    val = str(raw).strip().lower()
    if not val:
        return None
    if val in ('dia', 'veh/day', 'veh/day (aadt)'):
        return 'dia'
    if val in ('hora', 'veh/h', 'veh/h (peak hour)'):
        return 'hora'
    return val


def _folha_resumo(layout, cenarios, ind_base, ind_prop, linhas):
    """Folha 1: indicadores, extensão por LOS, caixas de cenário e notas."""
    rotulos = _rotulos_indicadores()
    dif = diferenca_indicadores(ind_base, ind_prop)
    linhas_ind = []
    for item in dif:
        casas = 3 if item['chave'] == 'vc_max' else 1
        linhas_ind.append([
            rotulos.get(item['chave'], item['rotulo']),
            item['unidade'] or '—',
            _num(item['base'], casas),
            _num(item['proposto'], casas),
            _delta(item['delta'], casas),
            _pct(item['delta_pct']),
        ])
    tabela_ind = _tabela(
        layout, 0,
        [QCoreApplication.translate('TrafficAssignmentPanel', 'Indicator'),
         QCoreApplication.translate('TrafficAssignmentPanel', 'Unit'),
         QCoreApplication.translate('TrafficAssignmentPanel', 'Base'),
         QCoreApplication.translate('TrafficAssignmentPanel', 'Proposed'),
         QCoreApplication.translate('TrafficAssignmentPanel', 'Δ'),
         QCoreApplication.translate('TrafficAssignmentPanel', 'Δ%')],
        linhas_ind, MARGEM, 32, 175, 55)

    ext_b = ind_base.get('extensao_por_los') or {}
    ext_p = ind_prop.get('extensao_por_los') or {}
    chaves = list(LOS_ORDEM)
    if '?' in ext_b or '?' in ext_p:
        chaves.append('?')
    linhas_los = []
    for chave in chaves:
        b = float(ext_b.get(chave, 0.0))
        p = float(ext_p.get(chave, 0.0))
        linhas_los.append([chave, _num(b, 2), _num(p, 2), _delta(p - b, 2)])
    _tabela(
        layout, 0,
        [QCoreApplication.translate('TrafficAssignmentPanel', 'LOS'),
         QCoreApplication.translate('TrafficAssignmentPanel', 'Base (km)'),
         QCoreApplication.translate('TrafficAssignmentPanel', 'Proposed (km)'),
         QCoreApplication.translate('TrafficAssignmentPanel', 'Δ (km)')],
        linhas_los, MARGEM, 95, 115, 50)

    n_novos = sum(1 for l in linhas if l.get('status') == 'so_proposto')
    n_removidos = sum(1 for l in linhas if l.get('status') == 'so_base')
    na = QCoreApplication.translate('TrafficAssignmentPanel', 'n/a')

    def caixa(rotulo_cenario, chave, ind, y):
        info = cenarios[chave]
        meta = info.get('meta') or {}
        camada = info.get('camada')
        nome_camada = camada.name() if camada is not None else na
        metodo = meta.get('metodo') or na
        it = meta.get('iteracoes')
        gap = meta.get('gap')
        extras = []
        if meta.get('unidade_matriz') is not None:
            extras.append(QCoreApplication.translate(
                'TrafficAssignmentPanel', 'Matrix unit: {0}').format(meta['unidade_matriz']))
        cap_unit = _unidade_capacidade(meta)
        if cap_unit is not None:
            if cap_unit == 'dia':
                cap_label = 'veh/day (AADT)'
            elif cap_unit == 'hora':
                cap_label = 'veh/h'
            else:
                cap_label = str(meta['unidade_capacidade'])
            extras.append(QCoreApplication.translate(
                'TrafficAssignmentPanel', 'Capacity unit: {0}').format(cap_label))
        if meta.get('fator_k') is not None:
            extras.append(QCoreApplication.translate(
                'TrafficAssignmentPanel', 'Peak-hour factor K: {0}').format(
                    QLocale().toString(float(meta['fator_k']), 'g', 4)))
        if meta.get('fator_d') is not None:
            extras.append(QCoreApplication.translate(
                'TrafficAssignmentPanel', 'Directional factor D: {0}').format(
                    QLocale().toString(float(meta['fator_d']), 'g', 4)))
        if meta.get('fator_conversao') is not None:
            extras.append(QCoreApplication.translate(
                'TrafficAssignmentPanel', 'Total conversion factor: {0}').format(
                    QLocale().toString(float(meta['fator_conversao']), 'g', 4)))
        if meta.get('classes'):
            extras.append(QCoreApplication.translate(
                'TrafficAssignmentPanel', 'Classes (PCE): {0}').format(meta['classes']))
        texto = '\n'.join([
            f"{rotulo_cenario}: {info.get('nome', '')}",
            QCoreApplication.translate('TrafficAssignmentPanel', 'Layer: {0}').format(nome_camada),
            QCoreApplication.translate('TrafficAssignmentPanel', 'Method: {0}').format(metodo),
            QCoreApplication.translate('TrafficAssignmentPanel', 'Iterations: {0}').format(
                na if it is None else int(it)),
            QCoreApplication.translate('TrafficAssignmentPanel', 'Final gap: {0}').format(
                na if gap is None else QLocale().toString(float(gap), 'g', 4)),
            QCoreApplication.translate('TrafficAssignmentPanel', 'Links: {0}').format(
                ind.get('n_arcos', 0)),
        ] + extras)
        _rotulo(layout, 0, texto, 195, y, 92, 30 + 4 * len(extras), pontos=9)

    caixa(QCoreApplication.translate('TrafficAssignmentPanel', 'Base'), 'base', ind_base, 32)
    caixa(QCoreApplication.translate('TrafficAssignmentPanel', 'Proposed'), 'proposto', ind_prop, 66)
    _rotulo(
        layout, 0,
        QCoreApplication.translate('TrafficAssignmentPanel', 'New links: {0}').format(n_novos) + '\n'
        + QCoreApplication.translate('TrafficAssignmentPanel', 'Removed links: {0}').format(
            n_removidos),
        195, 100, 92, 12, pontos=9)

    unidades_cap = [
        _unidade_capacidade(cenarios[k].get('meta'))
        for k in ('base', 'proposto')
    ]
    if 'dia' in unidades_cap:
        nota_volumes = QCoreApplication.translate(
            'TrafficAssignmentPanel',
            'Volumes are in veh/day (AADT).')
    else:
        nota_volumes = QCoreApplication.translate(
            'TrafficAssignmentPanel',
            'Volumes are in the unit of the OD matrix (peak-hour veh/h).')
    notas = [
        nota_volumes,
        QCoreApplication.translate('TrafficAssignmentPanel',
           'Differences smaller than the convergence error (gap) are not '
           'conclusive.'),
    ]
    unidades_efetivas = [u or 'hora' for u in unidades_cap]
    if unidades_efetivas[0] != unidades_efetivas[1]:
        notas.append(QCoreApplication.translate(
            'TrafficAssignmentPanel',
            'Warning: the scenarios have different capacity units '
            '(veh/h vs veh/day); the volumes are not comparable.'))
    metodos = [str((cenarios[k].get('meta') or {}).get('metodo') or '').lower()
               for k in ('base', 'proposto')]
    if metodos[0] and metodos[1] and metodos[0] != metodos[1]:
        notas.append(QCoreApplication.translate(
            'TrafficAssignmentPanel',
            'Warning: the scenarios were assigned with different methods; '
            'the comparison may be misleading.'))
    if 'aon' in metodos:
        notas.append(QCoreApplication.translate(
            'TrafficAssignmentPanel',
            'Warning: an all-or-nothing (AoN) assignment ignores congestion '
            'and has no equilibrium; interpret the differences with care.'))
    _rotulo(layout, 0,
            QCoreApplication.translate('TrafficAssignmentPanel', 'Notes') + ':\n- '
            + '\n- '.join(notas),
            MARGEM, 150, LARGURA - 2 * MARGEM, 40, pontos=9)
    return tabela_ind


def _folha_vc(layout, project, camadas, crs, extensao, nomes):
    """Folha 2: v/c base × proposto lado a lado; legenda, escala e norte numa
    faixa abaixo dos mapas (nada sobre as feições)."""
    w, h = 135.0, 117.0
    xs = (MARGEM, LARGURA - MARGEM - w)
    y_mapa = 38.0
    rotulos = (QCoreApplication.translate(
        'TrafficAssignmentPanel', 'Base: {0}').format(nomes['base']),
        QCoreApplication.translate(
            'TrafficAssignmentPanel', 'Proposed: {0}').format(
                nomes['proposto']))
    mapas = []
    for x, chave, texto in zip(xs, ('base', 'proposto'), rotulos):
        _rotulo(layout, 1, texto, x, y_mapa - 7, w, 6, pontos=10,
                negrito=True)
        mapas.append(_mapa(layout, 1, camadas[chave], extensao, crs,
                           x, y_mapa, w, h))
    y_faixa = y_mapa + h + 3
    _legenda(layout, 1, mapas[0], camadas['base'],
             QCoreApplication.translate('TrafficAssignmentPanel',
                                        'v/c (LOS)'),
             MARGEM, y_faixa, colunas=6)
    _escala(layout, 1, mapas[0], MARGEM, y_faixa + 20, 70.0)
    _seta_norte(layout, 1, LARGURA - MARGEM - 14, y_faixa + 20, lado=14.0)
    return mapas


# Folhas 3 e 4: mapa à esquerda e painel lateral à direita
_MAPA_W = 205.0
_PAINEL_X = MARGEM + _MAPA_W + 5.0
_PAINEL_W = LARGURA - MARGEM - _PAINEL_X


def _painel_lateral(layout, pagina, mapa, camada, titulo):
    """Legenda no topo do painel; escala e seta de norte no pé."""
    _legenda(layout, pagina, mapa, camada, titulo, _PAINEL_X, 32)
    _seta_norte(layout, pagina, _PAINEL_X, 150.0, lado=14.0)
    _escala(layout, pagina, mapa, _PAINEL_X, 170.0, _PAINEL_W)


def _folha_delta(layout, camadas, crs, extensao):
    """Folha 3: variação de volume."""
    mapa = _mapa(layout, 2, camadas['delta'], extensao, crs,
                 MARGEM, 32, _MAPA_W, 160.0)
    _painel_lateral(layout, 2, mapa, camadas['delta'],
                    QCoreApplication.translate('TrafficAssignmentPanel',
                                               'Volume change'))
    return mapa


def _folha_los(layout, camadas, crs, extensao, linhas):
    """Folha 4: mudança de nível de serviço; resumo por mudança no painel."""
    mapa = _mapa(layout, 3, camadas['los'], extensao, crs,
                 MARGEM, 32, _MAPA_W, 160.0)
    _painel_lateral(layout, 3, mapa, camadas['los'],
                    QCoreApplication.translate('TrafficAssignmentPanel',
                                               'LOS change'))

    nomes = rotulos_traduzidos()
    mapa_nomes = {
        'piorou': nomes['Worse LOS'], 'melhorou': nomes['Better LOS'],
        'igual': nomes['Same LOS'], 'novo': nomes['New link'],
        'removido': nomes['Removed link'],
    }
    resumo = resumo_mudancas(linhas)
    linhas_tab = [[mapa_nomes.get(k, k), resumo[k]['n'],
                   _num(resumo[k]['km'], 2)]
                  for k in ('piorou', 'melhorou', 'igual', 'novo', 'removido')]
    _tabela(layout, 3,
            [QCoreApplication.translate('TrafficAssignmentPanel', 'Change'),
             QCoreApplication.translate('TrafficAssignmentPanel', 'Links'),
             QCoreApplication.translate('TrafficAssignmentPanel', 'km')],
            linhas_tab, _PAINEL_X, 88, _PAINEL_W, 40, pontos=8)
    return mapa


def _folha_maiores(layout, linhas, top_n):
    """Folha 5: tabela das maiores variações de volume."""
    selecionadas = maiores_variacoes(linhas, top_n)
    dados = []
    for l in selecionadas:
        los = '{0}→{1}'.format(l.get('los_base') or '—',
                               l.get('los_prop') or '—')
        dados.append([
            l.get('link_id') if l.get('link_id') is not None else '—',
            l.get('sentido') or '—',
            _num(l.get('vol_base'), 0),
            _num(l.get('vol_prop'), 0),
            _delta(l.get('dvol'), 0),
            _pct(l.get('dvol_pct')),
            _num(l.get('vc_base'), 3) if l.get('vc_base') is not None else '—',
            _num(l.get('vc_prop'), 3) if l.get('vc_prop') is not None else '—',
            los,
        ])
    return _tabela(
        layout, 4,
        [QCoreApplication.translate('TrafficAssignmentPanel', 'Link'),
         QCoreApplication.translate('TrafficAssignmentPanel', 'Dir.'),
         QCoreApplication.translate('TrafficAssignmentPanel', 'Base vol.'),
         QCoreApplication.translate('TrafficAssignmentPanel', 'Proposed vol.'),
         QCoreApplication.translate('TrafficAssignmentPanel', 'Δ'),
         QCoreApplication.translate('TrafficAssignmentPanel', 'Δ%'),
         QCoreApplication.translate('TrafficAssignmentPanel', 'Base v/c'),
         QCoreApplication.translate('TrafficAssignmentPanel', 'Proposed v/c'),
         QCoreApplication.translate('TrafficAssignmentPanel', 'LOS base→proposed')],
        dados, MARGEM, 30, LARGURA - 2 * MARGEM, 165, pontos=8)


def criar_layout_cenarios(project, nome_layout, camadas, cenarios,
                          ind_base, ind_prop, linhas, top_n=20):
    """Cria o layout de 5 folhas A4 paisagem de comparação de cenários.

    Folhas: 1 resumo, 2 v/c base × proposto, 3 variação de volume, 4 mudança
    de nível de serviço, 5 maiores variações. Um layout de mesmo nome já
    existente no projeto é substituído.

    Args:
        project (QgsProject): Projeto que receberá o layout.
        nome_layout (str): Nome do layout.
        camadas (dict): {'base', 'proposto', 'delta', 'los'} com
            QgsVectorLayer já estilizados.
        cenarios (dict): {'base': {...}, 'proposto': {...}}; cada valor com
            'nome', 'camada' (QgsVectorLayer) e 'meta' (dict de
            `outputs.ler_resumo` ou None).
        ind_base (dict): `scenarios.indicadores` do base.
        ind_prop (dict): `scenarios.indicadores` do proposto.
        linhas (list[dict]): Retorno de `scenarios.comparar`.
        top_n (int): Linhas da folha 5 (limitado a 40).

    Returns:
        QgsPrintLayout: O layout criado, já adicionado ao gerenciador.

    Raises:
        RuntimeError: se o QGIS for anterior a 3.12 (sem tabela manual).
    """
    if Qgis.QGIS_VERSION_INT < 31200:
        raise RuntimeError(QCoreApplication.translate(
            'TrafficAssignmentPanel',
            'The scenario layout requires QGIS 3.12 or newer.'))

    top_n = max(1, min(int(top_n), TOP_N_MAX))
    nomes = {k: str(cenarios[k].get('nome') or '') for k in ('base', 'proposto')}
    versao = _versao_plugin()
    data = datetime.now().strftime('%Y-%m-%d')

    gerenciador = project.layoutManager()
    antigo = gerenciador.layoutByName(nome_layout)
    if antigo is not None:
        gerenciador.removeLayout(antigo)

    layout = QgsPrintLayout(project)
    layout.initializeDefaults()
    layout.setName(nome_layout)
    colecao = layout.pageCollection()
    colecao.page(0).setPageSize(QgsLayoutSize(LARGURA, ALTURA))
    for _ in range(N_FOLHAS - 1):
        pagina = QgsLayoutItemPage(layout)
        pagina.setPageSize(QgsLayoutSize(LARGURA, ALTURA))
        colecao.addPage(pagina)
    gerenciador.addLayout(layout)

    subtitulo = QCoreApplication.translate('TrafficAssignmentPanel',
                   'Base: {0} × Proposed: {1}').format(
                       nomes['base'], nomes['proposto'])
    titulos = [
        QCoreApplication.translate('TrafficAssignmentPanel', 'Summary'),
        QCoreApplication.translate('TrafficAssignmentPanel', 'Base × Proposed: v/c'),
        QCoreApplication.translate('TrafficAssignmentPanel', 'Volume change (Proposed − Base)'),
        QCoreApplication.translate('TrafficAssignmentPanel', 'Level-of-service change'),
        QCoreApplication.translate('TrafficAssignmentPanel', 'Largest changes'),
    ]
    for i, titulo in enumerate(titulos):
        _cabecalho_e_rodape(layout, i, titulo, subtitulo, versao, data)

    crs = camadas['base'].crs()
    extensao = _extensao_uniao(project, [camadas['base'], camadas['proposto']],
                               crs)

    _folha_resumo(layout, cenarios, ind_base, ind_prop, linhas)
    _folha_vc(layout, project, camadas, crs, extensao, nomes)
    _folha_delta(layout, camadas, crs, extensao)
    _folha_los(layout, camadas, crs, extensao, linhas)
    _folha_maiores(layout, linhas, top_n)
    return layout


__all__ = ['criar_layout_cenarios', 'rotulos_traduzidos']
