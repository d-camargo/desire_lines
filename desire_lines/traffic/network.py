# coding=utf-8
"""Construção da rede rodoviária e conversão em arcos direcionados (D5, D7, D8)."""

import math
from .params import (
    CAPACIDADE_POR_FAIXA_CLASSE,
    _classe,
    _normaliza_tabela_classes,
    resolve,
)
from .hcm import segment_capacity

# Conector centróide->nó (D4/D8): capacidade alta e custo desprezível para não
# virar gargalo nem influenciar a escolha de rota, servindo só de "rampa de
# acesso" da zona até a malha.
CONNECTOR_LINK_ID = 'conector'
CONNECTOR_CAPACITY_VPH = 999999.0
CONNECTOR_FFS_KMH = 999.0

# Arco virtual de movimento em interseção expandida (A3, `traffic/movimentos.py`):
# modela proibição e penalidade de conversão sem virar feição na camada de saída.
MOVIMENTO_SCOPE = 'movimento'
VIRTUAL_SCOPES = (CONNECTOR_LINK_ID, MOVIMENTO_SCOPE)

# Ancoragem de centróides por projeção no link mais próximo (D1/D2, 0.6.2):
# a menos de ANCHOR_END_TOL_M de uma ponta, dividir o link só criaria um
# pedaço degenerado — ancora no nó da ponta; projeções em links distintos
# mais próximas que ANCHOR_AMBIGUITY_M uma da outra são a mesma junção (não
# ambiguidade), e links quase equidistantes com projeções distantes entre si
# são ambíguos — caem para o nó mais próximo; conector mais longo que
# CONNECTOR_WARN_M é motivo de aviso no painel (D3).
ANCHOR_END_TOL_M = 0.5
ANCHOR_AMBIGUITY_M = 0.5
CONNECTOR_WARN_M = 1000.0
DEGREES_SUSPECT_SPAN = 10.0

_MAX_IDS_CAPACIDADE_AUSENTE = 10


class CapacidadeAusenteError(ValueError):
    """Erro levantado quando ``exigir_capacidade=True`` e links não têm capacidade > 0.

    Attributes:
        ids (list): Lista de ``link_id`` dos links sem capacidade informada (> 0).
    """

    def __init__(self, ids):
        self.ids = list(ids)
        total = len(self.ids)
        amostra = ', '.join(str(lid) for lid in self.ids[:_MAX_IDS_CAPACIDADE_AUSENTE])
        if total > _MAX_IDS_CAPACIDADE_AUSENTE:
            amostra += ', ...'
        msg = (f"{total} link(s) without informed capacity "
               f"(capacity unit veh/day, no HCM fallback): {amostra}")
        super().__init__(msg)


class Arc(object):
    """Representa um arco direcionado na malha rodoviária.

    Attributes:
        arc_id (tuple | str): Identificador único do arco direcionado.
        link_id (any): Identificador do link/feição de origem.
        from_node (tuple): Coordenadas (x, y) arredondadas do nó inicial.
        to_node (tuple): Coordenadas (x, y) arredondadas do nó final.
        length (float): Comprimento do trecho em metros.
        t0 (float): Tempo de viagem a fluxo livre em minutos.
        capacity (float): Capacidade por sentido em veíc/h.
        scope (str): Escopo do trecho ('rodoviario', 'urbano', 'conector' ou 'movimento').
        params (dict): Parâmetros HCM resolvidos.
        sources (dict): Proveniência das origens dos parâmetros ('padrao', 'oficial', 'usuario').
        geometry (list): Lista de coordenadas (x, y) na direção do arco.
        forward (bool): True se for o sentido direto (origem->destino), False se for o reverso.
    """

    def __init__(
        self,
        arc_id,
        link_id,
        from_node,
        to_node,
        length,
        t0,
        capacity,
        scope,
        params,
        sources,
        geometry,
        forward=True,
    ):
        self.arc_id = arc_id
        self.link_id = link_id
        self.from_node = from_node
        self.to_node = to_node
        self.length = float(length)
        self.t0 = float(t0)
        self.capacity = float(capacity)
        self.scope = scope
        self.params = params or {}
        self.sources = sources or {}
        self.geometry = geometry or []
        self.forward = bool(forward)

    def __repr__(self):
        return (
            f"<Arc id={self.arc_id!r} {self.from_node} -> {self.to_node} "
            f"len={self.length:.1f}m t0={self.t0:.2f}min cap={self.capacity:.0f}veic/h "
            f"scope={self.scope!r}>"
        )


def node_key(pt, precision=3):
    """Gera uma chave única de nó (x, y) arredondada à precisão especificada.

    Args:
        pt: Tupla (x, y), lista [x, y] ou objeto com métodos x() e y().
        precision (int): Número de casas decimais para snap/arredondamento (padrão 3).

    Returns:
        tuple: (round(x, precision), round(y, precision)).
    """
    if hasattr(pt, 'x') and hasattr(pt, 'y'):
        x = pt.x() if callable(pt.x) else pt.x
        y = pt.y() if callable(pt.y) else pt.y
    else:
        x, y = pt[0], pt[1]
    return (round(float(x), precision), round(float(y), precision))


def extract_points(geometry):
    """Extrai lista de coordenadas (x, y) de uma geometria.

    Suporta QgsGeometry (LineString/MultiLineString), dicionário GeoJSON e lista de pontos.

    Args:
        geometry: Objeto de geometria QGIS, dict GeoJSON ou lista de pontos [(x, y), ...].

    Returns:
        list: Lista de tuplas (x, y).
    """
    if geometry is None:
        return []

    # Lista/tupla de pontos
    if isinstance(geometry, (list, tuple)):
        if not geometry:
            return []
        first = geometry[0]
        if isinstance(first, (list, tuple)) and len(first) >= 2:
            return [(float(pt[0]), float(pt[1])) for pt in geometry]
        return []

    # Dict estilo GeoJSON
    if isinstance(geometry, dict):
        coords = geometry.get('coordinates', [])
        gtype = str(geometry.get('type', '')).lower()
        if gtype == 'linestring':
            return [(float(pt[0]), float(pt[1])) for pt in coords]
        elif gtype == 'multilinestring' and coords:
            flat = []
            for line in coords:
                flat.extend([(float(pt[0]), float(pt[1])) for pt in line])
            return flat

    # QgsGeometry ou objeto compatível QGIS
    if hasattr(geometry, 'asPolyline') and callable(geometry.asPolyline):
        polyline = geometry.asPolyline()
        if polyline:
            return [(float(pt.x()), float(pt.y())) for pt in polyline]

    if hasattr(geometry, 'asMultiPolyline') and callable(geometry.asMultiPolyline):
        multi = geometry.asMultiPolyline()
        if multi:
            flat = []
            for line in multi:
                flat.extend([(float(pt.x()), float(pt.y())) for pt in line])
            return flat

    return []


def calculate_length_m(points):
    """Calcula o comprimento acumulado em metros de uma linha representada por pontos (x, y).

    Presume coordenadas projetadas em metros (CRS métrico).

    Args:
        points (list): Lista de tuplas (x, y).

    Returns:
        float: Comprimento total em metros.
    """
    if not points or len(points) < 2:
        return 0.0

    total = 0.0
    for (x1, y1), (x2, y2) in zip(points[:-1], points[1:]):
        total += math.hypot(x2 - x1, y2 - y1)
    return total


def calculate_free_flow_time(length_m, ffs_kmh):
    """Calcula o tempo de viagem a fluxo livre (t0) em minutos.

    Args:
        length_m (float): Comprimento em metros.
        ffs_kmh (float): Velocidade de fluxo livre em km/h.

    Returns:
        float: Tempo em minutos (t0).
    """
    length_km = float(length_m) / 1000.0
    speed = float(ffs_kmh) if ffs_kmh is not None and float(ffs_kmh) > 0 else 80.0
    return (length_km / speed) * 60.0


def build_directed_arcs(link_id, points, feature=None, overrides=None, length_m=None, precision=3,
                        field_map=None, complemento=None, defaults=None,
                        capacidade_em_ucp=False, tabela_classes=None,
                        exigir_capacidade=False):
    """Constrói os arcos direcionados (1 ou 2 arcos por link) para um link rodoviário (D1, D5).

    Args:
        link_id (any): Identificador único do link.
        points (list): Lista de tuplas (x, y).
        feature (dict | QgsFeature | None): Feição com atributos da rodovia.
        overrides (dict | None): Parâmetros sobrescritos pelo usuário.
        length_m (float | None): Comprimento em metros (se None, calculado dos pontos).
        precision (int): Precisão do snap de nós.
        field_map (dict | None): Parâmetro -> nome do campo mapeado na camada (D2).
        complemento (dict | None): Atributos da camada complementar deste link (D4).
        defaults (dict | None): Valor onde não há dado, por parâmetro (D4).
        capacidade_em_ucp (bool): Modo multiclasse (issue #4). A capacidade HCM é
            calculada com % de pesados = 0 (f_HV = 1), porque os pesados já entram
            pela UCP, e a proveniência do parâmetro de pesados vira `'multiclasse'`.
            Capacidade informada pelo usuário (`capacidade > 0`) é lida como UCP/h.
        tabela_classes (dict | None): Tabela por classe funcional urbana do usuário
            (ex.: saída de ``params.ler_tabela_classes``); quando fornece ``lanes``,
            ``vel_livre`` ou ``cap_faixa``, a origem correspondente é ``'usuario'``
            (decisão 5).
        exigir_capacidade (bool): Quando ``True``, não usa a capacidade calculada
            (HCM ou classe urbana) como fallback quando a capacidade informada
            não for > 0, levantando :class:`CapacidadeAusenteError`.

    Returns:
        tuple: (arc_fw, arc_bw) com os arcos direto e reverso (arc_bw é None quando mão única).

    Raises:
        ValueError: Se a geometria tiver menos de 2 pontos.
        CapacidadeAusenteError: Se ``exigir_capacidade=True`` e a capacidade
            informada não for > 0.
    """
    if not points or len(points) < 2:
        raise ValueError(f"Link {link_id} não possui geometria válida com ao menos 2 pontos.")

    if length_m is None:
        length_m = calculate_length_m(points)

    valores, origens = resolve(feature=feature, overrides=overrides, field_map=field_map,
                               complemento=complemento, defaults=defaults,
                               tabela_classes=tabela_classes)

    cap_inf = valores.get('capacidade', 0.0)
    try:
        cap_val = float(cap_inf) if cap_inf is not None else 0.0
    except (TypeError, ValueError):
        cap_val = 0.0
    cap_valida = math.isfinite(cap_val) and cap_val > 0.0
    if exigir_capacidade and not cap_valida:
        raise CapacidadeAusenteError([link_id])

    classe = _classe(valores)
    cap_faixa_usuario = False
    if classe in CAPACIDADE_POR_FAIXA_CLASSE:
        # Classe funcional urbana (A4/D16): cap/faixa × faixas por sentido, escopo 'urbano'.
        lanes_val = valores.get('lanes', 1)
        lanes = int(lanes_val) if lanes_val else 1
        if lanes < 1:
            lanes = 1
        cap_faixa = CAPACIDADE_POR_FAIXA_CLASSE[classe]
        entrada_classe = _normaliza_tabela_classes(tabela_classes).get(classe)
        if entrada_classe and entrada_classe.get('cap_faixa') is not None:
            try:
                cf_val = float(entrada_classe['cap_faixa'])
                if math.isfinite(cf_val) and cf_val > 0.0:
                    cap_faixa = cf_val
                    cap_faixa_usuario = True
            except (TypeError, ValueError):
                pass
        cap_calc = cap_faixa * lanes
        scope = 'urbano'
        if capacidade_em_ucp:
            origens = dict(origens)
            origens['pct_veic_pesados'] = 'multiclasse'
    elif capacidade_em_ucp:
        # Pesados entram pela UCP: capacidade sem f_HV (não descontar duas vezes).
        valores_cap = dict(valores)
        valores_cap['pct_veic_pesados'] = 0.0
        valores_cap.pop('pct_hv', None)
        cap_calc, scope = segment_capacity(valores_cap)
        origens = dict(origens)
        origens['pct_veic_pesados'] = 'multiclasse'
    else:
        cap_calc, scope = segment_capacity(valores)

    cap = cap_val if cap_valida else cap_calc
    if not cap_valida and cap_faixa_usuario:
        origens = dict(origens)
        origens['capacidade'] = 'usuario'

    t0_inf = valores.get('tempo_livre', 0.0)
    try:
        t0_val = float(t0_inf) if t0_inf is not None else 0.0
    except (TypeError, ValueError):
        t0_val = 0.0
    ffs = valores.get('vel_livre', 80.0)
    t0 = t0_val if t0_val > 0.0 else calculate_free_flow_time(length_m, ffs)

    u = node_key(points[0], precision)
    v = node_key(points[-1], precision)

    arc_fw = Arc(
        arc_id=(link_id, 'fw'),
        link_id=link_id,
        from_node=u,
        to_node=v,
        length=length_m,
        t0=t0,
        capacity=cap,
        scope=scope,
        params=valores,
        sources=origens,
        geometry=list(points),
        forward=True,
    )

    if valores.get('mao_unica', False):
        return arc_fw, None

    arc_bw = Arc(
        arc_id=(link_id, 'bw'),
        link_id=link_id,
        from_node=v,
        to_node=u,
        length=length_m,
        t0=t0,
        capacity=cap,
        scope=scope,
        params=valores,
        sources=origens,
        geometry=list(reversed(points)),
        forward=False,
    )

    return arc_fw, arc_bw


def build_network(features, overrides=None, precision=3, id_field=None, field_map=None,
                  complementos=None, defaults=None, capacidade_em_ucp=False,
                  tabela_classes=None, exigir_capacidade=False):
    """Processa uma coleção de feições/links rodoviários e constrói a rede de arcos direcionados.

    Args:
        features (iterable): Iterável de feições (QgsFeature, dicts com 'geometry'/'attributes' ou objetos).
        overrides (dict | None): Sobrescritas globais de parâmetros pelo usuário.
        precision (int): Casas decimais para snap de nós (padrão 3).
        id_field (str | None): Nome do campo de ID do link. Se None, tenta 'id', 'gid', 'link_id', etc. ou índice numérico.
        field_map (dict | None): Parâmetro -> nome do campo mapeado na camada (D2).
        complementos (dict | None): {id da feição: attrs} da camada complementar (D4).
            A chave é ``feat.id()`` em QgsFeature e ``feat.get('fid')`` em dict.
        defaults (dict | None): Valor onde não há dado, por parâmetro (D4).
        capacidade_em_ucp (bool): Modo multiclasse; ver `build_directed_arcs`.
        tabela_classes (dict | None): Tabela por classe funcional urbana do usuário;
            ver `build_directed_arcs` (decisão 5).
        exigir_capacidade (bool): Quando ``True``, exige capacidade informada > 0
            em todos os links (sem fallback HCM ou classe urbana), acumulando os
            ``link_id`` ausentes e levantando :class:`CapacidadeAusenteError` ao
            final; ver `build_directed_arcs`.

    Returns:
        list: Lista de objetos Arc direcionados (1 ou 2 arcos por link).

    Raises:
        ValueError: Se ``id_field`` informado não existir na feição.
        CapacidadeAusenteError: Se ``exigir_capacidade=True`` e ao menos um link
            não tiver capacidade informada > 0.
    """
    arcs = []
    if not features:
        return arcs
    complementos = complementos or {}
    sem_capacidade = []

    idx = 0
    for feat in features:
        idx += 1
        link_id = None
        geometry = None
        attr_dict = None
        fid = None

        if isinstance(feat, dict):
            geometry = feat.get('geometry')
            attr_dict = feat.get('attributes', feat)
            fid = feat.get('fid')
            if id_field and id_field in feat:
                link_id = feat[id_field]
            elif 'id' in feat:
                link_id = feat['id']
            elif 'link_id' in feat:
                link_id = feat['link_id']
            elif 'gid' in feat:
                link_id = feat['gid']
        else:
            if hasattr(feat, 'geometry') and callable(feat.geometry):
                geometry = feat.geometry()
            elif hasattr(feat, 'geometry'):
                geometry = feat.geometry

            if hasattr(feat, 'id') and callable(feat.id):
                link_id = feat.id()
                fid = link_id

            if id_field and hasattr(feat, 'attribute'):
                try:
                    link_id = feat.attribute(id_field)
                except KeyError as exc:
                    raise ValueError(
                        f"Link id field '{id_field}' not found in the highway layer"
                    ) from exc

            attr_dict = feat

        if link_id is None:
            link_id = idx

        points = extract_points(geometry)
        if not points or len(points) < 2:
            continue

        try:
            fw, bw = build_directed_arcs(
                link_id=link_id,
                points=points,
                feature=attr_dict,
                overrides=overrides,
                precision=precision,
                field_map=field_map,
                complemento=complementos.get(fid) if fid is not None else None,
                defaults=defaults,
                capacidade_em_ucp=capacidade_em_ucp,
                tabela_classes=tabela_classes,
                exigir_capacidade=exigir_capacidade,
            )
        except CapacidadeAusenteError as exc:
            sem_capacidade.extend(exc.ids)
            continue
        if fw is not None:
            arcs.append(fw)
        if bw is not None:
            arcs.append(bw)

    if sem_capacidade:
        raise CapacidadeAusenteError(sem_capacidade)

    return arcs


def coords_crs_mismatch(extent, is_geographic):
    """Verifica se as coordenadas do extent são incompatíveis com o tipo de CRS (D8).

    Args:
        extent: Tupla/lista (xmin, ymin, xmax, ymax) ou objeto com
            xMinimum/yMinimum/xMaximum/yMaximum.
        is_geographic (bool): True se o CRS é geográfico (graus), False se projetado (metros).

    Returns:
        str | None:
            - 'out_of_geographic_range' se CRS for geográfico mas coordenadas
              estiverem fora de [-180, 180] x [-90, 90].
            - 'degrees_in_projected' se CRS for projetado mas coordenadas
              estiverem dentro de [-180, 180] x [-90, 90] com dimensão máxima
              positiva e menor que DEGREES_SUSPECT_SPAN.
            - None se não houver inconsistência detectada ou se o extent for degenerado.
    """
    if extent is None:
        return None
    if hasattr(extent, 'isNull') and callable(extent.isNull) and extent.isNull():
        return None
    if hasattr(extent, 'xMinimum'):
        x1 = extent.xMinimum()
        y1 = extent.yMinimum()
        x2 = extent.xMaximum()
        y2 = extent.yMaximum()
    else:
        try:
            x1, y1, x2, y2 = extent[:4]
        except (TypeError, ValueError):
            return None

    xmin, xmax = (x1, x2) if x1 <= x2 else (x2, x1)
    ymin, ymax = (y1, y2) if y1 <= y2 else (y2, y1)

    if is_geographic:
        if xmin < -180.0 or xmax > 180.0 or ymin < -90.0 or ymax > 90.0:
            return 'out_of_geographic_range'
        return None

    in_geographic = (-180.0 <= xmin <= 180.0 and -180.0 <= xmax <= 180.0 and
                     -90.0 <= ymin <= 90.0 and -90.0 <= ymax <= 90.0)
    span = max(xmax - xmin, ymax - ymin)
    if in_geographic and 0.0 < span < DEGREES_SUSPECT_SPAN:
        return 'degrees_in_projected'

    return None


def _run_processing_alg(alg_id, params):
    """Executa um algoritmo do Processing do QGIS (`qgis.processing.run`).

    Isolado em função própria só para poder ser substituído por um dublê nos
    testes, sem exigir o framework de Processing completo do QGIS.
    """
    from qgis import processing
    return processing.run(alg_id, params)


def reproject_layer(layer, target_crs):
    """Reprojeta uma camada vetorial para o CRS de destino via Processing (D2, D3).

    Args:
        layer: Camada vetorial de entrada (QgsVectorLayer ou compatível).
        target_crs: CRS de destino (QgsCoordinateReferenceSystem ou str authid).

    Returns:
        QgsVectorLayer: Camada reprojetada.
    """
    return _run_processing_alg('native:reprojectlayer', {
        'INPUT': layer,
        'TARGET_CRS': target_crs,
        'OUTPUT': 'TEMPORARY_OUTPUT',
    })['OUTPUT']


def clip_and_clean(road_layer, bbox, buffer_m=0.0, snap_tol_m=0.01):
    """Recorta a malha rodoviária pela área de estudo e uniformiza a geometria (D4).

    Aplica, nesta ordem: (1) recorte pelo `bbox` expandido por `buffer_m`
    (`native:extractbyextent`) — evita carregar a malha inteira da base
    oficial no grafo; (2) `native:snapgeometries`, unindo extremidades a até
    `snap_tol_m` de distância para que links vizinhos compartilhem nó; (3)
    `native:multiparttosingleparts`, para que cada feição vire um único
    segmento simples antes de virar arcos (D5).

    Args:
        road_layer: QgsVectorLayer com a malha rodoviária bruta (D6). Deve estar
            em CRS projetado (métrico).
        bbox (tuple): (xmin, ymin, xmax, ymax) da área de estudo, no CRS
            (métrico) de `road_layer`.
        buffer_m (float): expansão do bbox antes do recorte, em metros.
        snap_tol_m (float): tolerância de snap de vértices, em metros.

    Returns:
        QgsVectorLayer: malha recortada, com vértices ajustados e sem multipartes.

    Raises:
        ValueError: se `road_layer` possuir CRS geográfico (D2, D3).
        RuntimeError: se o Processing do QGIS não estiver disponível.
    """
    if hasattr(road_layer, 'crs'):
        crs = road_layer.crs() if callable(road_layer.crs) else road_layer.crs
        if crs is not None and hasattr(crs, 'isGeographic'):
            is_geo = crs.isGeographic() if callable(crs.isGeographic) else crs.isGeographic
            if is_geo:
                raise ValueError(
                    "A camada de rodovias possui CRS geográfico. "
                    "Reprojete para um CRS projetado (métrico) antes de chamar clip_and_clean."
                )

    try:
        from qgis.core import QgsRectangle
    except ImportError:
        raise RuntimeError(
            "Processing do QGIS não está disponível para recortar a malha rodoviária."
        )

    xmin, ymin, xmax, ymax = bbox
    extent = QgsRectangle(
        xmin - buffer_m, ymin - buffer_m, xmax + buffer_m, ymax + buffer_m
    )

    clipped = _run_processing_alg('native:extractbyextent', {
        'INPUT': road_layer,
        'EXTENT': extent,
        'CLIP': True,
        'OUTPUT': 'TEMPORARY_OUTPUT',
    })['OUTPUT']

    snapped = _run_processing_alg('native:snapgeometries', {
        'INPUT': clipped,
        'REFERENCE_LAYER': clipped,
        'TOLERANCE': snap_tol_m,
        'BEHAVIOR': 0,
        'OUTPUT': 'TEMPORARY_OUTPUT',
    })['OUTPUT']

    single = _run_processing_alg('native:multiparttosingleparts', {
        'INPUT': snapped,
        'OUTPUT': 'TEMPORARY_OUTPUT',
    })['OUTPUT']

    return single


def _dist(a, b):
    """Distância euclidiana entre dois pontos (x, y)."""
    return math.hypot(a[0] - b[0], a[1] - b[1])


def _geom_raw_bbox(geom):
    """Calcula ``(xmin, ymin, xmax, ymax)`` diretamente da geometria do arco.

    Usada para indexar links na grade espacial de :func:`anchor_centroids` sem
    precisar arredondar todos os vértices da malha antecipadamente.
    """
    n = len(geom)
    if n == 0:
        return None
    p0 = geom[0]
    if isinstance(p0, (tuple, list)):
        if n == 2:
            p1 = geom[1]
            x0, y0 = float(p0[0]), float(p0[1])
            x1, y1 = float(p1[0]), float(p1[1])
            return (
                x0 if x0 <= x1 else x1,
                y0 if y0 <= y1 else y1,
                x1 if x0 <= x1 else x0,
                y1 if y0 <= y1 else y0,
            )
        xmin = xmax = float(p0[0])
        ymin = ymax = float(p0[1])
        for p in geom[1:]:
            x, y = float(p[0]), float(p[1])
            if x < xmin:
                xmin = x
            elif x > xmax:
                xmax = x
            if y < ymin:
                ymin = y
            elif y > ymax:
                ymax = y
        return (xmin, ymin, xmax, ymax)
    pts = [node_key(pt, precision=6) for pt in geom]
    xmin = xmax = pts[0][0]
    ymin = ymax = pts[0][1]
    for x, y in pts[1:]:
        if x < xmin:
            xmin = x
        elif x > xmax:
            xmax = x
        if y < ymin:
            ymin = y
        elif y > ymax:
            ymax = y
    return (xmin, ymin, xmax, ymax)


def _point_rect_distance(pt, bbox):
    """Distância mínima entre um ponto (x, y) e um retângulo (xmin, ymin, xmax, ymax)."""
    xmin, ymin, xmax, ymax = bbox
    dx = max(xmin - pt[0], 0.0, pt[0] - xmax)
    dy = max(ymin - pt[1], 0.0, pt[1] - ymax)
    return math.hypot(dx, dy)


def _project_point_on_polyline(pt, points):
    """Projeção ortogonal de um ponto sobre o segmento mais próximo da polyline.

    Args:
        pt (tuple): Ponto (x, y).
        points (list): Vértices (x, y) da polyline.

    Returns:
        tuple | None: (distancia, s ao longo da polyline, ponto_projetado), ou
        None se a polyline não tiver segmento de comprimento > 0.
    """
    best = None
    s_accum = 0.0
    for (x1, y1), (x2, y2) in zip(points[:-1], points[1:]):
        seg_dx = x2 - x1
        seg_dy = y2 - y1
        seg_len = math.hypot(seg_dx, seg_dy)
        if seg_len <= 0.0:
            continue
        t = ((pt[0] - x1) * seg_dx + (pt[1] - y1) * seg_dy) / (seg_len * seg_len)
        t = max(0.0, min(1.0, t))
        qx = x1 + t * seg_dx
        qy = y1 + t * seg_dy
        d = math.hypot(pt[0] - qx, pt[1] - qy)
        if best is None or d < best[0]:
            best = (d, s_accum + t * seg_len, (qx, qy))
        s_accum += seg_len
    return best


def _split_polyline(points, splits):
    """Divide a polyline nos pontos de corte ``(s, nó)``, já ordenados por ``s``.

    O nó de corte entra como vértice de ponta dos dois pedaços vizinhos, para
    que as geometrias dos pedaços compartilhem o nó de âncora.

    Args:
        points (list): Vértices (x, y) da polyline.
        splits (list): Pares (s, nó) em ordem crescente de s.

    Returns:
        list: Polylines dos pedaços, do começo ao fim.
    """
    pieces = []
    current = [points[0]]
    s_accum = 0.0
    next_split = 0
    for (x1, y1), (x2, y2) in zip(points[:-1], points[1:]):
        seg_len = math.hypot(x2 - x1, y2 - y1)
        while (next_split < len(splits)
               and splits[next_split][0] <= s_accum + seg_len + 1e-9):
            _s_target, node = splits[next_split]
            if _dist(node, current[-1]) > 1e-9:
                current.append(node)
            if len(current) >= 2:
                pieces.append(current)
            current = [node]
            next_split += 1
        if _dist((x2, y2), current[-1]) > 1e-9:
            current.append((x2, y2))
        s_accum += seg_len
    if len(current) >= 2:
        pieces.append(current)
    if not pieces:
        pieces.append(list(points))
    return pieces


def _build_piece_arcs(link_id, entry, splits, precision):
    """Constrói os pares de arcos dos pedaços de um link dividido (D1).

    Cada pedaço ``k`` (na ordem do sentido direto) vira par fw/bw com
    ``arc_id=(link_id, sentido, k)``, mesmo ``link_id``, capacidade/escopo/
    parâmetros do arco original e ``t0`` proporcional ao comprimento do pedaço.

    Args:
        link_id (any): Identificador do link dividido.
        entry (dict): Entrada do link em `anchor_centroids` ('fw'/'bw'/'points'/'length').
        splits (list): Pares (s, nó) de corte, em ordem crescente de s.
        precision (int): Casas decimais do snap de nós.

    Returns:
        list: Arcos dos pedaços (fw_k, bw_k, fw_{k+1}, ...).
    """
    pieces = _split_polyline(entry['points'], splits)
    total = entry.get('length')
    if total is None:
        total = calculate_length_m(entry['points'])
        entry['length'] = total
    arcs_out = []
    for k, piece in enumerate(pieces):
        length = calculate_length_m(piece)
        frac = (length / total) if total > 0.0 else 0.0
        for direction in ('fw', 'bw'):
            orig = entry[direction]
            if orig is None:
                continue
            pts = piece if direction == 'fw' else list(reversed(piece))
            arcs_out.append(Arc(
                arc_id=(link_id, direction, k),
                link_id=link_id,
                from_node=node_key(pts[0], precision),
                to_node=node_key(pts[-1], precision),
                length=length,
                t0=orig.t0 * frac,
                capacity=orig.capacity,
                scope=orig.scope,
                params=orig.params,
                sources=orig.sources,
                geometry=pts,
                forward=(direction == 'fw'),
            ))
    return arcs_out


def _normaliza_classes_proibidas(classes_proibidas):
    """Normaliza ``classes_proibidas`` para um conjunto de nomes em minúsculas."""
    if not classes_proibidas:
        return frozenset()
    if isinstance(classes_proibidas, str):
        classes_proibidas = (classes_proibidas,)
    proibidas = set()
    for item in classes_proibidas:
        if item is None:
            continue
        nome = str(item).strip().lower()
        if nome:
            proibidas.add(nome)
    return frozenset(proibidas)


def _link_classe_proibida(arc, proibidas):
    """True se a ``classe_funcional`` normalizada do arco estiver em ``proibidas``.

    Links ``*_link`` são proibidos tanto pelo nome exato informado quanto pela
    classe base (sem o sufixo ``_link``).
    """
    if not proibidas:
        return False
    params = getattr(arc, 'params', None) or {}
    raw = params.get('classe_funcional')
    if raw is None:
        return False
    classe = str(raw).strip().lower()
    if not classe:
        return False
    if classe in proibidas:
        return True
    if classe.endswith('_link') and classe[:-5] in proibidas:
        return True
    return False


def _normalizar_pares_od(od_pairs):
    """Normaliza pares OD em triplas ``(origem, destino, fluxo)`` (mesmos
    formatos de ``assignment.aon_load``: lista de ``(o, d, fluxo)`` ou
    ``((o, d), fluxo)`` e dict ``{(o, d): fluxo}``)."""
    normalizados = []
    if not od_pairs:
        return normalizados
    if isinstance(od_pairs, dict):
        for key, val in od_pairs.items():
            if isinstance(key, (tuple, list)) and len(key) >= 2:
                normalizados.append((key[0], key[1], float(val)))
        return normalizados
    for item in od_pairs:
        if isinstance(item, (tuple, list)):
            if len(item) == 3:
                normalizados.append((item[0], item[1], float(item[2])))
            elif len(item) == 2:
                if isinstance(item[0], (tuple, list)) and len(item[0]) >= 2:
                    normalizados.append((item[0][0], item[0][1], float(item[1])))
                else:
                    normalizados.append((item[0], item[1], 1.0))
    return normalizados


def expandir_od_conectores(od_pairs, conectores_por_zona):
    """Expande a demanda pelas sub-zonas dos conectores de cada zona (decisão 6).

    Cada par ``(origem, destino, fluxo)`` cuja origem/destino é chave de
    ``conectores_por_zona`` vira ``n_o × n_d`` pares de sub-zonas com
    ``fluxo / (n_o × n_d)`` cada — a demanda se divide igualmente entre os
    conectores da zona. Valores fora do mapa (ou mapa vazio) passam
    inalterados; pares cuja origem e destino pertencem à mesma zona caem fora
    (diagonal: com um único conector, ``assignment.aon_load`` já os ignora).

    Args:
        od_pairs (iterable | dict): Demanda nos formatos de
            ``assignment.aon_load``.
        conectores_por_zona (dict): ``{zona: [sub-zonas]}`` — o mapa
            ``report['conectores_por_zona']`` de :func:`anchor_centroids`
            (ou o mesmo mapa re-rotulado pelas chaves que o chamador usar nos
            pares, ex.: o nó primário da zona).

    Returns:
        list[tuple]: Triplas ``(sub_origem, sub_destino, fluxo)`` com a
        demanda dividida igualmente entre os conectores.
    """
    mapa = conectores_por_zona or {}
    saida = []
    for o, d, fluxo in _normalizar_pares_od(od_pairs):
        if o == d and o in mapa:
            continue
        subs_o = mapa.get(o)
        subs_d = mapa.get(d)
        if subs_o is None:
            subs_o = [o]
        if subs_d is None:
            subs_d = [d]
        parte = float(fluxo) / (len(subs_o) * len(subs_d))
        for sub_o in subs_o:
            for sub_d in subs_d:
                saida.append((sub_o, sub_d, parte))
    return saida


def agregar_por_zona(linhas, conectores_por_zona, media=False, pesos=None):
    """Reagrega por zona as linhas geradas nas sub-zonas dos conectores (decisão 6).

    Args:
        linhas (iterable[tuple]): Linhas ``(origem, destino, *valores)`` cujas
            origens/destinos são sub-zonas (valores fora do mapa passam como
            rótulo inalterado).
        conectores_por_zona (dict): ``{zona: [sub-zonas]}`` — o mapa
            ``report['conectores_por_zona']`` de :func:`anchor_centroids` (ou
            o mesmo mapa re-rotulado pelas chaves de zona do chamador).
        media (bool): ``False`` (padrão) soma os valores por zona — select-link;
            ``True`` faz a média ponderada por coluna — skims — ignorando
            valores ``None`` (inalcançáveis) e descartando a diagonal por zona.
        pesos (dict | None): ``{(origem, destino): peso}`` por sub-par para a
            média ponderada; ausente/``None`` usa pesos iguais.

    Returns:
        list[tuple]: Linhas ``(zona_origem, zona_destino, *valores)`` na ordem
        de primeira aparição do par de zonas; em modo soma os valores são
        somas, em modo média são médias ponderadas (``None`` quando nenhuma
        linha do grupo tem valor válido na coluna).
    """
    reverso = {}
    for zona, subs in (conectores_por_zona or {}).items():
        for sub in subs:
            reverso[sub] = zona

    grupos = {}
    ordem = []
    for linha in linhas or []:
        o, d = linha[0], linha[1]
        zona_o = reverso.get(o, o)
        zona_d = reverso.get(d, d)
        if media and zona_o == zona_d:
            continue
        chave = (zona_o, zona_d)
        if chave not in grupos:
            grupos[chave] = []
            ordem.append(chave)
        grupos[chave].append(linha)

    mapa_pesos = pesos or {}
    saida = []
    for chave in ordem:
        linhas_z = grupos[chave]
        n_col = max(len(linha) - 2 for linha in linhas_z)
        valores = []
        for j in range(n_col):
            if media:
                soma_pesos = 0.0
                soma_pond = 0.0
                for linha in linhas_z:
                    val = linha[2 + j] if len(linha) > 2 + j else None
                    if val is None:
                        continue
                    peso = float(mapa_pesos.get((linha[0], linha[1]), 1.0))
                    soma_pesos += peso
                    soma_pond += peso * float(val)
                valores.append(
                    (soma_pond / soma_pesos) if soma_pesos > 0.0 else None)
            else:
                soma = 0.0
                for linha in linhas_z:
                    val = linha[2 + j] if len(linha) > 2 + j else None
                    if val is None:
                        continue
                    soma += float(val)
                valores.append(soma)
        saida.append((chave[0], chave[1]) + tuple(valores))
    return saida


def anchor_centroids(
    arcs,
    centroids,
    max_dist_m,
    precision=3,
    connector_ffs_kmh=CONNECTOR_FFS_KMH,
    connector_capacity_vph=CONNECTOR_CAPACITY_VPH,
    classes_proibidas=(),
    n_conectores=1,
):
    """Ancora cada centróide no ponto mais próximo do link mais próximo (D1, D2).

    Substitui `connect_centroids`: em vez de ligar o centróide ao **nó**
    existente mais próximo (que, em trecho com nós próximos, o prende à via
    errada e desenha uma ligação que não existe), projeta-o ortogonalmente
    sobre a polyline do link mais próximo e, quando o pé da projeção cai no
    meio do link, **divide o link nesse ponto** — a âncora vira um nó real do
    grafo, as duas metades roteiam por ela e o conector passa a carregar as
    viagens da zona. Cada zona ancorada ganha um par de conectores (ida e
    volta) entre o nó virtual `(CONNECTOR_LINK_ID, zone_id)` e o nó de âncora:
    o Dijkstra parte do nó virtual pelo conector (D2) e dois centróides na
    mesma âncora deixam de ser par ``o == d`` ignorado em silêncio.

    Com ``n_conectores > 1`` (decisão 6), cada zona ancora em até
    ``n_conectores`` pontos distintos (os melhores candidatos em distância,
    deduplicados por ponto de projeção): cada conector ``i`` ganha a sub-zona
    ``(CONNECTOR_LINK_ID, zone_id, i)`` como nó virtual, a demanda da zona se
    divide igualmente entre eles (ver :func:`expandir_od_conectores`) e o mapa
    ``report['conectores_por_zona']`` relaciona ``{zone_id: [sub-zonas]}``.
    Com ``n_conectores = 1`` o contrato é o atual: nó virtual
    ``(CONNECTOR_LINK_ID, zone_id)`` e ``conectores_por_zona`` com uma
    sub-zona por zona.

    Casos extremos, sempre reportados em ``report`` (nunca exceção):

    - sem link candidato elegível ou distância maior que ``max_dist_m``:
      ``report['unconnected']`` com a menor distância encontrada (ou ``None``);
    - link mais próximo ambíguo (outro link quase equidistante cuja projeção
      fica longe da primeira): ancora no nó existente mais próximo e registra
      ``report['fallback']`` — projeções que coincidem (junção) não são ambíguas;
    - pé da projeção a ``<= ANCHOR_END_TOL_M`` de uma ponta do link: ancora no
      nó da ponta, sem dividir;
    - vários centróides no mesmo link: divide de uma vez em todos os pontos,
      ordenados ao longo do link (pontos a ``<= ANCHOR_END_TOL_M`` um do outro
      se fundem num único nó);
    - conector mais longo que ``CONNECTOR_WARN_M``: ``report['far']``;
    - zonas que compartilham nó de âncora ou pontos distintos do mesmo link:
      ``report['shared_node']`` / ``report['shared_link']``.

    Args:
        arcs (list): Arcos já construídos (ex.: `build_network`), dois por link
            (direto/reverso). Arcos virtuais (``scope`` em ``VIRTUAL_SCOPES``:
            conectores e movimentos) são ignorados.
        centroids (list): Lista de centróides — tuplas/listas (x, y) ou
            objetos com métodos/atributos ``x``/``y``. O índice na lista é o id
            da zona (mesma convenção de ``od_pairs`` em `assignment.assign`).
        max_dist_m (float): Distância máxima, em metros, do centróide à malha
            (link ou, no fallback, nó).
        precision (int): Casas decimais do snap de nós.
        connector_ffs_kmh (float): Velocidade de fluxo livre dos conectores,
            em km/h (padrão `CONNECTOR_FFS_KMH`). Deve ser > 0.
        connector_capacity_vph (float): Capacidade dos conectores por sentido,
            em veíc/h (padrão `CONNECTOR_CAPACITY_VPH`). Deve ser > 0.
        classes_proibidas (iterable): Classes funcionais (``classe_funcional``
            normalizada em minúsculas) que não podem receber âncora de
            centróide (ex.: ``{'motorway', 'motorway_link'}`). Links
            ``*_link`` são proibidos tanto pelo nome exato informado quanto
            pela classe base. Links proibidos permanecem intactos em
            ``net_arcs``.
        n_conectores (int): Número de conectores por zona (decisão 6; padrão
            1). Com ``k > 1`` a zona ancora em até ``k`` pontos distintos e
            cada conector ``i`` usa a sub-zona ``(CONNECTOR_LINK_ID, z, i)``;
            zonas com menos candidatos distintos que ``k`` recebem menos
            conectores.

    Returns:
        tuple: (net_arcs, connector_arcs, zone_node, report)
            net_arcs (list): A malha de entrada com os links divididos
                substituídos pelos pares de arcos de cada pedaço
                (``arc_id=(link_id, sentido, k)``), na ordem original; link
                sem centróide sai como o mesmo objeto `Arc`.
            connector_arcs (list): Arcos conectores (ida e volta) por zona
                ancorada, com `link_id=CONNECTOR_LINK_ID`, `t0` calculado com
                `connector_ffs_kmh` e `capacity=connector_capacity_vph` —
                um par por conector quando ``n_conectores > 1``.
            zone_node (dict): {zone_id: (CONNECTOR_LINK_ID, zone_id)} — o nó
                virtual de onde o roteamento parte e chega (D2); com
                ``n_conectores > 1``, a primeira sub-zona
                ``(CONNECTOR_LINK_ID, zone_id, 0)``.
            report (dict): Diagnóstico da ancoragem, por índice de zona:
                ``'unconnected': [(i, dist_ou_None)]``,
                ``'fallback': [i]``, ``'far': [(i, d)]``,
                ``'shared_node': [[i, j, ...]]``,
                ``'shared_link': {link_id: [i, j, ...]}``,
                ``'anchors': {i: (x, y)}`` (o primeiro conector quando
                ``n_conectores > 1``) e ``'conectores_por_zona':
                {i: [sub-zonas]}`` (uma lista de uma sub-zona quando
                ``n_conectores = 1``).

    Raises:
        ValueError: Se ``connector_ffs_kmh <= 0``,
            ``connector_capacity_vph <= 0`` ou ``n_conectores < 1``.
    """
    if connector_ffs_kmh <= 0:
        raise ValueError(
            f"connector_ffs_kmh deve ser > 0 (recebido: {connector_ffs_kmh})."
        )
    if connector_capacity_vph <= 0:
        raise ValueError(
            f"connector_capacity_vph deve ser > 0 (recebido: {connector_capacity_vph})."
        )
    try:
        n_conectores_val = int(n_conectores)
    except (TypeError, ValueError):
        raise ValueError(
            f"n_conectores deve ser um inteiro >= 1 (recebido: {n_conectores!r})."
        )
    if n_conectores_val != n_conectores or n_conectores_val < 1:
        raise ValueError(
            f"n_conectores deve ser um inteiro >= 1 (recebido: {n_conectores!r})."
        )
    n_conectores = n_conectores_val
    proibidas = _normaliza_classes_proibidas(classes_proibidas)

    # 1. Agrupa os arcos de malha por link (par fw/bw); arcos virtuais não entram.
    links = {}
    for arc in arcs:
        if getattr(arc, 'scope', None) in VIRTUAL_SCOPES:
            continue
        entry = links.setdefault(arc.link_id, {'fw': None, 'bw': None})
        if arc.forward:
            if entry['fw'] is None:
                entry['fw'] = arc
        elif entry['bw'] is None:
            entry['bw'] = arc

    # Pré-cálculo de elegibilidade e índice em grade espacial por link (passo 10):
    # evita varredura linear sobre toda a malha a cada centróide (O(L) -> O(1)
    # em células 3x3 de lado >= max_dist_m + folga de arredondamento). A geometria
    # arredondada (points/bbox) é materializada sob demanda apenas nos candidatos
    # da vizinhança.
    pad = (10.0 ** (-precision)) if precision >= 0 else 1.0
    use_grid = math.isfinite(max_dist_m) and max_dist_m >= 0.0
    if use_grid:
        search_r = max_dist_m + pad + 1e-6
        cell = search_r if search_r > 0.0 else 1.0
        inv_cell = 1.0 / cell
        grid = {}
        overflow_links = []
        max_cells_per_link = 64
    else:
        inv_cell = 0.0
        grid = None
        overflow_links = []
        max_cells_per_link = 0

    for link_id, entry in links.items():
        ref = entry['fw'] if entry['fw'] is not None else entry['bw']
        elegivel = not _link_classe_proibida(ref, proibidas)
        entry['elegivel'] = elegivel
        if not elegivel:
            continue
        if not use_grid:
            overflow_links.append(link_id)
            continue
        raw_bbox = _geom_raw_bbox(ref.geometry)
        if raw_bbox is None:
            continue
        xmin, ymin, xmax, ymax = raw_bbox
        gx0 = math.floor(xmin * inv_cell)
        gx1 = math.floor(xmax * inv_cell)
        gy0 = math.floor(ymin * inv_cell)
        gy1 = math.floor(ymax * inv_cell)
        if (gx1 - gx0 + 1) * (gy1 - gy0 + 1) > max_cells_per_link:
            overflow_links.append(link_id)
        else:
            for gx in range(gx0, gx1 + 1):
                for gy in range(gy0, gy1 + 1):
                    bucket = grid.get((gx, gy))
                    if bucket is None:
                        grid[(gx, gy)] = [link_id]
                    else:
                        bucket.append(link_id)

    def _ensure_link_geom(entry):
        """Materializa e armazena em cache (points, bbox) arredondados do link."""
        pts = entry.get('points')
        if pts is not None:
            return pts, entry['bbox']
        ref = entry['fw'] if entry['fw'] is not None else entry['bw']
        pts = [node_key(pt, precision) for pt in ref.geometry]
        if len(pts) == 2:
            x0, y0 = pts[0]
            x1, y1 = pts[1]
            bbox = (
                x0 if x0 <= x1 else x1,
                y0 if y0 <= y1 else y1,
                x1 if x0 <= x1 else x0,
                y1 if y0 <= y1 else y0,
            )
        else:
            xmin = xmax = pts[0][0]
            ymin = ymax = pts[0][1]
            for x, y in pts[1:]:
                if x < xmin:
                    xmin = x
                elif x > xmax:
                    xmax = x
                if y < ymin:
                    ymin = y
                elif y > ymax:
                    ymax = y
            bbox = (xmin, ymin, xmax, ymax)
        entry['points'] = pts
        entry['bbox'] = bbox
        return pts, bbox

    # Nós existentes de links elegíveis (para o fallback ambíguo), montados sob demanda.
    nodes = None

    report = {
        'unconnected': [], 'fallback': [], 'far': [],
        'shared_node': [], 'shared_link': {}, 'anchors': {},
        'conectores_por_zona': {},
    }
    connector_arcs = []
    zone_node = {}
    # zone_id -> [{'kind': 'split'|'node', 'link_id', 'node', 'd', 's'}, ...]
    # (uma entrada por conector; uma única entrada quando n_conectores = 1)
    anchored = {}

    def _info_ancora(link_id, s, q, d):
        """Classifica uma âncora: nó da ponta ou ponto de divisão do link (D1)."""
        pts = links[link_id]['points']
        if _dist(q, pts[0]) <= ANCHOR_END_TOL_M:
            return {
                'kind': 'node', 'link_id': link_id,
                'node': pts[0], 'd': d, 's': s,
            }
        if _dist(q, pts[-1]) <= ANCHOR_END_TOL_M:
            return {
                'kind': 'node', 'link_id': link_id,
                'node': pts[-1], 'd': d, 's': s,
            }
        return {
            'kind': 'split', 'link_id': link_id,
            'node': node_key(q, precision), 'd': d, 's': s,
        }

    for zone_id, centroid in enumerate(centroids):
        cx, cy = node_key(centroid, precision=6)

        # 2. Consulta à grade espacial (vizinhança 3x3 + links extensos),
        # pré-filtro por bbox exato (<= max_dist_m) e projeção ortogonal.
        candidates = []   # (d, link_id, s, q)
        if use_grid:
            gx = math.floor(cx * inv_cell)
            gy = math.floor(cy * inv_cell)
            checked = set()
            near_ids = []
            for dx in (-1, 0, 1):
                cgx = gx + dx
                for dy in (-1, 0, 1):
                    bucket = grid.get((cgx, gy + dy))
                    if bucket:
                        for lid in bucket:
                            if lid not in checked:
                                checked.add(lid)
                                near_ids.append(lid)
            if overflow_links:
                for lid in overflow_links:
                    if lid not in checked:
                        checked.add(lid)
                        near_ids.append(lid)
        else:
            near_ids = overflow_links

        for link_id in near_ids:
            entry = links[link_id]
            pts, bbox = _ensure_link_geom(entry)
            bbox_d = _point_rect_distance((cx, cy), bbox)
            if bbox_d > max_dist_m:
                continue
            proj = _project_point_on_polyline((cx, cy), pts)
            if proj is None:
                continue
            d, s, q = proj
            candidates.append((d, link_id, s, q))

        # 3. Fora da rede: sem candidato ou nada dentro do teto.
        if not candidates:
            min_seen = None
            for entry in links.values():
                if not entry['elegivel']:
                    continue
                _pts, bbox = _ensure_link_geom(entry)
                bbox_d = _point_rect_distance((cx, cy), bbox)
                if min_seen is None or bbox_d < min_seen:
                    min_seen = bbox_d
            report['unconnected'].append((zone_id, min_seen))
            continue
        candidates.sort(key=lambda c: (c[0], str(c[1])))
        best_d = candidates[0][0]
        if best_d > max_dist_m:
            report['unconnected'].append((zone_id, best_d))
            continue

        if n_conectores > 1:
            # Decisão 6: até n_conectores âncoras distintas — os melhores
            # candidatos em distância, sem repetir ponto de projeção. Links
            # quase equidistantes com projeções distantes (o caso "ambíguo"
            # de k = 1) viram conectores diferentes, não fallback.
            escolhidos = []
            for d, link_id, s, q in candidates:
                if len(escolhidos) >= n_conectores:
                    break
                if d > max_dist_m:
                    break
                if any(_dist(q, prev[3]) <= ANCHOR_END_TOL_M
                       for prev in escolhidos):
                    continue
                escolhidos.append((d, link_id, s, q))
            if not escolhidos:
                report['unconnected'].append((zone_id, best_d))
                continue
            anchored[zone_id] = [
                _info_ancora(link_id, s, q, d)
                for d, link_id, s, q in escolhidos
            ]
            continue

        # 4. Ambiguidade: outro link quase equidistante cuja projeção não
        # coincide com a do melhor (projeções iguais = junção, não ambíguo).
        best_link, best_s, best_q = candidates[0][1], candidates[0][2], candidates[0][3]
        ambiguous = any(
            d2 <= best_d + ANCHOR_AMBIGUITY_M
            and _dist(q2, best_q) > ANCHOR_AMBIGUITY_M
            for d2, _lid, _s2, q2 in candidates[1:]
        )
        if ambiguous:
            if nodes is None:
                nodes = []
                seen = set()
                for arc in arcs:
                    if getattr(arc, 'scope', None) in VIRTUAL_SCOPES:
                        continue
                    if not links[arc.link_id]['elegivel']:
                        continue
                    for node in (arc.from_node, arc.to_node):
                        if node not in seen:
                            seen.add(node)
                            nodes.append(node)
            nearest = min(
                nodes,
                key=lambda n: (math.hypot(n[0] - cx, n[1] - cy), n),
            )
            node_d = math.hypot(nearest[0] - cx, nearest[1] - cy)
            if node_d > max_dist_m:
                report['unconnected'].append((zone_id, node_d))
                continue
            report['fallback'].append(zone_id)
            anchored[zone_id] = [{
                'kind': 'node', 'link_id': None,
                'node': nearest, 'd': node_d, 's': None,
            }]
            continue

        # 5/6. Na ponta: ancora no nó da ponta, sem dividir. No meio: a
        # âncora é um nó novo, o link será dividido nele.
        anchored[zone_id] = [_info_ancora(best_link, best_s, best_q, best_d)]

    # 6. Divide cada link de uma vez nos pontos de âncora do meio, ordenados
    # por s; pontos a <= ANCHOR_END_TOL_M um do outro se fundem num único nó.
    split_items_by_link = {}
    for zone_id, infos in anchored.items():
        for sub_id, info in enumerate(infos):
            if info['kind'] == 'split':
                split_items_by_link.setdefault(info['link_id'], []).append(
                    (info['s'], info['node'], (zone_id, sub_id)))

    piece_arcs_by_link = {}
    for link_id, items in split_items_by_link.items():
        items.sort(key=lambda t: (t[0], t[2]))
        merged = []   # [(s, nó, [(zone_id, sub_id)])]
        for s, node, sub in items:
            if merged and s - merged[-1][0] <= ANCHOR_END_TOL_M:
                merged[-1][2].append(sub)
            else:
                merged.append((s, node, [sub]))
        for _s, node, subs in merged:
            for zone_id, sub_id in subs:
                anchored[zone_id][sub_id]['node'] = node
        piece_arcs_by_link[link_id] = _build_piece_arcs(
            link_id, links[link_id],
            [(s, node) for s, node, _zs in merged], precision)

    # 7. Monta net_arcs na ordem original: link sem centróide sai com os
    # mesmos objetos; link dividido sai com os pedaços.
    net_arcs = []
    for link_id, entry in links.items():
        if link_id in piece_arcs_by_link:
            net_arcs.extend(piece_arcs_by_link[link_id])
        else:
            if entry['fw'] is not None:
                net_arcs.append(entry['fw'])
            if entry['bw'] is not None:
                net_arcs.append(entry['bw'])

    # 8. Conectores entre o nó virtual da zona e o nó de âncora (D2); com
    # n_conectores > 1, cada âncora ganha a sub-zona (D6-8, decisão 6).
    for zone_id, centroid in enumerate(centroids):
        infos = anchored.get(zone_id)
        if not infos:
            continue
        cx, cy = node_key(centroid, precision=6)
        report['conectores_por_zona'][zone_id] = []
        for sub_id, info in enumerate(infos):
            node = info['node']
            d = info['d']
            if n_conectores > 1:
                no_virtual = (CONNECTOR_LINK_ID, zone_id, sub_id)
                conector_id = f'{CONNECTOR_LINK_ID}-{zone_id}-{sub_id}'
            else:
                no_virtual = (CONNECTOR_LINK_ID, zone_id)
                conector_id = f'{CONNECTOR_LINK_ID}-{zone_id}'
            if sub_id == 0:
                zone_node[zone_id] = no_virtual
                report['anchors'][zone_id] = node
            report['conectores_por_zona'][zone_id].append(no_virtual)
            if d > CONNECTOR_WARN_M:
                report['far'].append((zone_id, d))
            t0 = calculate_free_flow_time(d, connector_ffs_kmh)
            connector_arcs.append(Arc(
                arc_id=(conector_id, 'fw'),
                link_id=CONNECTOR_LINK_ID,
                from_node=no_virtual,
                to_node=node,
                length=d,
                t0=t0,
                capacity=connector_capacity_vph,
                scope=CONNECTOR_LINK_ID,
                params={},
                sources={},
                geometry=[(cx, cy), node],
                forward=True,
            ))
            connector_arcs.append(Arc(
                arc_id=(conector_id, 'bw'),
                link_id=CONNECTOR_LINK_ID,
                from_node=node,
                to_node=no_virtual,
                length=d,
                t0=t0,
                capacity=connector_capacity_vph,
                scope=CONNECTOR_LINK_ID,
                params={},
                sources={},
                geometry=[node, (cx, cy)],
                forward=False,
            ))

    # 9. Zonas que compartilham nó de âncora ou pontos distintos do mesmo link
    # (uma zona pode aparecer em mais de um conector; cada grupo lista a zona
    # uma única vez).
    by_node = {}
    by_link = {}
    for zone_id, infos in anchored.items():
        for info in infos:
            by_node.setdefault(info['node'], []).append(zone_id)
            if info['link_id'] is not None:
                by_link.setdefault(info['link_id'], {}).setdefault(
                    info['node'], []).append(zone_id)
    report['shared_node'] = sorted(
        (sorted(set(zs)) for zs in by_node.values() if len(set(zs)) > 1),
        key=lambda zs: zs[0],
    )
    report['shared_link'] = {
        link_id: sorted(set(z for zs in by_link[link_id].values() for z in zs))
        for link_id in by_link if len(by_link[link_id]) > 1
    }

    return net_arcs, connector_arcs, zone_node, report


__all__ = [
    'Arc',
    'CapacidadeAusenteError',
    'CONNECTOR_LINK_ID',
    'MOVIMENTO_SCOPE',
    'VIRTUAL_SCOPES',
    'node_key',
    'extract_points',
    'calculate_length_m',
    'calculate_free_flow_time',
    'build_directed_arcs',
    'build_network',
    'clip_and_clean',
    'anchor_centroids',
    'expandir_od_conectores',
    'agregar_por_zona',
    'reproject_layer',
    'DEGREES_SUSPECT_SPAN',
    'coords_crs_mismatch',
]
