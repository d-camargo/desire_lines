# coding=utf-8
"""Download e montagem da malha urbana OSM via GISBR (borda QGIS, decisão 1).

Orquestra o fluxo OSM sobre os módulos do plugin GisBR
(``gisbr.core.connectors.osm`` e ``gisbr.core.osm_topologia``) e o núcleo
puro ``traffic.osm_urbano``:

1. Resolve o bbox em graus (EPSG:4674) a partir de ``limite`` ou ``bbox``/``bbox_crs``;
2. Carrega o payload Overpass JSON do cache local por hash do bbox (TTL de 30 dias)
   ou consulta o Overpass via ``gisbr.core.connectors.osm.fetch_overpass_json``;
3. Constrói arcos topológicos com ``gisbr.core.osm_topologia.constroi_arcos``;
4. Filtra arcos veiculares e, quando ``limite`` é informado, mantém os que
   intersectam o polígono (sem recortar pontas para preservar a topologia de nós);
5. Reprojeta para o CRS métrico de ``aon.pick_metric_crs`` e executa
   ``osm_urbano.consolidar_intersecoes``;
6. Traduz os arcos com ``osm_urbano.arcos_para_feicoes`` e materializa a
   ``QgsVectorLayer`` em memória na mesma convenção de CRS e tipos de
   ``malha_gisbr.baixar_malha``.
"""

import hashlib
import json
import os
from pathlib import Path
import time

from qgis.core import (
    QgsCoordinateReferenceSystem,
    QgsCoordinateTransform,
    QgsFeature,
    QgsGeometry,
    QgsPointXY,
    QgsRectangle,
    QgsVectorLayer,
)

from . import osm_urbano
from .malha_gisbr import (
    DownloadCancelado,
    _checar_cancelamento,
    _crs,
    _geom,
    _obter_contexto,
    _progresso,
)
from .merge import converte_valor
from .outputs import _create_field
from ..aon import pick_metric_crs

OVERPASS_CACHE_TTL_DIAS = 30
OVERPASS_TIMEOUT_S = 180
CACHE_DIR_PADRAO = Path(os.path.expanduser('~/.cache/desire-lines/osm'))

_TIPO_QGIS = {'Integer': 'int', 'Integer64': 'int64', 'Real': 'double'}

ESQUEMA_OSM = {
    'link_id': 'Integer64',
    'osm_way_id': 'Integer64',
    'fonte': 'String',
    'name': 'String',
    'classe_funcional': 'String',
    'lanes': 'Integer',
    'vel_livre': 'Real',
    'mao_unica': 'Integer',
}


def _aviso(feedback, msg):
    """Envia aviso ao feedback quando disponível."""
    if feedback is None:
        return
    if hasattr(feedback, 'pushWarning'):
        feedback.pushWarning(msg)
    elif hasattr(feedback, 'pushInfo'):
        feedback.pushInfo(msg)


def _importar_gisbr_osm():
    """Importa os módulos OSM do GisBR ou levanta RuntimeError explicativo."""
    try:
        from gisbr.core.connectors import osm as gisbr_osm
        from gisbr.core import osm_topologia as gisbr_topo
    except ImportError as exc:
        raise RuntimeError(
            "Os módulos OSM do plugin GisBR (gisbr.core.connectors.osm e "
            "gisbr.core.osm_topologia) não estão disponíveis. Instale ou "
            "atualize o GisBR (https://github.com/d-camargo/gisbr) para "
            "baixar a malha urbana OSM."
        ) from exc

    faltando = []
    if not callable(getattr(gisbr_osm, 'fetch_overpass_json', None)):
        faltando.append('gisbr.core.connectors.osm.fetch_overpass_json')
    if not callable(getattr(gisbr_topo, 'constroi_arcos', None)):
        faltando.append('gisbr.core.osm_topologia.constroi_arcos')
    if faltando:
        raise RuntimeError(
            "A versão instalada do plugin GisBR não fornece as funções OSM "
            f"necessárias ({', '.join(faltando)}). Atualize o GisBR "
            "(https://github.com/d-camargo/gisbr)."
        )
    return gisbr_osm, gisbr_topo


def _resolver_area_4674(limite, bbox, bbox_crs, crs_4674, ctx):
    """Resolve ``(limite_4674, rect_4674, bbox_tupla)`` em graus (EPSG:4674)."""
    if limite is None and bbox is None:
        raise ValueError("Informe 'limite' ou 'bbox' para baixar a malha OSM.")

    limite_4674 = None
    if limite is not None:
        if limite.isNull() or limite.isEmpty():
            raise ValueError("Geometria de 'limite' inválida ou vazia.")
        limite_4674 = QgsGeometry(limite)
        if bbox is None and bbox_crs is not None:
            origem = _crs(bbox_crs)
            if origem.isValid() and origem != crs_4674:
                limite_4674.transform(QgsCoordinateTransform(origem, crs_4674, ctx))
        rect = limite_4674.boundingBox()
    else:
        rect = QgsRectangle(bbox) if isinstance(bbox, QgsRectangle) else QgsRectangle(*bbox)
        origem = _crs(bbox_crs) if bbox_crs else crs_4674
        if origem.isValid() and origem != crs_4674:
            rect = QgsCoordinateTransform(origem, crs_4674, ctx).transformBoundingBox(rect)

    if (
        rect.isNull()
        or rect.xMinimum() >= rect.xMaximum()
        or rect.yMinimum() >= rect.yMaximum()
    ):
        raise ValueError(f"Bounding box inválido para a malha OSM: {rect.toString()}")

    bbox_tupla = (
        rect.xMinimum(),
        rect.yMinimum(),
        rect.xMaximum(),
        rect.yMaximum(),
    )
    return limite_4674, rect, bbox_tupla


def _hash_bbox(bbox_4674):
    """Hash SHA-256 determinístico (16 hex) para o bbox em graus."""
    canon = ','.join(f'{float(c):.6f}' for c in bbox_4674)
    return hashlib.sha256(canon.encode('ascii')).hexdigest()[:16]


def _payload_valido(payload):
    """True quando ``payload`` é um objeto JSON Overpass com lista ``elements``."""
    return isinstance(payload, dict) and isinstance(payload.get('elements'), list)


def _ler_cache(gisbr_osm, cache_path):
    """Lê payload do cache usando ``gisbr_osm.load_overpass_cache`` ou JSON local."""
    loader = getattr(gisbr_osm, 'load_overpass_cache', None)
    if callable(loader):
        payload = loader(cache_path)
        return payload if _payload_valido(payload) else None
    try:
        dados = json.loads(Path(cache_path).read_text(encoding='utf-8'))
    except (OSError, ValueError, TypeError):
        return None
    return dados if _payload_valido(dados) else None


def _gravar_cache(gisbr_osm, payload, cache_path, feedback=None):
    """Grava payload no cache usando ``gisbr_osm.save_overpass_cache`` ou JSON local."""
    saver = getattr(gisbr_osm, 'save_overpass_cache', None)
    try:
        if callable(saver):
            saver(payload, cache_path)
        else:
            path = Path(cache_path)
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(json.dumps(payload, ensure_ascii=False), encoding='utf-8')
    except (OSError, ValueError) as exc:
        _aviso(feedback, f"Aviso: não foi possível gravar o cache OSM em {cache_path}: {exc}")


def _carregar_ou_baixar_payload(gisbr_osm, bbox_tupla, cache_dir=None, feedback=None):
    """Obtém payload Overpass JSON com cache por hash do bbox e TTL de 30 dias.

    Se existir cache expirado e a consulta ao Overpass falhar, reutiliza o cache
    expirado com aviso em vez de abortar (mesma política do GisBR).
    """
    cache_root = Path(cache_dir) if cache_dir is not None else CACHE_DIR_PADRAO
    cache_path = cache_root / f'osm_overpass_{_hash_bbox(bbox_tupla)}.json'

    payload_reserva = None
    idade_dias = 0.0
    if cache_path.exists():
        cache_lido = _ler_cache(gisbr_osm, cache_path)
        if cache_lido is not None:
            try:
                idade_dias = max(0.0, (time.time() - cache_path.stat().st_mtime) / 86400.0)
            except OSError:
                idade_dias = 0.0
            if idade_dias <= OVERPASS_CACHE_TTL_DIAS:
                _progresso(feedback, 25.0, f'OSM: cache reutilizado ({cache_path.name})')
                return cache_lido, cache_path, 'cache'
            payload_reserva = cache_lido
            _aviso(
                feedback,
                f'OSM: cache expirado ({int(idade_dias)} dias), consultando Overpass',
            )
        else:
            _aviso(
                feedback,
                f'OSM: cache inválido em {cache_path}, consultando Overpass',
            )

    _checar_cancelamento(feedback)
    _progresso(feedback, 5.0, 'Consultando Overpass (OSM)')

    overpass_err_cls = getattr(gisbr_osm, 'OverpassError', None)
    try:
        payload = gisbr_osm.fetch_overpass_json(
            bbox_tupla,
            timeout=OVERPASS_TIMEOUT_S,
            cache_path=None,
            feedback=feedback,
        )
    except DownloadCancelado:
        raise
    except Exception as exc:
        is_overpass_err = (
            isinstance(overpass_err_cls, type)
            and issubclass(overpass_err_cls, BaseException)
            and isinstance(exc, overpass_err_cls)
        )
        if payload_reserva is not None and (is_overpass_err or isinstance(exc, RuntimeError)):
            _aviso(
                feedback,
                f'OSM: falha na consulta Overpass ({exc}); usando cache expirado '
                f'de {int(idade_dias)} dias',
            )
            return payload_reserva, cache_path, 'cache_expirado'
        raise RuntimeError(f'OSM/Overpass: {exc}') from exc

    if not _payload_valido(payload):
        if payload_reserva is not None:
            _aviso(
                feedback,
                'OSM: resposta Overpass inválida; usando cache expirado',
            )
            return payload_reserva, cache_path, 'cache_expirado'
        raise RuntimeError("OSM/Overpass: resposta inválida (sem lista 'elements').")

    _gravar_cache(gisbr_osm, payload, cache_path, feedback=feedback)
    return payload, cache_path, 'overpass'


def _extrair_ways_e_nos(payload):
    """Extrai ``(ways, nodes_dict)`` no formato esperado por ``constroi_arcos``."""
    ways = []
    nodes_dict = {}
    for el in payload.get('elements') or ():
        if not isinstance(el, dict):
            continue
        tipo = el.get('type')
        if tipo == 'node':
            if 'id' in el and 'lat' in el and 'lon' in el:
                nodes_dict[el['id']] = (float(el['lon']), float(el['lat']))
        elif tipo == 'way':
            tags = el.get('tags')
            if isinstance(tags, dict) and 'highway' in tags:
                ways.append(el)
    return ways, nodes_dict


def _filtrar_por_limite(arcos, limite_4674):
    """Mantém arcos inteiros cuja geometria intersecta ``limite_4674``."""
    if limite_4674 is None:
        return list(arcos), 0

    engine = QgsGeometry.createGeometryEngine(limite_4674.constGet())
    engine.prepareGeometry()

    mantidos = []
    fora = 0
    for arco in arcos:
        pts = arco.get('coords') or ()
        if len(pts) < 2:
            fora += 1
            continue
        geom = _geom(pts)
        if geom.isNull() or geom.isEmpty() or not engine.intersects(geom.constGet()):
            fora += 1
            continue
        mantidos.append(arco)
    return mantidos, fora


def _reprojetar_arcos_e_nos(arcos, nodes_dict, para_metrico):
    """Reprojeta arcos e coordenadas dos nós referenciados para o CRS métrico."""
    pt_cache = {}

    def _reproj_pt(lon, lat):
        chave = (float(lon), float(lat))
        xy = pt_cache.get(chave)
        if xy is None:
            p = para_metrico.transform(QgsPointXY(chave[0], chave[1]))
            xy = (p.x(), p.y())
            pt_cache[chave] = xy
        return xy

    arcos_metricos = []
    coords_por_no_m = {}
    for arco in arcos:
        pts_raw = arco.get('coords') or ()
        if len(pts_raw) < 2:
            continue
        pts_m = [_reproj_pt(lon, lat) for lon, lat in pts_raw]

        novo = dict(arco)
        novo['coords'] = pts_m
        arcos_metricos.append(novo)

        nos_seq = arco.get('nodes')
        if isinstance(nos_seq, (list, tuple)) and len(nos_seq) == len(pts_m):
            for nid, xy in zip(nos_seq, pts_m):
                if nid is not None and nid not in coords_por_no_m:
                    coords_por_no_m[nid] = xy

        for chave_no, idx_pt in (('from_node', 0), ('to_node', -1)):
            nid = arco.get(chave_no)
            if nid is not None and nid not in coords_por_no_m:
                if nid in nodes_dict:
                    coords_por_no_m[nid] = _reproj_pt(*nodes_dict[nid])
                else:
                    coords_por_no_m[nid] = pts_m[idx_pt]

    return arcos_metricos, coords_por_no_m


def _converte_campo(val, tipo):
    """Converte valor Python para o tipo do campo QGIS (bool -> 0/1, None -> NULL)."""
    if val is None:
        return None
    if isinstance(val, bool):
        return 1 if val else 0
    if tipo == 'Integer64':
        try:
            return int(val)
        except (ValueError, TypeError):
            return None
    return converte_valor(val, tipo)


def baixar_malha_osm(
    limite=None,
    bbox=None,
    bbox_crs=None,
    raio_consolidacao_m=20.0,
    feedback=None,
    transform_context=None,
    cache_dir=None,
):
    """Baixa e prepara a malha urbana OSM via módulos do GisBR (decisão 1).

    Pipeline: resolve bbox em EPSG:4674 -> payload Overpass JSON com cache por
    hash do bbox (TTL 30 dias) -> ``gisbr.core.osm_topologia.constroi_arcos`` ->
    filtro dos arcos veiculares pelo polígono de ``limite`` -> reprojeção para
    ``aon.pick_metric_crs`` -> ``osm_urbano.consolidar_intersecoes`` ->
    ``osm_urbano.arcos_para_feicoes`` -> ``QgsVectorLayer`` em memória no mesmo
    CRS métrico e convenção de campos de ``malha_gisbr.baixar_malha``.

    Args:
        limite (QgsGeometry | None): Polígono de recorte em EPSG:4674 (ou em
            ``bbox_crs`` quando ``bbox`` é None).
        bbox (tuple | QgsRectangle | None): ``(xmin, ymin, xmax, ymax)`` em
            ``bbox_crs`` (padrão EPSG:4674).
        bbox_crs (QgsCoordinateReferenceSystem | str | None): CRS do ``bbox``
            (ou do ``limite`` se ``bbox`` for None); None = EPSG:4674.
        raio_consolidacao_m (float): Raio de consolidação de interseções em
            metros (padrão 20.0; 0.0 desativa).
        feedback: Objeto opcional com ``setProgress``/``pushInfo``/``pushWarning``/
            ``isCanceled``.
        transform_context (QgsCoordinateTransformContext | None): Contexto de
            transformação CRS (opcional; lê do projeto quando None).
        cache_dir (str | os.PathLike | None): Diretório de cache do payload
            Overpass (padrão ``CACHE_DIR_PADRAO``).

    Returns:
        tuple[QgsVectorLayer, dict]: ``(camada, relatorio)``.

    Raises:
        DownloadCancelado: Se o usuário cancelou via ``feedback.isCanceled()``.
        ValueError: Se nem ``limite`` nem ``bbox`` forem informados, se o bbox
            for inválido ou se ``raio_consolidacao_m`` for inválido.
        RuntimeError: Se os módulos OSM do GisBR não estiverem disponíveis ou
            se a consulta Overpass falhar sem cache aproveitável.
    """
    t_inicio = time.perf_counter()
    _checar_cancelamento(feedback)

    gisbr_osm, gisbr_topo = _importar_gisbr_osm()

    ctx = _obter_contexto(transform_context)
    crs_4674 = QgsCoordinateReferenceSystem('EPSG:4674')
    limite_4674, _rect, bbox_tupla = _resolver_area_4674(
        limite, bbox, bbox_crs, crs_4674, ctx,
    )

    crs_metrico, _ = pick_metric_crs(crs_4674, bbox_tupla)
    if crs_metrico is None:
        raise RuntimeError('Não foi possível determinar um CRS métrico para a malha OSM.')
    para_metrico = QgsCoordinateTransform(crs_4674, crs_metrico, ctx)

    # 1) Payload Overpass com cache por hash do bbox (TTL 30 dias)
    _checar_cancelamento(feedback)
    t0_dl = time.perf_counter()
    payload, cache_path, origem_cache = _carregar_ou_baixar_payload(
        gisbr_osm, bbox_tupla, cache_dir=cache_dir, feedback=feedback,
    )
    tempo_download = time.perf_counter() - t0_dl

    # 2) Topologia real de arcos via GISBR
    _checar_cancelamento(feedback)
    _progresso(feedback, 30.0, 'Construindo topologia OSM')
    t0_topo = time.perf_counter()
    ways, nodes_dict = _extrair_ways_e_nos(payload)
    arcos_todos, n_orfaos, descartados = gisbr_topo.constroi_arcos(ways, nodes_dict)
    arcos_todos = list(arcos_todos or ())
    tags_map = osm_urbano.tags_por_way(payload)
    tempo_topologia = time.perf_counter() - t0_topo

    # 3) Filtro de arcos veiculares + polígono de limite + reprojeção métrica
    _checar_cancelamento(feedback)
    _progresso(feedback, 50.0, 'Filtrando arcos veiculares')
    t0_filtro = time.perf_counter()
    arcos_veiculares = [
        a for a in arcos_todos
        if isinstance(a, dict) and a.get('veicular', True)
    ]
    nao_veiculares = len(arcos_todos) - len(arcos_veiculares)
    arcos_filtrados, fora_do_limite = _filtrar_por_limite(arcos_veiculares, limite_4674)
    arcos_metricos, coords_por_no_m = _reprojetar_arcos_e_nos(
        arcos_filtrados, nodes_dict, para_metrico,
    )
    tempo_filtro = time.perf_counter() - t0_filtro

    # 4) Consolidação de interseções complexas
    _checar_cancelamento(feedback)
    _progresso(feedback, 70.0, 'Consolidando interseções')
    t0_cons = time.perf_counter()
    arcos_consolidados, rel_consolidacao = osm_urbano.consolidar_intersecoes(
        arcos_metricos,
        coords_por_no_m,
        raio_m=raio_consolidacao_m,
    )
    tempo_consolidacao = time.perf_counter() - t0_cons

    # 5) Tradução de atributos e montagem da QgsVectorLayer em memória
    _checar_cancelamento(feedback)
    _progresso(feedback, 85.0, 'Montando camada OSM')
    t0_camada = time.perf_counter()
    sentido_fn = getattr(gisbr_topo, 'sentido', None)
    feicoes, rel_atributos = osm_urbano.arcos_para_feicoes(
        arcos_consolidados,
        tags_por_way=tags_map,
        sentido_fn=sentido_fn,
    )

    saida = QgsVectorLayer('LineString', 'malha_osm', 'memory')
    saida.setCrs(crs_metrico)
    prov = saida.dataProvider()
    prov.addAttributes([
        _create_field(nome, _TIPO_QGIS.get(tipo, 'string'))
        for nome, tipo in ESQUEMA_OSM.items()
    ])
    saida.updateFields()

    feats = []
    for item in feicoes:
        attrs = dict(item.get('attributes') or {})
        attrs['fonte'] = 'osm'
        valores_feat = [
            _converte_campo(attrs.get(nome_campo), tipo)
            for nome_campo, tipo in ESQUEMA_OSM.items()
        ]
        feat = QgsFeature(saida.fields())
        feat.setGeometry(_geom(item['geometry']))
        feat.setAttributes(valores_feat)
        feats.append(feat)
    if feats:
        prov.addFeatures(feats)
    saida.updateExtents()
    tempo_camada = time.perf_counter() - t0_camada

    _progresso(feedback, 100.0, f'Malha OSM: {len(feats)} trechos')

    tempo_total = time.perf_counter() - t_inicio
    relatorio = {
        'fonte': 'osm',
        'bbox_4674': bbox_tupla,
        'crs': crs_metrico.authid(),
        'cache': {
            'caminho': str(cache_path),
            'origem': origem_cache,
            'ttl_dias': OVERPASS_CACHE_TTL_DIAS,
        },
        'ways': len(ways),
        'nos_osm': len(nodes_dict),
        'nos_orfaos': int(n_orfaos or 0),
        'descartados': dict(descartados or {}),
        'arcos_total': len(arcos_todos),
        'arcos_nao_veiculares': nao_veiculares,
        'fora_do_limite': fora_do_limite,
        'consolidacao': {
            'raio_m': float(raio_consolidacao_m),
            'nos_antes': rel_consolidacao['nos_antes'],
            'nos_depois': rel_consolidacao['nos_depois'],
            'arcos_antes': rel_consolidacao['arcos_antes'],
            'arcos_depois': rel_consolidacao['arcos_depois'],
            'grupos': rel_consolidacao['grupos'],
        },
        'atributos': rel_atributos,
        'feicoes': len(feats),
        'tempos_s': {
            'download': tempo_download,
            'topologia': tempo_topologia,
            'filtro': tempo_filtro,
            'consolidacao': tempo_consolidacao,
            'camada': tempo_camada,
            'total': tempo_total,
        },
    }
    return saida, relatorio


__all__ = [
    'CACHE_DIR_PADRAO',
    'DownloadCancelado',
    'ESQUEMA_OSM',
    'OVERPASS_CACHE_TTL_DIAS',
    'OVERPASS_TIMEOUT_S',
    'baixar_malha_osm',
]
