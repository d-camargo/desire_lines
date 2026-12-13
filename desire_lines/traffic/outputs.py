# coding=utf-8
"""Módulo de saída e estilização de camadas para alocação de tráfego (D8, D15)."""

from datetime import datetime

from qgis.core import (
    QgsVectorLayer,
    QgsFeature,
    QgsGeometry,
    QgsPointXY,
    QgsField,
    QgsRuleBasedRenderer,
    QgsLineSymbol,
    QgsCategorizedSymbolRenderer,
    QgsRendererCategory,
    QgsMarkerSymbol,
    NULL,
)

from .hcm import level_of_service
from . import vdf
from .params import PARAMS
from .network import CONNECTOR_LINK_ID, MOVIMENTO_SCOPE, VIRTUAL_SCOPES
from .scenarios import INDICADORES


def _create_field(name, field_type):
    """Cria um QgsField compatível com Qt5 e Qt6.

    `QMetaType.Type.<X>` existe tanto no PyQt5 quanto no PyQt6 e é a forma
    **não** obsoleta do construtor; o QVariant fica só como último recurso para
    QGIS antigo (o construtor por QVariant emite DeprecationWarning no 3.38+).
    Atenção aos nomes: em `QMetaType` o tipo texto é `QString`, em `QVariant` é
    `String` — usar o nome errado cai silenciosamente no caminho obsoleto.

    Args:
        name (str): Nome do campo.
        field_type (str): Tipo ('string', 'double', 'int', 'int64').

    Returns:
        QgsField: Instância configurada.
    """
    meta_name, variant_name = {
        'string': ('QString', 'String'),
        'double': ('Double', 'Double'),
        'int': ('Int', 'Int'),
        'int64': ('LongLong', 'LongLong'),
    }.get(str(field_type).lower(), ('QString', 'String'))
    try:
        from qgis.PyQt.QtCore import QMetaType
        return QgsField(name, getattr(QMetaType.Type, meta_name))
    except (ImportError, AttributeError, TypeError):
        from qgis.PyQt.QtCore import QVariant
        return QgsField(name, getattr(QVariant, variant_name))


def _is_integer_id(val):
    """Verifica se o valor pode ser representado como identificador inteiro (D3)."""
    if isinstance(val, bool):
        return False
    if isinstance(val, int):
        return True
    if isinstance(val, float) and val.is_integer():
        return True
    return False


def provenance_summary(arcs):
    """Conta a origem efetiva de cada parâmetro sobre todos os arcos (D7).

    Args:
        arcs (list): Arcos de `network.build_network`.

    Returns:
        dict: {'oficial': n, 'complementar': n, 'padrao': n, 'usuario': n} —
            número de (arco, parâmetro) resolvidos por cada origem. Conectores
            de centróide, que não têm parâmetros HCM, ficam de fora.
    """
    resumo = {'oficial': 0, 'complementar': 0, 'padrao': 0, 'usuario': 0}
    for arc in arcs or []:
        for origem in (getattr(arc, 'sources', None) or {}).values():
            if origem in resumo:
                resumo[origem] += 1
    return resumo


def urban_arc_count(arcs):
    """Conta arcos marcados como travessia urbana (`escopo='urbano'`, D11)."""
    return sum(1 for arc in (arcs or []) if getattr(arc, 'scope', '') == 'urbano')


def slug_classe(nome):
    """Nome de classe em minúsculas ASCII seguro para nome de campo (`[a-z0-9_]`)."""
    import re
    import unicodedata
    base = unicodedata.normalize('NFKD', str(nome)).encode('ascii', 'ignore').decode('ascii')
    base = re.sub(r'[^a-z0-9]+', '_', base.lower()).strip('_')
    return base or 'classe'


def _campos_classes(classes, prefix='vol_'):
    """Nomes de campo `<prefix><slug>` únicos, na ordem das classes."""
    usados = set()
    campos = []
    for item in classes:
        nome = item.nome if hasattr(item, 'nome') else (
            item[0] if isinstance(item, (tuple, list)) else str(item)
        )
        base = prefix + slug_classe(nome)
        campo, n = base, 2
        while campo in usados:
            campo = '{}_{}'.format(base, n)
            n += 1
        usados.add(campo)
        campos.append(campo)
    return campos


def flows_to_layer(arcs, fluxos, stats=None, crs=None, layer_name=None, classes=None):
    """Materializa os arcos e seus fluxos alocados em uma camada vetorial QGIS.

    Camada do tipo LineString em memória contendo os atributos de tráfego,
    desempenho, provenientes de parâmetros e nível de serviço (D8, D15).
    Conectores de centróide (`scope == CONNECTOR_LINK_ID`) e movimentos virtuais
    de interseção (`scope == MOVIMENTO_SCOPE`, i.e. `scope in VIRTUAL_SCOPES`)
    são arcos artificiais usados exclusivamente para o roteamento e não são
    publicados na camada de saída de links (D1, A3).

    O tipo do campo `link_id` é `int64` quando todos os arcos publicados
    possuem identificador numérico inteiro (`int` excluindo `bool`, ou `float`
    com `.is_integer()`), e `string` como fallback quando contêm valores não
    numéricos (como texto `'L1'` ou tuplas) (D3).

    Args:
        arcs (list): Lista de objetos Arc (de `network.py`).
        fluxos (list | dict): Fluxo alocado por arco (na ordem de `arcs` se lista,
            ou mapeado por arco/arc_id se dicionário).
        stats (dict | None): Estatísticas da alocação (deve conter 'metodo' ou 'method').
        crs (QgsCoordinateReferenceSystem | str | None): Sistema de referência.
        layer_name (str | None): Nome da camada. Se None, é derivado do método
            (`alocacao_aon` / `alocacao_msa` / `alocacao_fw`), como manda D9/passo 15.
        classes (list | None): Multiclasse (issue #4): [(nome, ucp, pesado)]. Se None,
            usa `stats['classes']`. A camada é multiclasse quando há
            `stats['fluxos_classe']`; então `fluxos` é o fluxo total em **UCP** e a
            camada ganha `vol_<slug>` por classe (veículos), `volume_ucp` e
            `pct_pesados_mod`. `volume` passa a ser o total em veículos, `vc` usa
            `volume_ucp`/capacidade (capacidade em UCP/h) e `tempo_h`/`atraso_h` o
            BPR com `volume_ucp`. Sem classes, a camada é a de sempre.

    Returns:
        QgsVectorLayer: Camada vetorial em memória pronta com feições e atributos.
    """
    stats = stats or {}
    fluxos_classe = stats.get('fluxos_classe')
    multi = bool(fluxos_classe)
    if multi:
        classes = list(classes if classes is not None else stats.get('classes') or [])
        classes = [c for c in classes if c[0] in fluxos_classe]
        campos_classe = _campos_classes(classes)
    metodo = str(stats.get('metodo', stats.get('method', 'msa'))).lower()

    if layer_name is None:
        layer_name = f'alocacao_{metodo}'

    if crs and hasattr(crs, 'authid') and callable(crs.authid) and crs.isValid():
        crs_auth = crs.authid()
    elif crs and hasattr(crs, 'authid') and not callable(crs.authid):
        crs_auth = str(crs.authid)
    elif crs:
        crs_auth = str(crs)
    else:
        crs_auth = 'EPSG:4326'

    uri = f"LineString?crs={crs_auth}"
    layer = QgsVectorLayer(uri, layer_name, 'memory')
    provider = layer.dataProvider()

    # D3/A3: link_id é int64 quando todos os arcos publicados possuem id inteiro
    published_arcs = [
        arc for arc in (arcs or [])
        if getattr(arc, 'scope', None) not in VIRTUAL_SCOPES
    ]
    int_link_id = bool(published_arcs) and all(
        _is_integer_id(getattr(arc, 'link_id', None))
        for arc in published_arcs
    )
    link_id_field_type = 'int64' if int_link_id else 'string'

    # Campos base
    fields = [
        _create_field('arc_id', 'string'),
        _create_field('link_id', link_id_field_type),
        _create_field('tipo', 'string'),
        _create_field('sentido', 'string'),
        _create_field('faixas', 'int'),
        _create_field('comp_m', 'double'),
        _create_field('vel_livre', 'double'),
        _create_field('capacidade', 'double'),
        _create_field('volume', 'double'),
        _create_field('vc', 'double'),
        _create_field('los', 'string'),
        _create_field('tempo_h', 'double'),
        _create_field('atraso_h', 'double'),
        _create_field('metodo', 'string'),
        _create_field('escopo', 'string'),
    ]
    if multi:
        for campo in campos_classe:
            fields.append(_create_field(campo, 'double'))
        fields.append(_create_field('volume_ucp', 'double'))
        fields.append(_create_field('pct_pesados_mod', 'double'))

    # Campos de proveniência dos parâmetros (src_*)
    param_keys = list(PARAMS.keys())
    for p_key in param_keys:
        fields.append(_create_field(f'src_{p_key}', 'string'))

    provider.addAttributes(fields)
    layer.updateFields()

    alpha = float(stats.get('alpha', 0.15))
    beta = float(stats.get('beta', 4.0))

    features = []
    if arcs:
        for idx, arc in enumerate(arcs):
            # D1/A3: Conectores e movimentos de interseção não são publicados
            # na camada de links; preserva idx para fluxos
            if getattr(arc, 'scope', None) in VIRTUAL_SCOPES:
                continue

            # Obtém volume alocado
            if isinstance(fluxos, dict):
                v = float(fluxos.get(arc.arc_id, fluxos.get(arc, fluxos.get(idx, 0.0))))
            elif isinstance(fluxos, (list, tuple)) and idx < len(fluxos):
                v = float(fluxos[idx])
            else:
                v = 0.0

            vols_classe = []
            if multi:
                # `v` é o total em UCP; `volume` vira o total em veículos.
                v_ucp = v
                vols_classe = [
                    float(fluxos_classe[nome][idx]) if idx < len(fluxos_classe[nome]) else 0.0
                    for nome, _u, _p in classes
                ]
                v = sum(vols_classe)
                pesados = sum(vol for vol, c in zip(vols_classe, classes) if c[2])
                pct_pesados = (100.0 * pesados / v) if v > 0.0 else None
            else:
                v_ucp = v

            cap = float(arc.capacity) if arc.capacity is not None else 0.0
            vc = (v_ucp / cap) if cap > 0.0 else 0.0
            los = level_of_service(vc)

            t0_min = float(arc.t0) if arc.t0 is not None else 0.0
            t0_h = t0_min / 60.0

            if v_ucp > 0.0 and cap > 0.0:
                spec = vdf.especificacoes([arc], alpha=alpha, beta=beta)[0]
                t_min = vdf.tempo(spec, t0_min, v_ucp, cap)
                tempo_h = float(t_min) / 60.0
            else:
                tempo_h = t0_h

            atraso_h = max(0.0, tempo_h - t0_h)

            if isinstance(getattr(arc, 'arc_id', None), (tuple, list)) and len(arc.arc_id) == 3:
                tipo = 'link_dividido'
            else:
                tipo = 'link'

            sentido = 'fw' if getattr(arc, 'forward', True) else 'bw'
            if isinstance(arc.arc_id, tuple) and len(arc.arc_id) >= 2:
                sentido = str(arc.arc_id[1])

            lanes = arc.params.get('lanes', arc.params.get('faixas', 1)) if hasattr(arc, 'params') and arc.params else 1
            vel_livre = arc.params.get('vel_livre', 80.0) if hasattr(arc, 'params') and arc.params else 80.0

            feat = QgsFeature(layer.fields())

            # Geometria
            if hasattr(arc, 'geometry') and arc.geometry:
                pts = [QgsPointXY(float(p[0]), float(p[1])) for p in arc.geometry]
                geom = QgsGeometry.fromPolylineXY(pts)
                feat.setGeometry(geom)

            link_id_val = int(arc.link_id) if int_link_id else str(arc.link_id)

            attr_vals = [
                str(arc.arc_id),
                link_id_val,
                tipo,
                sentido,
                int(lanes),
                float(arc.length),
                float(vel_livre),
                cap,
                v,
                vc,
                los,
                tempo_h,
                atraso_h,
                metodo,
                str(getattr(arc, 'scope', 'rodoviario')),
            ]
            if multi:
                attr_vals.extend(vols_classe)
                attr_vals.append(v_ucp)
                attr_vals.append(pct_pesados)

            sources_dict = getattr(arc, 'sources', {}) or {}
            for p_key in param_keys:
                attr_vals.append(str(sources_dict.get(p_key, 'padrao')))

            feat.setAttributes(attr_vals)
            features.append(feat)

    provider.addFeatures(features)
    layer.updateExtents()

    return layer


VC_CLASSES = [
    (0.00, 0.35, 'A (<= 0.35)', '#1a9641', 0.6),
    (0.35, 0.55, 'B (0.35 - 0.55)', '#a6d96a', 0.8),
    (0.55, 0.75, 'C (0.55 - 0.75)', '#ffffbf', 1.0),
    (0.75, 0.90, 'D (0.75 - 0.90)', '#fdae61', 1.2),
    (0.90, 1.00, 'E (0.90 - 1.00)', '#d7191c', 1.5),
    (1.00, 999999.0, 'F (> 1.00)', '#7b3294', 2.0),
]


def _renderer_por_regras(regras):
    """QgsRuleBasedRenderer sem nenhuma Rule construida em Python.

    No QGIS 3.34 `~Rule` nao e virtual: uma Rule criada em Python (wrapper
    derivado do sip, maior que a base) e apagada pelo C++ com o tamanho da
    base, corrompendo o heap. Por isso todas as regras nascem no C++
    (construtor do renderer + clone()).

    Args:
        regras (list[tuple]): (simbolo, filtro, rotulo) na ordem de desenho.

    Returns:
        QgsRuleBasedRenderer: renderer com as regras sob a raiz.
    """
    renderer = QgsRuleBasedRenderer(regras[0][0].clone())
    raiz = renderer.rootRule()
    molde = raiz.children()[0].clone()
    raiz.removeChildAt(0)
    for simbolo, filtro, rotulo in regras:
        regra = molde.clone()
        regra.setSymbol(simbolo)
        regra.setFilterExpression(filtro)
        regra.setLabel(rotulo)
        raiz.appendChild(regra)
    return renderer


def apply_vc_style(layer):
    """Aplica o estilo de simbologia baseado em regras (QgsRuleBasedRenderer).

    Aplica classes de v/c de A a F para os links da rede (D2, D4).

    Args:
        layer (QgsVectorLayer): Camada vetorial de saída da alocação.
    """
    if not layer or not layer.isValid():
        return

    regras = []
    # Regras das classes A-F de v/c (D2, D4)
    for idx, (min_val, max_val, label, color_hex, width) in enumerate(VC_CLASSES):
        op = '<=' if idx == len(VC_CLASSES) - 1 else '<'
        filter_exp = f'"vc" >= {min_val} AND "vc" {op} {max_val}'
        symbol = QgsLineSymbol.createSimple({
            'color': color_hex,
            'width': str(width),
        })
        regras.append((symbol, filter_exp, label))

    renderer = _renderer_por_regras(regras)
    layer.setRenderer(renderer)
    layer.triggerRepaint()


def _clean_field_val(val, target_type):
    """Auxiliar para converter ou preservar nulos (NULL/None) ao preencher atributos."""
    if val is None or val == NULL:
        return None
    if target_type == 'float':
        try:
            return float(val)
        except (ValueError, TypeError):
            return None
    if target_type == 'str':
        return str(val)
    return val


def calibration_to_layer(resultados, crs=None, layer_name='calibracao_geh'):
    """Materializa os resultados de calibração GEH em uma camada vetorial de pontos.

    Cria uma camada Point em memória com os campos de D5, usando `_create_field`
    compatível com Qt5 e Qt6.

    Args:
        resultados (list[dict]): Lista de dicionários de resultados de calibração
            (como retornado por `casar_postos`).
        crs (QgsCoordinateReferenceSystem | str | None): Sistema de referência de coordenadas.
        layer_name (str): Nome da camada (padrão 'calibracao_geh').

    Returns:
        QgsVectorLayer: Camada vetorial de pontos em memória com feições e atributos.
    """
    if layer_name is None:
        layer_name = 'calibracao_geh'

    if crs and hasattr(crs, 'authid') and callable(crs.authid) and crs.isValid():
        crs_auth = crs.authid()
    elif crs and hasattr(crs, 'authid') and not callable(crs.authid):
        crs_auth = str(crs.authid)
    elif crs:
        crs_auth = str(crs)
    else:
        crs_auth = 'EPSG:4326'

    uri = f"Point?crs={crs_auth}"
    layer = QgsVectorLayer(uri, layer_name, 'memory')
    provider = layer.dataProvider()

    fields = [
        _create_field('posto', 'string'),
        _create_field('contagem', 'double'),
        _create_field('modelado', 'double'),
        _create_field('fator', 'double'),
        _create_field('dif', 'double'),
        _create_field('dif_pct', 'double'),
        _create_field('geh', 'double'),
        _create_field('faixa', 'string'),
        _create_field('link_id', 'string'),
        _create_field('dist_m', 'double'),
    ]

    provider.addAttributes(fields)
    layer.updateFields()

    features = []
    for r in (resultados or []):
        feat = QgsFeature(layer.fields())

        geom = r.get('geometry')
        if geom is not None:
            if isinstance(geom, QgsGeometry):
                feat.setGeometry(QgsGeometry(geom))
            elif isinstance(geom, QgsPointXY):
                feat.setGeometry(QgsGeometry.fromPointXY(geom))
            elif isinstance(geom, (tuple, list)) and len(geom) >= 2:
                feat.setGeometry(QgsGeometry.fromPointXY(QgsPointXY(float(geom[0]), float(geom[1]))))

        feat.setAttributes([
            _clean_field_val(r.get('posto'), 'str'),
            _clean_field_val(r.get('contagem'), 'float'),
            _clean_field_val(r.get('modelado'), 'float'),
            _clean_field_val(r.get('fator'), 'float'),
            _clean_field_val(r.get('dif'), 'float'),
            _clean_field_val(r.get('dif_pct'), 'float'),
            _clean_field_val(r.get('geh'), 'float'),
            _clean_field_val(r.get('faixa'), 'str'),
            _clean_field_val(r.get('link_id'), 'str'),
            _clean_field_val(r.get('dist_m'), 'float'),
        ])
        features.append(feat)

    if features:
        provider.addFeatures(features)
        layer.updateExtents()

    return layer


GEH_CLASSES = [
    ('A', 'Faixa A (GEH < 5)', '#2ca02c'),
    ('B', 'Faixa B (5 <= GEH < 10)', '#ffff33'),
    ('C', 'Faixa C (10 <= GEH < 12)', '#ff7f00'),
    ('D', 'Faixa D (GEH >= 12)', '#d7191c'),
    ('sem_link', 'Sem link associado', '#808080'),
]


def apply_geh_style(layer):
    """Aplica o estilo de simbologia categorizada por faixa de GEH (D5).

    Aplica um QgsCategorizedSymbolRenderer no campo 'faixa' com as cores de D5:
    A verde, B amarelo, C laranja, D vermelho, sem_link cinza.

    Args:
        layer (QgsVectorLayer): Camada vetorial de saída da calibração GEH.
    """
    if not layer or not layer.isValid():
        return

    categories = []
    for val, label, color_hex in GEH_CLASSES:
        symbol = QgsMarkerSymbol.createSimple({
            'color': color_hex,
            'size': '3.0',
            'outline_color': '#333333',
        })
        categories.append(QgsRendererCategory(val, symbol, label))

    renderer = QgsCategorizedSymbolRenderer('faixa', categories)
    layer.setRenderer(renderer)
    layer.triggerRepaint()


# --- Camadas de cenário (issue #2) -----------------------------------------

CAMPOS_REGISTRO = (
    'arc_id', 'link_id', 'sentido', 'comp_m', 'volume', 'vc', 'los',
    'tempo_h', 'atraso_h', 'escopo',
)


def registros_da_camada(layer):
    """Lê uma camada de alocação e devolve registros e geometrias por arc_id.

    Args:
        layer (QgsVectorLayer): Camada gerada por `flows_to_layer` (ou cópia).

    Returns:
        tuple: (registros, geometrias) — lista de dicts com `CAMPOS_REGISTRO`
            (NULL vira None) e dict {arc_id: QgsGeometry}.

    Raises:
        ValueError: se faltarem campos de `CAMPOS_REGISTRO` na camada.
    """
    nomes = [f.name() for f in layer.fields()]
    faltam = [c for c in CAMPOS_REGISTRO if c not in nomes]
    if faltam:
        raise ValueError(
            f"A camada '{layer.name()}' não tem os campos: {', '.join(faltam)}")
    registros = []
    geometrias = {}
    for feat in layer.getFeatures():
        reg = {}
        for campo in CAMPOS_REGISTRO:
            valor = feat[campo]
            reg[campo] = None if (valor is None or valor == NULL) else valor
        registros.append(reg)
        geom = feat.geometry()
        if geom is not None and not geom.isNull():
            geometrias[str(reg['arc_id'])] = QgsGeometry(geom)
    return registros, geometrias


def resumo_to_layer(ind, stats, cenario, camada, atraso_intersecoes_veic_h=None):
    """Materializa os indicadores de um cenário numa tabela sem geometria.

    Campos: `chave` (string), `valor` (double), `texto` (string). Uma linha por
    indicador escalar de `INDICADORES` (mais `atraso_intersecoes_veic_h` quando
    informado — argumento, `ind` ou `stats`, A3), mais linhas de metadados:
    `metodo`, `iteracoes`, `gap` (NULL se None), `cenario`, `camada` e `data`
    (ISO). Quando presentes nos stats (issues #4, #7, #9, #11): `theta` e
    `theta_origem` (SUE; 'padrao' ou 'usuario'), `unidade_matriz`,
    `unidade_capacidade`, `periodo_h`, `fator_k`, `fator_d`, `fator_conversao`,
    `ucp_origem` e `fator_k_origem` ('padrao' do preset ou 'usuario'), `classes`
    e `arcos_antes`/`arcos_depois` (contração de nós de grau 2).

    Args:
        ind (dict): Retorno de `scenarios.indicadores`.
        stats (dict): Estatísticas da alocação.
        cenario (str): Nome do cenário.
        camada (str): Nome da camada/tabela de alocação.
        atraso_intersecoes_veic_h (float | None): Atraso total nas interseções
            expandidas em veíc·h (opcional; se None, procura também em `ind` e
            `stats`).

    Returns:
        QgsVectorLayer: Tabela em memória (`<camada>_resumo`).
    """
    ind = ind or {}
    stats = stats or {}
    layer = QgsVectorLayer('None', f'{camada}_resumo', 'memory')
    provider = layer.dataProvider()
    provider.addAttributes([
        _create_field('chave', 'string'),
        _create_field('valor', 'double'),
        _create_field('texto', 'string'),
    ])
    layer.updateFields()

    linhas = []
    for chave, _rotulo, _unidade in INDICADORES:
        linhas.append((chave, ind.get(chave), None))
    atraso_inter = atraso_intersecoes_veic_h
    if atraso_inter is None:
        atraso_inter = ind.get('atraso_intersecoes_veic_h')
    if atraso_inter is None:
        atraso_inter = stats.get('atraso_intersecoes_veic_h')
    if atraso_inter is not None:
        linhas.append(('atraso_intersecoes_veic_h', float(atraso_inter), None))
    metodo = stats.get('metodo', stats.get('method'))
    iteracoes = stats.get('iteracoes', stats.get('iterations'))
    linhas.extend([
        ('metodo', None, None if metodo is None else str(metodo)),
        ('iteracoes', iteracoes, None),
        ('gap', stats.get('gap'), None),
        ('cenario', None, str(cenario or '')),
        ('camada', None, str(camada or '')),
        ('data', None, datetime.now().isoformat(timespec='seconds')),
    ])
    if stats.get('theta') is not None:
        linhas.append(('theta', float(stats['theta']), None))
    if stats.get('theta_origem') is not None:
        linhas.append(('theta_origem', None, str(stats['theta_origem'])))
    # Multiclasse e fatores de conversão (issues #4, #7), só quando presentes nos stats
    if stats.get('unidade_matriz') is not None:
        linhas.append(('unidade_matriz', None, str(stats['unidade_matriz'])))
    if stats.get('unidade_capacidade') is not None:
        linhas.append(('unidade_capacidade', None, str(stats['unidade_capacidade'])))
    for chave in ('periodo_h', 'fator_k', 'fator_d', 'fator_conversao'):
        if stats.get(chave) is not None:
            linhas.append((chave, float(stats[chave]), None))
    # Proveniência dos valores do preset ('padrao') ou digitados ('usuario')
    for chave in ('ucp_origem', 'fator_k_origem'):
        if stats.get(chave) is not None:
            linhas.append((chave, None, str(stats[chave])))
    # Contração de nós de grau 2 (decisão 8): sem contração, depois == antes
    for chave in ('arcos_antes', 'arcos_depois'):
        if stats.get(chave) is not None:
            linhas.append((chave, float(stats[chave]), None))
    if stats.get('classes'):
        linhas.append(('classes', None, ';'.join(
            '{}:{:g}'.format(c[0], float(c[1])) for c in stats['classes'])))
    feats = []
    for chave, valor, texto in linhas:
        feat = QgsFeature(layer.fields())
        feat.setAttributes([
            chave,
            None if valor is None else float(valor),
            texto,
        ])
        feats.append(feat)
    provider.addFeatures(feats)
    layer.updateExtents()
    return layer


def ler_resumo(layer_resumo):
    """Inverso de `resumo_to_layer`: dict chave → texto (se houver) ou valor."""
    meta = {}
    for feat in layer_resumo.getFeatures():
        texto = feat['texto']
        valor = feat['valor']
        if texto is not None and texto != NULL and texto != '':
            meta[feat['chave']] = str(texto)
        elif valor is None or valor == NULL:
            meta[feat['chave']] = None
        else:
            meta[feat['chave']] = float(valor)
    return meta


def comparacao_to_layer(linhas, geoms_base, geoms_prop, crs=None,
                        layer_name='comparacao'):
    """Materializa a comparação base × proposto numa camada LineString.

    A geometria vem do proposto; na falta dela, da base. Valores None viram
    NULL.

    Args:
        linhas (list[dict]): Retorno de `scenarios.comparar`.
        geoms_base (dict): {arc_id: QgsGeometry} do base.
        geoms_prop (dict): {arc_id: QgsGeometry} do proposto.
        crs: CRS (QgsCoordinateReferenceSystem | str | None).
        layer_name (str): Nome da camada.

    Returns:
        QgsVectorLayer: Camada em memória.
    """
    if crs and hasattr(crs, 'authid') and callable(crs.authid) and crs.isValid():
        crs_auth = crs.authid()
    elif crs and hasattr(crs, 'authid') and not callable(crs.authid):
        crs_auth = str(crs.authid)
    elif crs:
        crs_auth = str(crs)
    else:
        crs_auth = 'EPSG:4326'

    layer = QgsVectorLayer(f'LineString?crs={crs_auth}', layer_name, 'memory')
    provider = layer.dataProvider()
    spec = [
        ('arc_id', 'string'), ('link_id', 'string'), ('sentido', 'string'),
        ('status', 'string'), ('comp_m', 'double'), ('vol_base', 'double'),
        ('vol_prop', 'double'), ('dvol', 'double'), ('dvol_pct', 'double'),
        ('vc_base', 'double'), ('vc_prop', 'double'), ('dvc', 'double'),
        ('los_base', 'string'), ('los_prop', 'string'),
        ('mudanca_los', 'string'),
    ]
    provider.addAttributes([_create_field(n, t) for n, t in spec])
    layer.updateFields()

    feats = []
    for linha in (linhas or []):
        feat = QgsFeature(layer.fields())
        arc_id = linha['arc_id']
        geom = (geoms_prop or {}).get(arc_id)
        if geom is None:
            geom = (geoms_base or {}).get(arc_id)
        if geom is not None:
            feat.setGeometry(QgsGeometry(geom))
        valores = []
        for nome, tipo in spec:
            val = linha.get(nome)
            if val is None:
                valores.append(None)
            elif tipo == 'double':
                valores.append(float(val))
            else:
                valores.append(str(val))
        feat.setAttributes(valores)
        feats.append(feat)
    provider.addFeatures(feats)
    layer.updateExtents()
    return layer


def _linha_simbolo(cor, largura, tracejado=False):
    """Símbolo de linha simples, opcionalmente tracejado."""
    props = {'color': cor, 'width': str(largura)}
    if tracejado:
        props['line_style'] = 'dash'
    return QgsLineSymbol.createSimple(props)


def _fmt_limite(valor):
    """Formata um limite de classe como '{:+,.0f}'."""
    return '{:+,.0f}'.format(valor)


def _rot(rotulos, texto):
    """Rótulo traduzido de `texto` (a própria chave em inglês) ou o original."""
    return (rotulos or {}).get(texto, texto)


def apply_delta_style(layer, rotulos=None):
    """Estilo rule-based da variação de volume (proposto − base).

    Trechos só no proposto: verde tracejado; só na base: cinza tracejado.
    Trechos em ambos: 5 classes de `dvol` em torno de M = max |dvol|
    (ou uma única regra cinza 'No change' se M == 0).

    Args:
        layer (QgsVectorLayer): Camada de `comparacao_to_layer`.
        rotulos (dict | None): troca opcional dos rótulos fixos em inglês
            ('New link', 'Removed link', 'No change'); as chaves são os
            próprios textos em inglês. Os rótulos numéricos não mudam.
    """
    if not layer or not layer.isValid():
        return

    m = 0.0
    for feat in layer.getFeatures():
        if feat['status'] == 'ambos':
            dvol = feat['dvol']
            if dvol is not None and dvol != NULL:
                m = max(m, abs(float(dvol)))

    regras = [
        (_linha_simbolo('#1a9641', 1.2, True),
         '"status" = \'so_proposto\'', _rot(rotulos, 'New link')),
        (_linha_simbolo('#969696', 1.2, True),
         '"status" = \'so_base\'', _rot(rotulos, 'Removed link')),
    ]

    ambos = '"status" = \'ambos\''
    if m == 0.0:
        regras.append((_linha_simbolo('#bdbdbd', 0.4),
                       ambos, _rot(rotulos, 'No change')))
    else:
        l1, l2 = _fmt_limite(-0.5 * m), _fmt_limite(-0.1 * m)
        l3, l4 = _fmt_limite(0.1 * m), _fmt_limite(0.5 * m)
        lmin, lmax = _fmt_limite(-m), _fmt_limite(m)
        classes = [
            (f'{ambos} AND "dvol" < {-0.5 * m!r}',
             f'{lmin} to {l1}', '#2166ac', 2.0),
            (f'{ambos} AND "dvol" >= {-0.5 * m!r} AND "dvol" < {-0.1 * m!r}',
             f'{l1} to {l2}', '#67a9cf', 1.2),
            (f'{ambos} AND "dvol" >= {-0.1 * m!r} AND "dvol" <= {0.1 * m!r}',
             f'{l2} to {l3}', '#bdbdbd', 0.4),
            (f'{ambos} AND "dvol" > {0.1 * m!r} AND "dvol" <= {0.5 * m!r}',
             f'{l3} to {l4}', '#ef8a62', 1.2),
            (f'{ambos} AND "dvol" > {0.5 * m!r}',
             f'{l4} to {lmax}', '#b2182b', 2.0),
        ]
        for filtro, rotulo, cor, largura in classes:
            regras.append((_linha_simbolo(cor, largura), filtro, rotulo))

    layer.setRenderer(_renderer_por_regras(regras))
    layer.triggerRepaint()


LOS_CHANGE_CLASSES = [
    ('piorou', 'Worse LOS', '#d7191c', 1.6, False),
    ('melhorou', 'Better LOS', '#2c7bb6', 1.6, False),
    ('igual', 'Same LOS', '#cccccc', 0.4, False),
    ('novo', 'New link', '#1a9641', 1.2, True),
    ('removido', 'Removed link', '#969696', 1.2, True),
]


def apply_los_change_style(layer, rotulos=None):
    """Estilo categorizado da mudança de nível de serviço (`mudanca_los`).

    Args:
        layer (QgsVectorLayer): Camada de `comparacao_to_layer`.
        rotulos (dict | None): troca opcional dos rótulos em inglês ('Worse
            LOS', 'Better LOS', 'Same LOS', 'New link', 'Removed link').
    """
    if not layer or not layer.isValid():
        return
    categorias = [
        QgsRendererCategory(valor, _linha_simbolo(cor, largura, tracejado),
                            _rot(rotulos, rotulo))
        for valor, rotulo, cor, largura, tracejado in LOS_CHANGE_CLASSES
    ]
    layer.setRenderer(QgsCategorizedSymbolRenderer('mudanca_los', categorias))
    layer.triggerRepaint()


def skims_to_layer(linhas, layer_name='skims'):
    """Materializa a matriz longa de skims numa tabela sem geometria em memória (D2).

    Campos: ``origem`` e ``destino`` (``int`` quando todos os ids são inteiros
    em 32 bits, ``int64`` quando algum id inteiro excede 32 bits e ``string``
    quando há texto ou mistura), ``tempo_h`` (``double``), ``tempo_livre_h``
    (``double``), ``dist_km`` (``double``) e ``alcancavel`` (``int``). Linhas
    inalcançáveis gravam ``NULL`` nos três campos ``double`` e ``0`` em
    ``alcancavel``.

    Args:
        linhas (iterable[tuple]): Linhas de ``skims.calcular_skims`` no formato
            ``(origem, destino, tempo_h, tempo_livre_h, dist_km, alcancavel)``.
        layer_name (str): Nome da camada (padrão ``'skims'``).

    Returns:
        QgsVectorLayer: Tabela em memória sem geometria com todas as linhas.
    """
    if not layer_name:
        layer_name = 'skims'

    linhas_list = list(linhas or [])
    ids = [v for o, d, _th, _tlh, _dk, _alc in linhas_list for v in (o, d)]
    if ids and all(_is_integer_id(v) for v in ids):
        grande = any(int(v) < -2147483648 or int(v) > 2147483647 for v in ids)
        tipo_id = 'int64' if grande else 'int'
    else:
        tipo_id = 'string'

    layer = QgsVectorLayer('None', layer_name, 'memory')
    provider = layer.dataProvider()
    provider.addAttributes([
        _create_field('origem', tipo_id),
        _create_field('destino', tipo_id),
        _create_field('tempo_h', 'double'),
        _create_field('tempo_livre_h', 'double'),
        _create_field('dist_km', 'double'),
        _create_field('alcancavel', 'int'),
    ])
    layer.updateFields()

    eh_int = tipo_id in ('int', 'int64')
    layer_fields = layer.fields()
    lote = []
    for o, d, tempo_h, tempo_livre_h, dist_km, alcancavel in linhas_list:
        feat = QgsFeature(layer_fields)
        feat.setAttributes([
            int(o) if eh_int else (None if (o is None or o == NULL) else str(o)),
            int(d) if eh_int else (None if (d is None or d == NULL) else str(d)),
            None if (tempo_h is None or tempo_h == NULL) else float(tempo_h),
            None if (tempo_livre_h is None or tempo_livre_h == NULL) else float(tempo_livre_h),
            None if (dist_km is None or dist_km == NULL) else float(dist_km),
            0 if (alcancavel is None or alcancavel == NULL) else int(alcancavel),
        ])
        lote.append(feat)
        if len(lote) >= 20000:
            provider.addFeatures(lote)
            lote = []
    if lote:
        provider.addFeatures(lote)
    layer.updateExtents()
    return layer


def _crs_authid(crs):
    """Extrai o código CRS (authid) ou usa 'EPSG:4326' como padrão."""
    if crs and hasattr(crs, 'authid') and callable(crs.authid) and crs.isValid():
        return crs.authid()
    if crs and hasattr(crs, 'authid') and not callable(crs.authid):
        return str(crs.authid)
    if crs:
        return str(crs)
    return 'EPSG:4326'


def _tipo_campo_id(ids):
    """Infere o tipo de campo para IDs de zona: int, int64 ou string."""
    if ids and all(_is_integer_id(v) for v in ids):
        grande = any(int(v) < -2147483648 or int(v) > 2147483647 for v in ids)
        return 'int64' if grande else 'int'
    return 'string'


def _valor_fluxo(fluxos, arc, idx):
    """Obtém fluxo de um arco em lista/tupla (por índice) ou dicionário."""
    if isinstance(fluxos, dict):
        return float(fluxos.get(arc.arc_id, fluxos.get(arc, fluxos.get(idx, 0.0))))
    if isinstance(fluxos, (list, tuple)) and idx < len(fluxos):
        return float(fluxos[idx])
    return 0.0


def _to_point_xy(pt):
    """Converte (x, y), QgsPointXY, QgsPoint ou QgsGeometry pontual em QgsPointXY."""
    if pt is None:
        return None
    if isinstance(pt, QgsPointXY):
        return pt
    if isinstance(pt, QgsGeometry):
        if pt.isNull() or pt.isEmpty():
            return None
        return pt.asPoint()
    if hasattr(pt, 'x') and hasattr(pt, 'y') and callable(pt.x) and callable(pt.y):
        return QgsPointXY(float(pt.x()), float(pt.y()))
    if isinstance(pt, (tuple, list)) and len(pt) >= 2:
        return QgsPointXY(float(pt[0]), float(pt[1]))
    return None


def select_link_to_layer(
    arcs,
    fluxos_sl,
    fluxos_total,
    arcos_sel,
    crs=None,
    layer_name='select_link',
    fluxos_sl_classe=None,
    classes=None,
):
    """Materializa os fluxos da análise select-link numa camada LineString (D5).

    Conectores de centróide e movimentos de interseção
    (``scope in VIRTUAL_SCOPES``) são omitidos, preservando o índice original
    de cada arco para consultar ``fluxos_sl``, ``fluxos_total``, ``arcos_sel``
    e ``fluxos_sl_classe``.

    Campos: ``arc_id`` (string), ``link_id`` (int64 ou string, D3), ``sentido``
    (string), ``comp_m`` (double), ``escopo`` (string), ``volume_sl`` (double),
    ``volume_total`` (double), ``pct_sl`` (double; ``NULL`` quando
    ``volume_total <= 0``) e ``selecionado`` (int: 1 se o índice do arco está em
    ``arcos_sel``, 0 caso contrário). Quando ``fluxos_sl_classe`` é informado,
    adiciona ``vol_sl_<slug>`` (double) por classe, na ordem de ``classes``.

    Args:
        arcs (list): Lista de objetos ``Arc`` da rede.
        fluxos_sl (list | dict): Fluxos select-link por arco.
        fluxos_total (list | dict): Fluxos totais alocados por arco.
        arcos_sel (iterable[int]): Índices (em ``arcs``) dos arcos selecionados.
        crs (QgsCoordinateReferenceSystem | str | None): Sistema de referência.
        layer_name (str): Nome da camada (padrão ``'select_link'``).
        fluxos_sl_classe (dict | None): ``{nome_classe: [fluxos por arco]}``.
        classes (iterable | None): Lista de classes ``(nome, ucp, pesado)``,
            ``Classe`` ou nomes de classe para ordenar os campos por classe.

    Returns:
        QgsVectorLayer: Camada vetorial LineString em memória.
    """
    if not layer_name:
        layer_name = 'select_link'

    crs_auth = _crs_authid(crs)
    layer = QgsVectorLayer(f'LineString?crs={crs_auth}', layer_name, 'memory')
    provider = layer.dataProvider()

    published_arcs = [
        arc for arc in (arcs or [])
        if getattr(arc, 'scope', None) not in VIRTUAL_SCOPES
    ]
    int_link_id = bool(published_arcs) and all(
        _is_integer_id(getattr(arc, 'link_id', None))
        for arc in published_arcs
    )
    link_id_field_type = 'int64' if int_link_id else 'string'

    multi = bool(fluxos_sl_classe)
    classes_nomes = []
    campos_classe = []
    if multi:
        classes_iter = (
            list(classes) if classes is not None else list(fluxos_sl_classe.keys())
        )
        for item in classes_iter:
            nome = item.nome if hasattr(item, 'nome') else (
                item[0] if isinstance(item, (tuple, list)) else str(item)
            )
            if nome in fluxos_sl_classe:
                classes_nomes.append(nome)
        campos_classe = _campos_classes(classes_nomes, prefix='vol_sl_')

    fields = [
        _create_field('arc_id', 'string'),
        _create_field('link_id', link_id_field_type),
        _create_field('sentido', 'string'),
        _create_field('comp_m', 'double'),
        _create_field('escopo', 'string'),
        _create_field('volume_sl', 'double'),
        _create_field('volume_total', 'double'),
        _create_field('pct_sl', 'double'),
        _create_field('selecionado', 'int'),
    ]
    for campo in campos_classe:
        fields.append(_create_field(campo, 'double'))

    provider.addAttributes(fields)
    layer.updateFields()

    sel_set = set(arcos_sel or ())
    layer_fields = layer.fields()
    features = []
    for idx, arc in enumerate(arcs or []):
        if getattr(arc, 'scope', None) in VIRTUAL_SCOPES:
            continue

        v_sl = _valor_fluxo(fluxos_sl, arc, idx)
        v_total = _valor_fluxo(fluxos_total, arc, idx)
        pct_sl = (100.0 * v_sl / v_total) if v_total > 0.0 else None
        selecionado = 1 if idx in sel_set else 0

        sentido = 'fw' if getattr(arc, 'forward', True) else 'bw'
        if isinstance(arc.arc_id, tuple) and len(arc.arc_id) >= 2:
            sentido = str(arc.arc_id[1])

        feat = QgsFeature(layer_fields)
        if hasattr(arc, 'geometry') and arc.geometry:
            pts = [QgsPointXY(float(p[0]), float(p[1])) for p in arc.geometry]
            feat.setGeometry(QgsGeometry.fromPolylineXY(pts))

        link_id_val = int(arc.link_id) if int_link_id else str(arc.link_id)
        attrs = [
            str(arc.arc_id),
            link_id_val,
            sentido,
            float(arc.length),
            str(getattr(arc, 'scope', 'rodoviario')),
            v_sl,
            v_total,
            pct_sl,
            selecionado,
        ]
        if multi:
            for nome in classes_nomes:
                attrs.append(_valor_fluxo(fluxos_sl_classe[nome], arc, idx))
        feat.setAttributes(attrs)
        features.append(feat)

    if features:
        provider.addFeatures(features)
        layer.updateExtents()
    return layer


def select_link_matrix_to_layer(linhas, layer_name='select_link_matriz'):
    """Materializa a submatriz OD select-link numa tabela sem geometria (D5).

    Campos: ``origem`` e ``destino`` (``int``, ``int64`` ou ``string`` conforme
    os identificadores) e ``demanda`` (``double``).

    Args:
        linhas (iterable[tuple]): Pares ``(origem, destino, demanda)`` de
            ``selectlink.analisar``.
        layer_name (str): Nome da camada (padrão ``'select_link_matriz'``).

    Returns:
        QgsVectorLayer: Tabela em memória sem geometria.
    """
    if not layer_name:
        layer_name = 'select_link_matriz'

    linhas_list = list(linhas or [])
    ids = [v for o, d, _dem in linhas_list for v in (o, d)]
    tipo_id = _tipo_campo_id(ids)

    layer = QgsVectorLayer('None', layer_name, 'memory')
    provider = layer.dataProvider()
    provider.addAttributes([
        _create_field('origem', tipo_id),
        _create_field('destino', tipo_id),
        _create_field('demanda', 'double'),
    ])
    layer.updateFields()

    eh_int = tipo_id in ('int', 'int64')
    layer_fields = layer.fields()
    lote = []
    for o, d, demanda in linhas_list:
        feat = QgsFeature(layer_fields)
        feat.setAttributes([
            int(o) if eh_int else (None if (o is None or o == NULL) else str(o)),
            int(d) if eh_int else (None if (d is None or d == NULL) else str(d)),
            None if (demanda is None or demanda == NULL) else float(demanda),
        ])
        lote.append(feat)
        if len(lote) >= 20000:
            provider.addFeatures(lote)
            lote = []
    if lote:
        provider.addFeatures(lote)
    layer.updateExtents()
    return layer


def gravity_matrix_to_layer(linhas, layer_name='matriz_od_gravidade'):
    """Materializa a matriz OD do modelo gravitacional numa tabela sem geometria (D7).

    Campos: ``origem`` e ``destino`` (``int``, ``int64`` ou ``string`` conforme
    os identificadores) e ``demanda`` (``double``), relível como matriz OD.

    Args:
        linhas (iterable[tuple]): Pares ``(origem, destino, demanda)``.
        layer_name (str): Nome da camada (padrão ``'matriz_od_gravidade'``).

    Returns:
        QgsVectorLayer: Tabela em memória sem geometria.
    """
    if not layer_name:
        layer_name = 'matriz_od_gravidade'
    return select_link_matrix_to_layer(linhas, layer_name)


def desire_lines_to_layer(linhas, pontos_zona, crs=None, layer_name='desire_lines'):
    """Materializa linhas de desejo (reta entre centróides) em camada LineString (D5).

    Para cada linha ``(origem, destino, demanda)``, consulta os centróides em
    ``pontos_zona`` e cria uma feição linear de ``pontos_zona[origem]`` até
    ``pontos_zona[destino]``. Pares cuja origem ou destino não possuam ponto
    válido em ``pontos_zona`` são pulados.

    Campos: ``origem`` e ``destino`` (``int``, ``int64`` ou ``string``) e
    ``demanda`` (``double``).

    Args:
        linhas (iterable[tuple]): Pares ``(origem, destino, demanda)``.
        pontos_zona (dict): Mapeamento ``zona -> (x, y) | QgsPointXY | QgsGeometry``.
        crs (QgsCoordinateReferenceSystem | str | None): Sistema de referência.
        layer_name (str): Nome da camada (padrão ``'desire_lines'``).

    Returns:
        QgsVectorLayer: Camada vetorial LineString em memória.
    """
    if not layer_name:
        layer_name = 'desire_lines'

    pontos = pontos_zona or {}
    linhas_validas = []
    for o, d, demanda in (linhas or []):
        pt_o = _to_point_xy(pontos.get(o))
        pt_d = _to_point_xy(pontos.get(d))
        if pt_o is None or pt_d is None:
            continue
        linhas_validas.append((o, d, demanda, pt_o, pt_d))

    ids = [v for o, d, _dem, _po, _pd in linhas_validas for v in (o, d)]
    tipo_id = _tipo_campo_id(ids)

    crs_auth = _crs_authid(crs)
    layer = QgsVectorLayer(f'LineString?crs={crs_auth}', layer_name, 'memory')
    provider = layer.dataProvider()
    provider.addAttributes([
        _create_field('origem', tipo_id),
        _create_field('destino', tipo_id),
        _create_field('demanda', 'double'),
    ])
    layer.updateFields()

    eh_int = tipo_id in ('int', 'int64')
    layer_fields = layer.fields()
    lote = []
    for o, d, demanda, pt_o, pt_d in linhas_validas:
        feat = QgsFeature(layer_fields)
        feat.setGeometry(QgsGeometry.fromPolylineXY([pt_o, pt_d]))
        feat.setAttributes([
            int(o) if eh_int else (None if (o is None or o == NULL) else str(o)),
            int(d) if eh_int else (None if (d is None or d == NULL) else str(d)),
            None if (demanda is None or demanda == NULL) else float(demanda),
        ])
        lote.append(feat)
        if len(lote) >= 20000:
            provider.addFeatures(lote)
            lote = []
    if lote:
        provider.addFeatures(lote)
    layer.updateExtents()
    return layer


def _resolver_classes_fluxo(stats, classes):
    """Extrai ``(multi, fluxos_classe, classes_nomes, campos_classe)``."""
    stats = stats or {}
    fluxos_classe = stats.get('fluxos_classe')
    if not fluxos_classe:
        return False, None, [], []
    classes_iter = (
        list(classes)
        if classes is not None
        else list(stats.get('classes') or fluxos_classe.keys())
    )
    classes_nomes = []
    for item in classes_iter:
        nome = item.nome if hasattr(item, 'nome') else (
            item[0] if isinstance(item, (tuple, list)) else str(item)
        )
        if nome in fluxos_classe:
            classes_nomes.append(nome)
    return True, fluxos_classe, classes_nomes, _campos_classes(classes_nomes)


_MOVIMENTOS_INTERNOS = (CONNECTOR_LINK_ID, 'aproximacao')


def _movimentos_publicaveis(arcs):
    """Pares ``(idx, arc)`` de movimentos reais em interseções expandidas (A3, A10.5).

    Seleciona arcos com ``scope == MOVIMENTO_SCOPE`` e ignora arcos internos
    (pontes de conector ``params['movimento'] == CONNECTOR_LINK_ID`` e arcos de
    aproximação ``params['movimento'] == 'aproximacao'``). Preserva o índice
    original em ``arcs`` para indexação em ``fluxos``.
    """
    movs = []
    for idx, arc in enumerate(arcs or []):
        if getattr(arc, 'scope', None) != MOVIMENTO_SCOPE:
            continue
        params = getattr(arc, 'params', None) or {}
        if params.get('movimento') in _MOVIMENTOS_INTERNOS:
            continue
        movs.append((idx, arc))
    return movs


def _aproximacoes_por_chave(arcs, fluxos):
    """Mapeia ``(no, de_arc_id) -> (cap_aprox, atraso_aprox_s, src_cap_aprox)`` (A10.5).

    Localiza arcos virtuais ``scope == MOVIMENTO_SCOPE`` com
    ``params['movimento'] == 'aproximacao'``, avalia o atraso dependente do
    fluxo em segundos pela VDF do arco (tipicamente Akçelik) usando o fluxo
    total em ``fluxos`` (em UCP no modo multiclasse, seguindo a convenção de
    :func:`flows_to_layer`) e extrai capacidade e proveniência.
    """
    aprox = {}
    for idx, arc in enumerate(arcs or []):
        if getattr(arc, 'scope', None) != MOVIMENTO_SCOPE:
            continue
        params = getattr(arc, 'params', None) or {}
        if params.get('movimento') != 'aproximacao':
            continue
        no = params.get('no')
        de_arc_id = params.get('de_arc_id')
        if no is None or de_arc_id is None:
            continue

        cap_val = float(arc.capacity) if arc.capacity is not None else None
        cap_num = cap_val if cap_val is not None else 0.0
        v_ucp = _valor_fluxo(fluxos, arc, idx)
        t0_min = float(arc.t0) if arc.t0 is not None else 0.0
        if v_ucp > 0.0 and cap_num > 0.0:
            spec = vdf.especificacoes([arc])[0]
            t_min = vdf.tempo(spec, t0_min, v_ucp, cap_num)
            atraso_s = max(0.0, float(t_min) - t0_min) * 60.0
        else:
            atraso_s = 0.0

        sources = getattr(arc, 'sources', None) or {}
        src_raw = sources.get('capacidade')
        if src_raw is None:
            src_raw = sources.get('cap_aprox')
        src_cap = (
            str(src_raw)
            if src_raw is not None and src_raw != NULL and src_raw != ''
            else 'padrao'
        )
        aprox[(no, de_arc_id)] = (cap_val, atraso_s, src_cap)
    return aprox


def _penalidade_movimento_s(arc):
    """Extrai a penalidade de um arco de movimento em segundos."""
    params = getattr(arc, 'params', None) or {}
    pen_raw = params.get('penalidade_s')
    if pen_raw is not None:
        return float(pen_raw)
    t0_min = getattr(arc, 't0', 0.0)
    return float(t0_min or 0.0) * 60.0


def atraso_intersecoes_veic_h(arcs, fluxos, stats=None, classes=None):
    """Calcula o atraso total nas interseções expandidas em veíc·h (A3, A10.5).

    Soma ``volume * ((penalidade_s + atraso_aprox_s) / 3600)`` sobre todos os
    movimentos publicáveis (``scope == MOVIMENTO_SCOPE``, ignorando pontes de
    conector e arcos de aproximação). Quando existe arco de aproximação
    correspondente ao ``(no, de_arc_id)`` do movimento, ``atraso_aprox_s`` é o
    atraso dependente do fluxo em segundos calculado pela VDF do arco de
    aproximação sobre ``fluxos`` (em UCP no modo multiclasse, mesma convenção
    dos links em :func:`flows_to_layer`); caso contrário é ``0.0``. No modo
    multiclasse (``stats['fluxos_classe']``), ``volume`` é a soma dos fluxos
    por classe em veículos, preservando a consistência com ``veic_h`` e
    ``atraso_veic_h`` dos indicadores por link.

    Args:
        arcs (list): Lista de arcos da rede (incluindo movimentos e aproximações).
        fluxos (list | dict): Fluxos alocados por arco (em UCP no multiclasse).
        stats (dict | None): Estatísticas da alocação (opcional).
        classes (iterable | None): Classes de demanda (opcional).

    Returns:
        float: Atraso total nas interseções em veíc·h (``0.0`` sem movimentos).
    """
    multi, fluxos_classe, classes_nomes, _campos = _resolver_classes_fluxo(
        stats, classes
    )
    aprox_map = _aproximacoes_por_chave(arcs, fluxos)
    total = 0.0
    for idx, arc in _movimentos_publicaveis(arcs):
        if multi:
            v = sum(_valor_fluxo(fluxos_classe[n], arc, idx) for n in classes_nomes)
        else:
            v = _valor_fluxo(fluxos, arc, idx)
        pen_s = _penalidade_movimento_s(arc)
        params = getattr(arc, 'params', None) or {}
        aprox_info = aprox_map.get((params.get('no'), params.get('de_arc_id')))
        atraso_aprox_s = aprox_info[1] if aprox_info is not None else 0.0
        total += v * ((pen_s + atraso_aprox_s) / 3600.0)
    return total


def movimentos_to_layer(
    arcs,
    fluxos,
    stats=None,
    crs=None,
    layer_name='movimentos',
    classes=None,
):
    """Materializa os movimentos em interseções expandidas numa camada Point (A3, A10.5).

    Filtra ``scope == MOVIMENTO_SCOPE`` omitindo arcos internos (pontes de
    conector ``movimento == 'conector'`` e arcos de aproximação
    ``movimento == 'aproximacao'``), preservando o índice original em ``arcs``
    para consultar ``fluxos`` e ``stats['fluxos_classe']``. Cada movimento é
    casado ao arco de aproximação do seu ``de_arc_id`` no mesmo ``no`` (se
    houver).

    Campos: ``no`` (string), ``de_link_id`` e ``para_link_id`` (``int64``
    quando todos os identificadores são inteiros, senão ``string``),
    ``de_arc_id`` (string), ``para_arc_id`` (string), ``movimento`` (string),
    ``controle`` (string; ``NULL`` quando sem controle), ``penalidade_s``
    (double), ``volume`` (double; veículos), ``atraso_veic_h`` (double;
    ``volume * (penalidade_s + atraso_aprox_s) / 3600``, tomando
    ``atraso_aprox_s = 0`` quando ausente), ``src_penalidade_s`` (string),
    ``cap_aprox`` (double; capacidade da aproximação em veíc/h ou UCP/h,
    ``NULL`` sem arco de aproximação), ``atraso_aprox_s`` (double; atraso
    dependente do fluxo em segundos calculado pela VDF da aproximação usando
    ``fluxos``/UCP, ``NULL`` sem arco de aproximação) e ``src_cap_aprox``
    (string; proveniência de ``cap_aprox``, ``NULL`` sem arco de aproximação).
    No modo multiclasse adiciona ``vol_<slug>`` por classe e ``volume_ucp``.

    Args:
        arcs (list): Lista de arcos da rede (incluindo movimentos e aproximações).
        fluxos (list | dict): Fluxos alocados por arco (em UCP no multiclasse).
        stats (dict | None): Estatísticas da alocação (opcional).
        crs (QgsCoordinateReferenceSystem | str | None): Sistema de referência.
        layer_name (str): Nome da camada (ex.: ``'<tabela>_movimentos'``;
            padrão ``'movimentos'``).
        classes (iterable | None): Classes de demanda (opcional).

    Returns:
        QgsVectorLayer: Camada vetorial Point em memória.
    """
    if not layer_name:
        layer_name = 'movimentos'

    crs_auth = _crs_authid(crs)
    layer = QgsVectorLayer(f'Point?crs={crs_auth}', layer_name, 'memory')
    provider = layer.dataProvider()

    movs = _movimentos_publicaveis(arcs)
    aprox_map = _aproximacoes_por_chave(arcs, fluxos)
    link_ids_mov = [
        val
        for _idx, arc in movs
        for val in (
            (getattr(arc, 'params', None) or {}).get('de_link_id'),
            (getattr(arc, 'params', None) or {}).get('para_link_id'),
        )
    ]
    int_link_id = bool(movs) and all(_is_integer_id(val) for val in link_ids_mov)
    link_id_field_type = 'int64' if int_link_id else 'string'

    multi, fluxos_classe, classes_nomes, campos_classe = _resolver_classes_fluxo(
        stats, classes
    )

    fields = [
        _create_field('no', 'string'),
        _create_field('de_link_id', link_id_field_type),
        _create_field('para_link_id', link_id_field_type),
        _create_field('de_arc_id', 'string'),
        _create_field('para_arc_id', 'string'),
        _create_field('movimento', 'string'),
        _create_field('controle', 'string'),
        _create_field('penalidade_s', 'double'),
        _create_field('volume', 'double'),
        _create_field('atraso_veic_h', 'double'),
        _create_field('src_penalidade_s', 'string'),
        _create_field('cap_aprox', 'double'),
        _create_field('atraso_aprox_s', 'double'),
        _create_field('src_cap_aprox', 'string'),
    ]
    if multi:
        for campo in campos_classe:
            fields.append(_create_field(campo, 'double'))
        fields.append(_create_field('volume_ucp', 'double'))

    provider.addAttributes(fields)
    layer.updateFields()

    layer_fields = layer.fields()
    features = []
    for idx, arc in movs:
        params = getattr(arc, 'params', None) or {}
        sources = getattr(arc, 'sources', None) or {}

        v_raw = _valor_fluxo(fluxos, arc, idx)
        if multi:
            v_ucp = v_raw
            vols_classe = [
                _valor_fluxo(fluxos_classe[nome], arc, idx)
                for nome in classes_nomes
            ]
            v = sum(vols_classe)
        else:
            v_ucp = v_raw
            vols_classe = []
            v = v_raw

        pen_s = _penalidade_movimento_s(arc)
        aprox_info = aprox_map.get((params.get('no'), params.get('de_arc_id')))
        if aprox_info is not None:
            cap_aprox, atraso_aprox_s, src_cap_aprox = aprox_info
        else:
            cap_aprox, atraso_aprox_s, src_cap_aprox = None, None, None
        atraso_vh = v * ((pen_s + (atraso_aprox_s or 0.0)) / 3600.0)

        no_raw = params.get('no')
        pt_raw = no_raw
        if pt_raw is None and getattr(arc, 'geometry', None):
            pt_raw = arc.geometry[0]
        pt = _to_point_xy(pt_raw)

        de_lid = params.get('de_link_id')
        para_lid = params.get('para_link_id')
        if int_link_id:
            de_lid_val = int(de_lid)
            para_lid_val = int(para_lid)
        else:
            de_lid_val = _clean_field_val(de_lid, 'str')
            para_lid_val = _clean_field_val(para_lid, 'str')

        ctrl_raw = params.get('controle')
        ctrl_val = None if (ctrl_raw is None or ctrl_raw == NULL or ctrl_raw == '') else str(ctrl_raw)

        feat = QgsFeature(layer_fields)
        if pt is not None:
            feat.setGeometry(QgsGeometry.fromPointXY(pt))

        attrs = [
            _clean_field_val(no_raw, 'str'),
            de_lid_val,
            para_lid_val,
            _clean_field_val(params.get('de_arc_id'), 'str'),
            _clean_field_val(params.get('para_arc_id'), 'str'),
            _clean_field_val(params.get('movimento'), 'str'),
            ctrl_val,
            pen_s,
            v,
            atraso_vh,
            str(sources.get('penalidade_s', 'padrao')),
            cap_aprox,
            atraso_aprox_s,
            src_cap_aprox,
        ]
        if multi:
            attrs.extend(vols_classe)
            attrs.append(v_ucp)

        feat.setAttributes(attrs)
        features.append(feat)

    if features:
        provider.addFeatures(features)
        layer.updateExtents()
    return layer


__all__ = [
    'flows_to_layer',
    'apply_vc_style',
    'calibration_to_layer',
    'apply_geh_style',
    'provenance_summary',
    'urban_arc_count',
    'GEH_CLASSES',
    'CAMPOS_REGISTRO',
    'registros_da_camada',
    'slug_classe',
    'resumo_to_layer',
    'ler_resumo',
    'comparacao_to_layer',
    'apply_delta_style',
    'apply_los_change_style',
    'skims_to_layer',
    'select_link_to_layer',
    'select_link_matrix_to_layer',
    'gravity_matrix_to_layer',
    'desire_lines_to_layer',
    'atraso_intersecoes_veic_h',
    'movimentos_to_layer',
]
