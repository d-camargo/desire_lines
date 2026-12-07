# coding=utf-8
"""Leitura e conversão de restrições OpenStreetMap em regras de movimento (A10.3).

Interpreta relações ``type=restriction`` (tags ``restriction`` e
``restriction:motorcar``) a partir de arquivos OSM XML (``.osm`` / ``.xml``)
ou exportações Overpass JSON (``.json``), validando a topologia de nó único
(``from`` *way*, ``via`` *node* em extremidade de ``from`` e ``to``, ``to`` *way*),
e converte restrições em coordenadas métricas para regras compatíveis com
``movimentos.expandir``.

Módulo em Python puro, sem dependências de bibliotecas de SIG.
"""

import json
import math
import os
import xml.etree.ElementTree as ET

from . import movimentos
from .network import VIRTUAL_SCOPES

TIPOS_PROIBICAO = frozenset({
    'no_left_turn',
    'no_right_turn',
    'no_straight_on',
    'no_u_turn',
})

TIPOS_EXCLUSIVOS = frozenset({
    'only_left_turn',
    'only_right_turn',
    'only_straight_on',
    'only_u_turn',
})

TIPOS_ACEITOS = TIPOS_PROIBICAO | TIPOS_EXCLUSIVOS

TOL_VIA_PADRAO_M = 15.0
TOL_ANG_PADRAO_GRAUS = 45.0

_EPS_COORD = 1e-7
_EPS_VETOR = 1e-9
_EPS_TOL = 1e-9


def _tag_local(tag):
    """Remove prefixo de namespace XML (``{ns}nome`` -> ``nome``)."""
    if '}' in tag:
        return tag.rsplit('}', 1)[-1]
    return tag


def _coercer_int(val):
    """Converte identificador OSM para ``int`` (ou ``None`` se inválido)."""
    if val is None or isinstance(val, bool):
        return None
    try:
        return int(val)
    except (TypeError, ValueError):
        return None


def _coercer_coord(lon_raw, lat_raw):
    """Converte ``(lon, lat)`` para tupla ``(float, float)`` finita ou ``None``."""
    if lon_raw is None or lat_raw is None:
        return None
    if isinstance(lon_raw, bool) or isinstance(lat_raw, bool):
        return None
    try:
        lon = float(lon_raw)
        lat = float(lat_raw)
    except (TypeError, ValueError):
        return None
    if not (math.isfinite(lon) and math.isfinite(lat)):
        return None
    return (lon, lat)


def _extrair_geometria_overpass(raw_geom):
    """Converte lista ``[{"lat": ..., "lon": ...}, ...]`` do Overpass em ``[(lon, lat), ...]``."""
    if not isinstance(raw_geom, list) or not raw_geom:
        return None
    coords = []
    for pt in raw_geom:
        if not isinstance(pt, dict):
            return None
        coord = _coercer_coord(pt.get('lon'), pt.get('lat'))
        if coord is None:
            return None
        coords.append(coord)
    return coords


def _coords_iguais(a, b):
    """Compara dois pontos ``(lon, lat)`` dentro da tolerância ``_EPS_COORD``."""
    if a is None or b is None:
        return False
    return abs(a[0] - b[0]) <= _EPS_COORD and abs(a[1] - b[1]) <= _EPS_COORD


def _parse_xml(texto):
    """Analisa texto OSM XML em ``(nodes, ways, relations)`` normalizados."""
    try:
        root = ET.fromstring(texto)
    except ET.ParseError as exc:
        raise ValueError(f"XML OSM inválido: {exc}") from exc

    if _tag_local(root.tag).lower() != 'osm':
        raise ValueError(
            f"XML OSM inválido: elemento raiz esperado '<osm>', recebido '<{_tag_local(root.tag)}>'."
        )

    nodes = {}
    ways = {}
    relations = []

    for el in root:
        kind = _tag_local(el.tag).lower()
        if kind == 'node':
            nid = _coercer_int(el.attrib.get('id'))
            if nid is not None:
                nodes[nid] = _coercer_coord(el.attrib.get('lon'), el.attrib.get('lat'))
        elif kind == 'way':
            wid = _coercer_int(el.attrib.get('id'))
            if wid is None:
                continue
            nds = []
            for child in el:
                if _tag_local(child.tag).lower() == 'nd':
                    ref = _coercer_int(child.attrib.get('ref'))
                    if ref is not None:
                        nds.append(ref)
            ways[wid] = {'nodes': nds, 'geometry': None}
        elif kind == 'relation':
            rel_id = _coercer_int(el.attrib.get('id'))
            members = []
            tags = {}
            for child in el:
                ckind = _tag_local(child.tag).lower()
                if ckind == 'member':
                    members.append({
                        'type': str(child.attrib.get('type') or '').strip().lower(),
                        'ref': _coercer_int(child.attrib.get('ref')),
                        'role': str(child.attrib.get('role') or '').strip().lower(),
                        'coord': None,
                        'geometry': None,
                    })
                elif ckind == 'tag':
                    k = child.attrib.get('k')
                    v = child.attrib.get('v')
                    if k is not None and v is not None:
                        tags[k] = v
            relations.append({'id': rel_id, 'members': members, 'tags': tags})

    return nodes, ways, relations


def _parse_json(texto):
    """Analisa texto Overpass JSON em ``(nodes, ways, relations)`` normalizados."""
    try:
        payload = json.loads(texto)
    except json.JSONDecodeError as exc:
        raise ValueError(f"JSON Overpass inválido: {exc}") from exc

    if not isinstance(payload, dict) or not isinstance(payload.get('elements'), list):
        raise ValueError(
            "JSON Overpass inválido: esperado objeto com lista 'elements'."
        )

    nodes = {}
    ways = {}
    relations = []

    for el in payload['elements']:
        if not isinstance(el, dict):
            continue
        kind = str(el.get('type') or '').strip().lower()
        if kind == 'node':
            nid = _coercer_int(el.get('id'))
            if nid is not None:
                nodes[nid] = _coercer_coord(el.get('lon'), el.get('lat'))
        elif kind == 'way':
            wid = _coercer_int(el.get('id'))
            if wid is None:
                continue
            nds = []
            raw_nodes = el.get('nodes')
            if isinstance(raw_nodes, list):
                for raw_ref in raw_nodes:
                    ref = _coercer_int(raw_ref)
                    if ref is not None:
                        nds.append(ref)
            geom = _extrair_geometria_overpass(el.get('geometry'))
            ways[wid] = {'nodes': nds, 'geometry': geom}
        elif kind == 'relation':
            rel_id = _coercer_int(el.get('id'))
            members = []
            raw_members = el.get('members')
            if isinstance(raw_members, list):
                for m in raw_members:
                    if not isinstance(m, dict):
                        continue
                    members.append({
                        'type': str(m.get('type') or '').strip().lower(),
                        'ref': _coercer_int(m.get('ref')),
                        'role': str(m.get('role') or '').strip().lower(),
                        'coord': _coercer_coord(m.get('lon'), m.get('lat')),
                        'geometry': _extrair_geometria_overpass(m.get('geometry')),
                    })
            raw_tags = el.get('tags')
            tags = raw_tags if isinstance(raw_tags, dict) else {}
            relations.append({'id': rel_id, 'members': members, 'tags': tags})

    return nodes, ways, relations


def _orientar_way(way_info, member_geom, via_id, via_coord, nodes, chegando):
    """Verifica se ``via`` é extremidade da way e devolve suas coordenadas orientadas.

    Args:
        way_info (dict | None): Entrada ``{'nodes', 'geometry'}`` da way no índice.
        member_geom (list | None): Geometria embutida no membro (Overpass ``out geom;``).
        via_id (int): Identificador OSM do nó ``via``.
        via_coord (tuple | None): Coordenada ``(lon, lat)`` do nó ``via``.
        nodes (dict): Mapa ``node_id -> (lon, lat) | None``.
        chegando (bool): ``True`` para way ``from`` (termina em ``via``);
            ``False`` para way ``to`` (começa em ``via``).

    Returns:
        list[tuple[float, float]] | None: Lista de coordenadas orientada, ou
            ``None`` se ``via`` não estiver em uma extremidade da way.
    """
    nds = way_info.get('nodes') if way_info else None
    if nds:
        if len(nds) < 2:
            return None
        if via_id != nds[0] and via_id != nds[-1]:
            return None

        inverter = (nds[0] == via_id) if chegando else (nds[-1] == via_id)
        nds_ord = list(reversed(nds)) if inverter else list(nds)

        geom = way_info.get('geometry') or member_geom
        if geom and len(geom) == len(nds):
            return list(reversed(geom)) if inverter else list(geom)
        return [nodes[nid] for nid in nds_ord if nodes.get(nid) is not None]

    geom = (way_info.get('geometry') if way_info else None) or member_geom
    if not geom or len(geom) < 2 or via_coord is None:
        return None

    no_inicio = _coords_iguais(geom[0], via_coord)
    no_fim = _coords_iguais(geom[-1], via_coord)
    if not no_inicio and not no_fim:
        return None

    inverter = no_inicio if chegando else no_fim
    return list(reversed(geom)) if inverter else list(geom)


def _extrair_restricoes(nodes, ways, relations):
    """Valida relações ``type=restriction`` normalizadas e retorna ``(restricoes, avisos)``."""
    restricoes = []
    avisos = []

    for rel in relations:
        rel_id = rel.get('id')
        tags_norm = {
            str(k).strip().lower(): str(v).strip()
            for k, v in (rel.get('tags') or {}).items()
            if k is not None and v is not None
        }
        rel_type = tags_norm.get('type', '').lower()
        if rel_type not in ('restriction', 'restriction:motorcar'):
            continue

        raw_motorcar = tags_norm.get('restriction:motorcar', '')
        raw_geral = tags_norm.get('restriction', '')
        if raw_geral:
            tag_usada = 'restriction'
            raw_tipo = raw_geral
        elif raw_motorcar:
            tag_usada = 'restriction:motorcar'
            raw_tipo = raw_motorcar
        else:
            if any(k.startswith('restriction:') for k in tags_norm):
                continue
            avisos.append(
                f"Relação OSM {rel_id}: tag 'restriction'/'restriction:motorcar' ausente; ignorada."
            )
            continue

        if tag_usada == 'restriction' and rel_type == 'restriction':
            exc_raw = tags_norm.get('except', '')
            if exc_raw:
                exc_modos = {tok.strip().lower() for tok in exc_raw.split(';') if tok.strip()}
                if 'motorcar' in exc_modos or 'motor_vehicle' in exc_modos:
                    continue

        tipo = raw_tipo.strip().lower()
        if tipo not in TIPOS_ACEITOS:
            avisos.append(
                f"Relação OSM {rel_id}: tipo de restrição desconhecido {raw_tipo!r}; ignorada."
            )
            continue

        members = rel.get('members') or []
        from_m = [m for m in members if m.get('role') == 'from']
        via_m = [m for m in members if m.get('role') == 'via']
        to_m = [m for m in members if m.get('role') == 'to']

        if any(m.get('type') == 'way' for m in via_m):
            avisos.append(
                f"Relação OSM {rel_id}: membro 'via' é uma way "
                "(restrição multi-arco não suportada; apenas nó único); ignorada."
            )
            continue

        from_ways = [m for m in from_m if m.get('type') == 'way' and m.get('ref') is not None]
        via_nodes = [m for m in via_m if m.get('type') == 'node' and m.get('ref') is not None]
        to_ways = [m for m in to_m if m.get('type') == 'way' and m.get('ref') is not None]

        faltando = []
        if not from_ways:
            faltando.append("from (way)")
        if not via_nodes:
            faltando.append("via (node)")
        if not to_ways:
            faltando.append("to (way)")
        if faltando:
            avisos.append(
                f"Relação OSM {rel_id}: membro ausente ({', '.join(faltando)}); ignorada."
            )
            continue

        if len(from_ways) > 1 or len(via_nodes) > 1 or len(to_ways) > 1:
            avisos.append(
                f"Relação OSM {rel_id}: múltiplos membros 'from'/'via'/'to' não suportados; ignorada."
            )
            continue

        m_from = from_ways[0]
        m_via = via_nodes[0]
        m_to = to_ways[0]
        from_id = m_from['ref']
        via_id = m_via['ref']
        to_id = m_to['ref']

        from_info = ways.get(from_id)
        to_info = ways.get(to_id)
        via_presente = (via_id in nodes) or (m_via.get('coord') is not None)
        from_presente = (from_info is not None) or bool(m_from.get('geometry'))
        to_presente = (to_info is not None) or bool(m_to.get('geometry'))

        ausentes = []
        if not from_presente:
            ausentes.append(f"from way {from_id}")
        if not via_presente:
            ausentes.append(f"via node {via_id}")
        if not to_presente:
            ausentes.append(f"to way {to_id}")
        if ausentes:
            avisos.append(
                f"Relação OSM {rel_id}: membro ausente no arquivo ({', '.join(ausentes)}); ignorada."
            )
            continue

        via_coord = nodes.get(via_id) if via_id in nodes else m_via.get('coord')
        if via_coord is None and m_via.get('coord') is not None:
            via_coord = m_via['coord']

        de_coords = _orientar_way(
            from_info, m_from.get('geometry'), via_id, via_coord, nodes, chegando=True
        )
        para_coords = _orientar_way(
            to_info, m_to.get('geometry'), via_id, via_coord, nodes, chegando=False
        )

        fora = []
        if de_coords is None:
            fora.append(f"from (way {from_id})")
        if para_coords is None:
            fora.append(f"to (way {to_id})")
        if fora:
            avisos.append(
                f"Relação OSM {rel_id}: nó 'via' ({via_id}) fora da extremidade de "
                f"{', '.join(fora)}; ignorada."
            )
            continue

        restricoes.append({
            'relation_id': rel_id,
            'tipo': tipo,
            'de': from_id,
            'via': via_id,
            'para': to_id,
            'via_coord': via_coord,
            'de_coords': de_coords,
            'para_coords': para_coords,
        })

    return restricoes, avisos


def ler_arquivo(caminho):
    """Lê restrições de conversão de um arquivo OSM XML ou Overpass JSON (A10.3).

    Detecta automaticamente o formato pelo conteúdo (XML iniciado por ``<`` ou
    JSON iniciado por ``{``). Filtra relações ``type=restriction`` (ou
    ``type=restriction:motorcar``) usando a tag ``restriction``, senão
    ``restriction:motorcar``, aceitando os tipos em ``TIPOS_ACEITOS``.

    Relações inválidas ou não suportadas são ignoradas com mensagem em ``avisos``:
    - membro ``via`` do tipo ``way`` (multi-arco);
    - membro obrigatório ausente na relação ou não encontrado no arquivo;
    - nó ``via`` fora das extremidades da way ``from`` ou ``to``;
    - tipo de restrição desconhecido (ou ausente sem outra tag modal).

    Args:
        caminho (str | os.PathLike): Caminho para o arquivo ``.osm``/``.xml`` ou ``.json``.

    Returns:
        tuple[list[dict], list[str]]: ``(restricoes, avisos)``, onde cada item de
            ``restricoes`` contém ``relation_id``, ``tipo``, ``de``, ``via``,
            ``para``, ``via_coord`` ``(lon, lat)``, ``de_coords`` (orientada
            chegando em ``via``) e ``para_coords`` (orientada saindo de ``via``).

    Raises:
        FileNotFoundError: Se ``caminho`` não existir.
        ValueError: Se o arquivo estiver vazio ou não for OSM XML nem Overpass JSON válido.
    """
    path = os.fspath(caminho)
    with open(path, 'r', encoding='utf-8-sig') as fh:
        texto = fh.read()

    stripped = texto.lstrip()
    if not stripped:
        raise ValueError(f"Arquivo OSM vazio: {path}")

    primeiro = stripped[0]
    if primeiro == '<':
        nodes, ways, relations = _parse_xml(stripped)
    elif primeiro == '{':
        nodes, ways, relations = _parse_json(stripped)
    else:
        raise ValueError(
            f"Formato não reconhecido em {path}: esperado OSM XML ('<osm>') ou Overpass JSON ('{{...}}')."
        )

    return _extrair_restricoes(nodes, ways, relations)


def _coercer_xy(pt):
    """Converte ponto ``(x, y)`` para tupla ``(float, float)`` finita ou ``None``."""
    if not isinstance(pt, (tuple, list)) or len(pt) < 2:
        return None
    return _coercer_coord(pt[0], pt[1])


def _vetor_coords(coords, chegando):
    """Vetor tangente de chegada (``chegando=True``) ou saída (``False``) no extremo ``via``."""
    if not isinstance(coords, (list, tuple)) or len(coords) < 2:
        return None
    if chegando:
        p_end = _coercer_xy(coords[-1])
        if p_end is None:
            return None
        for raw_prev in reversed(coords[:-1]):
            p_prev = _coercer_xy(raw_prev)
            if p_prev is None:
                continue
            dx = p_end[0] - p_prev[0]
            dy = p_end[1] - p_prev[1]
            if math.hypot(dx, dy) > _EPS_VETOR:
                return dx, dy
        return None

    p_start = _coercer_xy(coords[0])
    if p_start is None:
        return None
    for raw_next in coords[1:]:
        p_next = _coercer_xy(raw_next)
        if p_next is None:
            continue
        dx = p_next[0] - p_start[0]
        dy = p_next[1] - p_start[1]
        if math.hypot(dx, dy) > _EPS_VETOR:
            return dx, dy
    return None


def _angulo_vetores_graus(v1, v2):
    """Ângulo absoluto em graus ``[0, 180]`` entre dois vetores 2D não nulos."""
    dx1, dy1 = v1
    dx2, dy2 = v2
    dot = dx1 * dx2 + dy1 * dy2
    cross = dx1 * dy2 - dy1 * dx2
    return abs(math.degrees(math.atan2(cross, dot)))


def _melhor_no_via(via_xy, grid, cell_size, tol_m):
    """Encontra o nó da malha mais próximo de ``via_xy`` dentro de ``tol_m``."""
    cx = math.floor(via_xy[0] / cell_size)
    cy = math.floor(via_xy[1] / cell_size)
    melhor_no = None
    melhor_chave = None
    limite = tol_m + _EPS_TOL
    for dx in (-1, 0, 1):
        for dy in (-1, 0, 1):
            for cand in grid.get((cx + dx, cy + dy), ()):
                dist = math.hypot(cand[0] - via_xy[0], cand[1] - via_xy[1])
                if dist <= limite:
                    chave = (dist, cand)
                    if melhor_chave is None or chave < melhor_chave:
                        melhor_chave = chave
                        melhor_no = cand
    return melhor_no


def _melhor_arco_por_angulo(vetor_ref, candidatos, vetor_fn, tol_ang_graus):
    """Seleciona o arco cujo vetor tangente mais se aproxima de ``vetor_ref``."""
    melhor_arc = None
    melhor_chave = None
    limite = tol_ang_graus + _EPS_TOL
    for idx, arc in candidatos:
        v_arc = vetor_fn(arc)
        if v_arc is None:
            continue
        ang = _angulo_vetores_graus(vetor_ref, v_arc)
        if ang <= limite:
            chave = (ang, idx)
            if melhor_chave is None or chave < melhor_chave:
                melhor_chave = chave
                melhor_arc = arc
    return melhor_arc


def regras_de_restricoes(
    restricoes,
    arcs,
    tol_m=TOL_VIA_PADRAO_M,
    tol_ang_graus=TOL_ANG_PADRAO_GRAUS,
):
    """Converte restrições OSM em regras de proibição para ``movimentos.expandir`` (A10.3).

    Para cada restrição (no formato produzido por ``ler_arquivo``, já em
    coordenadas métricas compatíveis com ``arcs``):

    1. Encaixa ``via_coord`` no nó real mais próximo da malha dentro de ``tol_m``;
    2. Escolhe o arco real de chegada (via ``movimentos._vetor_chegada``) e o
       arco real de saída (via ``movimentos._vetor_saida``) mais alinhados às
       tangentes de ``de_coords`` e ``para_coords`` dentro de ``tol_ang_graus``;
    3. Emite 1 regra proibindo ``arc_in -> arc_out`` para tipos ``no_*``, ou
       proíbe todos os demais arcos reais de saída daquele nó para tipos
       ``only_*``, sempre com ``proibido=True`` e ``origem='osm'``.

    Restrições sem casamento (``via`` fora de ``tol_m``, arco ausente dentro de
    ``tol_ang_graus``, geometria degenerada ou tipo inválido) são ignoradas com
    aviso em ``avisos``.

    Args:
        restricoes (iterable[dict]): Restrições com ``tipo``, ``via_coord``,
            ``de_coords`` e ``para_coords`` (e opcionalmente ``relation_id``).
        arcs (iterable[Arc]): Arcos da malha (arcos virtuais em ``VIRTUAL_SCOPES``
            são ignorados).
        tol_m (float): Tolerância máxima de encaixe do nó ``via`` em metros
            (padrão ``TOL_VIA_PADRAO_M = 15.0``).
        tol_ang_graus (float): Tolerância angular máxima em graus entre a
            tangente da way OSM e o vetor do arco na malha (padrão
            ``TOL_ANG_PADRAO_GRAUS = 45.0``).

    Returns:
        tuple[list[dict], list[str]]: ``(regras, avisos)``, onde cada item de
            ``regras`` tem ``{'de', 'para', 'proibido': True, 'origem': 'osm', 'no'}``.

    Raises:
        ValueError: Se ``tol_m`` ou ``tol_ang_graus`` não for finito e ``>= 0``.
    """
    if isinstance(tol_m, bool):
        raise ValueError(f"tol_m inválido: {tol_m!r}.")
    try:
        tol_m_val = float(tol_m)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"tol_m inválido: {tol_m!r}.") from exc
    if not math.isfinite(tol_m_val) or tol_m_val < 0.0:
        raise ValueError(f"tol_m deve ser finito e >= 0 (recebido: {tol_m!r}).")

    if isinstance(tol_ang_graus, bool):
        raise ValueError(f"tol_ang_graus inválido: {tol_ang_graus!r}.")
    try:
        tol_ang_val = float(tol_ang_graus)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"tol_ang_graus inválido: {tol_ang_graus!r}.") from exc
    if not math.isfinite(tol_ang_val) or tol_ang_val < 0.0:
        raise ValueError(
            f"tol_ang_graus deve ser finito e >= 0 (recebido: {tol_ang_graus!r})."
        )

    restricoes_list = list(restricoes or [])
    regras = []
    avisos = []
    if not restricoes_list:
        return regras, avisos

    real_in = {}
    real_out = {}
    nos_xy = set()
    for idx, arc in enumerate(arcs or []):
        if getattr(arc, 'scope', None) in VIRTUAL_SCOPES:
            continue
        real_in.setdefault(arc.to_node, []).append((idx, arc))
        real_out.setdefault(arc.from_node, []).append((idx, arc))
        for no in (arc.from_node, arc.to_node):
            if (
                isinstance(no, tuple)
                and len(no) == 2
                and _coercer_xy(no) is not None
            ):
                nos_xy.add(no)

    cell_size = max(tol_m_val, 1.0)
    grid = {}
    for no in sorted(nos_xy):
        cell = (math.floor(no[0] / cell_size), math.floor(no[1] / cell_size))
        grid.setdefault(cell, []).append(no)

    chaves_vistas = set()
    for idx_r, restr in enumerate(restricoes_list):
        if not isinstance(restr, dict):
            avisos.append(
                f"Restrição OSM #{idx_r + 1}: formato inválido (esperado dict); ignorada."
            )
            continue

        rel_id = restr.get('relation_id')
        rotulo = (
            f"Restrição OSM {rel_id}"
            if rel_id is not None
            else f"Restrição OSM #{idx_r + 1}"
        )

        raw_tipo = restr.get('tipo')
        tipo = str(raw_tipo or '').strip().lower()
        if tipo not in TIPOS_ACEITOS:
            avisos.append(
                f"{rotulo}: tipo de restrição desconhecido {raw_tipo!r}; ignorada."
            )
            continue

        via_xy = _coercer_xy(restr.get('via_coord'))
        if via_xy is None:
            avisos.append(
                f"{rotulo} ({tipo}): coordenada 'via_coord' ausente ou inválida; ignorada."
            )
            continue

        no_match = _melhor_no_via(via_xy, grid, cell_size, tol_m_val)
        if no_match is None:
            avisos.append(
                f"{rotulo} ({tipo}): nó 'via' em {via_xy} fora da tolerância "
                f"de {tol_m_val:g} m de qualquer nó da malha; ignorada."
            )
            continue

        v_de = _vetor_coords(restr.get('de_coords'), chegando=True)
        v_para = _vetor_coords(restr.get('para_coords'), chegando=False)
        degen = []
        if v_de is None:
            degen.append('de_coords')
        if v_para is None:
            degen.append('para_coords')
        if degen:
            avisos.append(
                f"{rotulo} ({tipo}): geometria ausente ou degenerada em "
                f"{', '.join(degen)}; ignorada."
            )
            continue

        arc_in = _melhor_arco_por_angulo(
            v_de,
            real_in.get(no_match, ()),
            movimentos._vetor_chegada,
            tol_ang_val,
        )
        arc_out = _melhor_arco_por_angulo(
            v_para,
            real_out.get(no_match, ()),
            movimentos._vetor_saida,
            tol_ang_val,
        )

        sem_arco = []
        if arc_in is None:
            sem_arco.append("arco de chegada ('from')")
        if arc_out is None:
            sem_arco.append("arco de saída ('to')")
        if sem_arco:
            avisos.append(
                f"{rotulo} ({tipo}): sem casamento no nó {no_match} dentro de "
                f"{tol_ang_val:g}° para {', '.join(sem_arco)}; ignorada."
            )
            continue

        if tipo in TIPOS_PROIBICAO:
            if arc_in.arc_id == arc_out.arc_id:
                avisos.append(
                    f"{rotulo} ({tipo}): arcos de chegada e saída idênticos "
                    f"({arc_in.arc_id!r}) no nó {no_match}; ignorada."
                )
                continue
            alvos = [arc_out]
        else:
            alvos = [
                a
                for _idx, a in real_out.get(no_match, ())
                if a.arc_id != arc_out.arc_id and a.arc_id != arc_in.arc_id
            ]

        for a_proib in alvos:
            chave = (no_match, arc_in.arc_id, a_proib.arc_id)
            if chave in chaves_vistas:
                continue
            chaves_vistas.add(chave)
            regras.append({
                'de': arc_in.arc_id,
                'para': a_proib.arc_id,
                'proibido': True,
                'origem': 'osm',
                'no': no_match,
            })

    return regras, avisos


__all__ = [
    'TIPOS_PROIBICAO',
    'TIPOS_EXCLUSIVOS',
    'TIPOS_ACEITOS',
    'TOL_VIA_PADRAO_M',
    'TOL_ANG_PADRAO_GRAUS',
    'ler_arquivo',
    'regras_de_restricoes',
]
