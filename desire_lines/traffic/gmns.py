# coding=utf-8
"""Importação e exportação GMNS (General Modeling Network Specification) — decisão 9, #18.

Lê ``node.csv`` + ``link.csv`` (+ ``movement.csv`` opcional) e devolve feições
no formato aceito por :func:`network.build_network` mais as regras de
proibição/penalidade de conversão aceitas por :func:`movimentos.expandir`
(D15). Também exporta a rede e o resultado da alocação.

Mapeamento (um link GMNS é **direcionado** e vira uma feição de mão única):

- ``geometry`` (WKT ``LINESTRING``/``MULTILINESTRING``) → geometria; sem ela,
  reta entre os nós (``from_node_id`` → ``to_node_id``); sem nós, o link é
  descartado e contado.
- ``free_speed`` (km/h) → ``vel_livre``; ``lanes`` → ``lanes`` (por sentido,
  como em um link direcionado); ``capacity`` (veíc/h **por faixa**, convenção
  GMNS) × faixas → ``capacidade`` (veíc/h por sentido). Campo vazio não vira
  valor: a cascata de :mod:`params` usa o padrão da classe.
- ``facility_type`` / ``link_type_name`` / ``link_type`` → ``classe_funcional``
  quando o texto for uma classe OSM reconhecida (``motorway`` … ``service``,
  ``*_link`` incluso). ``link_type`` numérico (código próprio de cada
  conjunto) **não** é interpretado.
- ``directed``/``dir_flag`` → ``mao_unica``: ``directed`` verdadeiro, ou
  ``dir_flag`` 1/-1, é mão única (``-1`` inverte a geometria); ``directed`` 0
  ou ``dir_flag`` 0 é via de dois sentidos. Links reversos de um par **não**
  são fundidos: cada link GMNS mantém o seu id, capacidade e geometria.
- ``allowed_uses`` sem ``auto`` (nem ``all``) → link descartado **e contado**
  em ``relatorio['descartados_allowed_uses']``; vazio = permitido.
- Proveniência ``usuario`` (D7): ``relatorio['campos_usuario']`` lista, por
  link, os parâmetros que vieram do arquivo; :func:`marcar_proveniencia_usuario`
  grava ``'usuario'`` em ``arc.sources`` depois do ``build_network``.

``movement.csv`` (``ib_link_id``, ``ob_link_id``): linha com ``prohibited``
verdadeiro, ``allowed`` falso ou ``allowed_uses`` sem ``auto`` vira proibição;
senão, ``penalty`` > 0 (segundos) vira penalidade; senão a linha não tem efeito.

CRS: GMNS é WGS84 (graus). ``build_network`` mede comprimentos em unidades do
plano, então passe ``transformar`` (callable ``(x, y) -> (x, y)``) para levar
todas as coordenadas a um CRS métrico; sem ele, ``relatorio['crs']`` diz
``'EPSG:4326'`` e o chamador deve reprojetar. Na exportação, ``inversa``
faz o caminho de volta para graus.

Módulo em Python puro (só stdlib), sem dependência de SIG. O código do
osm2gmns (GPL-3) não é usado nem copiado: só o formato dos CSVs.
"""

import csv
import math
import os
import re

from .network import VIRTUAL_SCOPES
from .params import PADRAO_POR_CLASSE, _normaliza_classe_funcional

COLUNAS_NO = ['node_id', 'x_coord', 'y_coord', 'ctrl_type']
COLUNAS_LINK = [
    'link_id', 'name', 'from_node_id', 'to_node_id', 'directed', 'geometry',
    'dir_flag', 'length', 'facility_type', 'link_type_name', 'free_speed',
    'lanes', 'capacity', 'allowed_uses', 'escopo', 't0', 'volume', 'vc',
]
COLUNAS_MOVIMENTO = [
    'mvmt_id', 'node_id', 'ib_link_id', 'ob_link_id', 'penalty',
    'allowed_uses', 'prohibited',
]

_VERDADEIRO = ('1', 'true', 't', 'yes', 'y', 'sim', 's')
_FALSO = ('0', 'false', 'f', 'no', 'n', 'nao', 'não')
_MODOS_AUTO = ('auto', 'all')
_SEPARADOR_MODOS = re.compile(r'[;,|/\s]+')


def _norm_linha(linha):
    """Chaves em minúsculas/strip (com BOM removido) e valores em strip."""
    out = {}
    for k, v in linha.items():
        if k is None:
            continue
        out[str(k).strip().lstrip('\ufeff').lower()] = v.strip() if isinstance(v, str) else ''
    return out


def _ler_csv(caminho):
    with open(caminho, 'r', encoding='utf-8-sig', newline='') as fh:
        return [_norm_linha(lin) for lin in csv.DictReader(fh)]


def _num(txt):
    """float finito ou None (aceita vírgula decimal quando não há ponto)."""
    s = str(txt if txt is not None else '').strip()
    if not s:
        return None
    if ',' in s and '.' not in s:
        s = s.replace(',', '.')
    try:
        val = float(s)
    except ValueError:
        return None
    return val if math.isfinite(val) else None


def _booleano(txt):
    """True/False, ou None quando vazio/desconhecido."""
    if txt is None:
        return None
    s = str(txt).strip().lower()
    if s in _VERDADEIRO:
        return True
    if s in _FALSO:
        return False
    return None


def _id(txt):
    """Id inteiro quando numérico, senão o texto."""
    s = str(txt).strip()
    try:
        return int(s)
    except ValueError:
        return s


def _auto_permitido(txt):
    """True se ``allowed_uses`` está vazio ou inclui ``auto``/``all``."""
    s = str(txt or '').strip().lower()
    if not s:
        return True
    return any(tok in _MODOS_AUTO for tok in _SEPARADOR_MODOS.split(s) if tok)


def _parse_wkt(texto):
    """Pontos [(x, y), ...] de um WKT LINESTRING/MULTILINESTRING (2D ou com Z); [] se inválido."""
    s = str(texto or '').strip()
    if not s:
        return []
    m = re.match(r'^(MULTI)?LINESTRING\s*(?:Z|M|ZM)?\s*\((.*)\)\s*$', s, re.I | re.S)
    if not m:
        return []
    corpo = m.group(2)
    pts = []
    for trecho in re.findall(r'[^()]+', corpo):
        for par in trecho.split(','):
            partes = par.split()
            if len(partes) < 2:
                continue
            try:
                pts.append((float(partes[0]), float(partes[1])))
            except ValueError:
                return []
    return pts


def _wkt(pontos):
    return 'LINESTRING (' + ', '.join('%r %r' % (float(x), float(y)) for x, y in pontos) + ')'


def _classe_do_link(lin):
    """Classe OSM reconhecida em facility_type, link_type_name ou link_type (texto)."""
    for campo in ('facility_type', 'link_type_name', 'link_type'):
        cls = _normaliza_classe_funcional(lin.get(campo))
        if cls is not None:
            raw = str(lin.get(campo)).strip().lower()
            return raw if raw.endswith('_link') else cls
    return None


def ler_gmns(pasta, transformar=None):
    """Importa uma rede GMNS.

    Args:
        pasta (str): Pasta com ``node.csv`` e ``link.csv`` (e ``movement.csv`` opcional).
        transformar (callable | None): ``(x, y) -> (x, y)`` aplicado a toda coordenada
            (ex.: WGS84 para um CRS métrico).

    Returns:
        tuple: ``(features, regras_movimento, relatorio)``. ``features`` são dicts
        ``{'id', 'geometry', 'attributes'}`` para ``build_network``;
        ``regras_movimento`` é a lista de dicts de :func:`movimentos.expandir`.

    Raises:
        FileNotFoundError: se ``node.csv`` ou ``link.csv`` não existirem.
        ValueError: se ``link.csv`` não tiver ``from_node_id``/``to_node_id``.
    """
    caminho_nos = os.path.join(pasta, 'node.csv')
    caminho_links = os.path.join(pasta, 'link.csv')
    for c in (caminho_nos, caminho_links):
        if not os.path.isfile(c):
            raise FileNotFoundError(c)

    def tf(pt):
        return tuple(transformar(pt[0], pt[1])) if transformar else (pt[0], pt[1])

    rel = {
        'crs': 'projetado (transformar)' if transformar else 'EPSG:4326',
        'nos_lidos': 0,
        'links_lidos': 0,
        'links_importados': 0,
        'descartados_allowed_uses': 0,
        'descartados_sem_geometria': 0,
        'descartados_id_duplicado': 0,
        'sem_classe': 0,
        'sem_lanes': 0,
        'sem_free_speed': 0,
        'sem_capacity': 0,
        'movimentos_lidos': 0,
        'regras': 0,
        'regras_descartadas': 0,
        'campos_usuario': {},
        'avisos': [],
    }

    nos = {}
    for lin in _ler_csv(caminho_nos):
        x, y = _num(lin.get('x_coord')), _num(lin.get('y_coord'))
        if lin.get('node_id', '') == '' or x is None or y is None:
            continue
        nos[str(lin['node_id'])] = (x, y)
    rel['nos_lidos'] = len(nos)

    links = _ler_csv(caminho_links)
    if links and not ('from_node_id' in links[0] and 'to_node_id' in links[0]):
        raise ValueError("link.csv sem as colunas from_node_id/to_node_id.")

    features = []
    ids_vistos = set()
    ids_importados = set()
    for lin in links:
        rel['links_lidos'] += 1
        link_id = _id(lin.get('link_id', '') or rel['links_lidos'])

        if not _auto_permitido(lin.get('allowed_uses')):
            rel['descartados_allowed_uses'] += 1
            continue
        if link_id in ids_vistos:
            rel['descartados_id_duplicado'] += 1
            continue
        ids_vistos.add(link_id)

        pts = _parse_wkt(lin.get('geometry'))
        if len(pts) < 2:
            a, b = nos.get(lin.get('from_node_id', '')), nos.get(lin.get('to_node_id', ''))
            if a is None or b is None or a == b:
                rel['descartados_sem_geometria'] += 1
                continue
            pts = [a, b]

        directed = _booleano(lin.get('directed'))
        dir_flag = _num(lin.get('dir_flag'))
        if dir_flag is not None and int(dir_flag) == -1:
            pts = list(reversed(pts))
        if directed is not None:
            mao_unica = directed
        elif dir_flag is not None:
            mao_unica = int(dir_flag) in (1, -1)
        else:
            mao_unica = True
        pts = [tf(p) for p in pts]

        attrs = {'mao_unica': bool(mao_unica)}
        usuario = ['mao_unica']
        nome = lin.get('name', '')
        if nome:
            attrs['nome'] = nome

        classe = _classe_do_link(lin)
        if classe is not None:
            attrs['classe_funcional'] = classe
            usuario.append('classe_funcional')
        else:
            rel['sem_classe'] += 1

        vel = _num(lin.get('free_speed'))
        if vel is not None and vel > 0:
            attrs['vel_livre'] = vel
            usuario.append('vel_livre')
        else:
            rel['sem_free_speed'] += 1

        faixas = _num(lin.get('lanes'))
        if faixas is not None and faixas >= 1:
            attrs['lanes'] = int(faixas)
            usuario.append('lanes')
        else:
            faixas = None
            rel['sem_lanes'] += 1

        cap = _num(lin.get('capacity'))
        if cap is not None and cap > 0:
            n_faixas = faixas
            if n_faixas is None:
                base = _normaliza_classe_funcional(classe) if classe else None
                n_faixas = PADRAO_POR_CLASSE.get(base, {}).get('lanes', 1)
            attrs['capacidade'] = cap * n_faixas
            usuario.append('capacidade')
        else:
            rel['sem_capacity'] += 1

        t0 = _num(lin.get('t0'))
        if t0 is not None and t0 > 0:
            attrs['tempo_livre'] = t0
            usuario.append('tempo_livre')

        features.append({'id': link_id, 'geometry': pts, 'attributes': attrs})
        ids_importados.add(link_id)
        rel['campos_usuario'][link_id] = usuario
        rel['links_importados'] += 1

    regras = []
    caminho_mov = os.path.join(pasta, 'movement.csv')
    if os.path.isfile(caminho_mov):
        for lin in _ler_csv(caminho_mov):
            rel['movimentos_lidos'] += 1
            de, para = lin.get('ib_link_id', ''), lin.get('ob_link_id', '')
            if de == '' or para == '':
                rel['regras_descartadas'] += 1
                continue
            de, para = _id(de), _id(para)
            if de not in ids_importados or para not in ids_importados:
                rel['regras_descartadas'] += 1
                continue
            proibido = _booleano(lin.get('prohibited'))
            if proibido is None:
                permitido = _booleano(lin.get('allowed'))
                proibido = (permitido is False) or not _auto_permitido(lin.get('allowed_uses'))
            pen = _num(lin.get('penalty'))
            if proibido:
                regras.append({'de': de, 'para': para, 'proibido': True,
                               'penalidade_s': None, 'origem': 'usuario'})
            elif pen is not None and pen > 0:
                regras.append({'de': de, 'para': para, 'proibido': False,
                               'penalidade_s': pen, 'origem': 'usuario'})
            else:
                rel['regras_descartadas'] += 1
        rel['regras'] = len(regras)

    if rel['descartados_allowed_uses']:
        rel['avisos'].append(
            '%d link(s) descartado(s): allowed_uses sem "auto".' % rel['descartados_allowed_uses'])
    if rel['sem_classe']:
        rel['avisos'].append(
            '%d link(s) sem classe OSM reconhecida: parâmetros HCM/padrão por classe.' % rel['sem_classe'])
    if not transformar:
        rel['avisos'].append('Coordenadas em graus (EPSG:4326): reprojete para um CRS métrico.')
    return features, regras, rel


def extensao_nos(pasta):
    """Caixa ``(min_x, min_y, max_x, max_y)`` dos nós de ``node.csv``, ou None se não houver nó.

    Serve para o chamador escolher o CRS métrico antes de :func:`ler_gmns`.
    """
    caminho = os.path.join(pasta, 'node.csv')
    if not os.path.isfile(caminho):
        raise FileNotFoundError(caminho)
    xs, ys = [], []
    for lin in _ler_csv(caminho):
        x, y = _num(lin.get('x_coord')), _num(lin.get('y_coord'))
        if x is None or y is None:
            continue
        xs.append(x)
        ys.append(y)
    if not xs:
        return None
    return (min(xs), min(ys), max(xs), max(ys))


def marcar_proveniencia_usuario(arcs, relatorio):
    """Grava ``'usuario'`` em ``arc.sources`` dos parâmetros vindos do arquivo GMNS (D7).

    Chamar depois de ``build_network`` (o ``resolve`` rotula esses campos como
    ``'oficial'``). Só troca origem ``'oficial'`` e só dos campos listados em
    ``relatorio['campos_usuario']`` para o ``link_id`` do arco.

    Returns:
        int: quantidade de arcos alterados.
    """
    mapa = relatorio.get('campos_usuario', {})
    n = 0
    for arc in arcs:
        campos = mapa.get(arc.link_id)
        if not campos:
            continue
        mudou = False
        for p in campos:
            if arc.sources.get(p) == 'oficial':
                arc.sources[p] = 'usuario'
                mudou = True
        n += 1 if mudou else 0
    return n


def projecao_equiretangular(lon0, lat0):
    """``(transformar, inversa)`` equirretangulares em metros centrados em (lon0, lat0).

    Aproximação para recortes pequenos (bairro/município); para a RM use um CRS
    UTM via QGIS.
    """
    raio = 6371008.8
    kx = math.cos(math.radians(lat0))

    def transformar(x, y):
        return (math.radians(x - lon0) * raio * kx, math.radians(y - lat0) * raio)

    def inversa(x, y):
        return (lon0 + math.degrees(x / (raio * kx)), lat0 + math.degrees(y / raio))

    return transformar, inversa


def _valor(mapa, arc, idx):
    if mapa is None:
        return None
    if isinstance(mapa, dict):
        v = mapa.get(arc.arc_id, mapa.get(idx))
    elif isinstance(mapa, (list, tuple)) and idx < len(mapa):
        v = mapa[idx]
    else:
        v = None
    return None if v is None else float(v)


def _id_link_arc(arc):
    """Id GMNS do arco: o link_id no sentido direto e ``<link_id>_bw`` no reverso.

    Um arco de link dividido por âncora (``arc_id=(link_id, sentido, k)``)
    ganha o sufixo ``_p<k>`` antes do sentido, para que cada pedaço tenha id
    próprio em ``link.csv``.
    """
    base = str(arc.link_id)
    arc_id = getattr(arc, 'arc_id', None)
    if isinstance(arc_id, (tuple, list)) and len(arc_id) == 3:
        base = '%s_p%s' % (base, arc_id[2])
    return base if arc.forward else '%s_bw' % base


def _fmt(v):
    return '' if v is None else repr(float(v))


def escrever_gmns(pasta, arcs, fluxos=None, vc=None, regras=None, inversa=None):
    """Exporta a rede (e o resultado, se houver) como GMNS.

    Cada arco real vira um link direcionado (``directed=1``, ``dir_flag=1``);
    arcos virtuais (conectores e movimentos) não são exportados. Colunas extras:
    ``escopo``, ``t0`` (min), ``volume`` (fluxo) e ``vc`` (fluxo/capacidade se
    ``vc`` não for dado). ``capacity`` é por faixa (convenção GMNS).

    Args:
        pasta (str): Pasta de saída (criada se não existir).
        arcs (list): Arcos (``Arc``).
        fluxos (dict | list | None): Fluxo por ``arc_id`` ou por índice em ``arcs``.
        vc (dict | list | None): Razão volume/capacidade, mesmo formato.
        regras (list | dict | None): Regras de movimento (formato de ``movimentos.expandir``);
            quando houver, grava ``movement.csv``.
        inversa (callable | None): ``(x, y) -> (x, y)`` de volta para graus.

    Returns:
        dict: ``{'nos', 'links', 'movimentos'}`` com as contagens gravadas.
    """
    os.makedirs(pasta, exist_ok=True)

    def inv(pt):
        return tuple(inversa(pt[0], pt[1])) if inversa else (pt[0], pt[1])

    reais = [(i, a) for i, a in enumerate(arcs) if a.scope not in VIRTUAL_SCOPES]
    ids_no = {}
    for _, a in reais:
        for no in (a.from_node, a.to_node):
            if no not in ids_no:
                ids_no[no] = len(ids_no) + 1

    with open(os.path.join(pasta, 'node.csv'), 'w', encoding='utf-8', newline='') as fh:
        w = csv.writer(fh)
        w.writerow(COLUNAS_NO)
        for no, nid in ids_no.items():
            x, y = inv(no)
            w.writerow([nid, repr(float(x)), repr(float(y)), ''])

    with open(os.path.join(pasta, 'link.csv'), 'w', encoding='utf-8', newline='') as fh:
        w = csv.writer(fh)
        w.writerow(COLUNAS_LINK)
        for i, a in reais:
            p = a.params or {}
            classe = str(p.get('classe_funcional') or '')
            faixas = p.get('lanes')
            try:
                faixas = int(faixas) if faixas else 1
            except (TypeError, ValueError):
                faixas = 1
            faixas = max(faixas, 1)
            ffs = p.get('vel_livre')
            vol = _valor(fluxos, a, i)
            razao = _valor(vc, a, i)
            if razao is None and vol is not None and a.capacity > 0:
                razao = vol / a.capacity
            geom = [inv(pt) for pt in (a.geometry or [a.from_node, a.to_node])]
            w.writerow([
                _id_link_arc(a), '', ids_no[a.from_node], ids_no[a.to_node], 1,
                _wkt(geom), 1, _fmt(a.length), classe, classe,
                _fmt(ffs) if ffs else '', faixas, _fmt(a.capacity / faixas),
                'auto', a.scope, _fmt(a.t0), _fmt(vol), _fmt(razao),
            ])

    n_mov = 0
    linhas_mov = _linhas_movimento(regras, [a for _, a in reais], ids_no)
    if linhas_mov:
        with open(os.path.join(pasta, 'movement.csv'), 'w', encoding='utf-8', newline='') as fh:
            w = csv.writer(fh)
            w.writerow(COLUNAS_MOVIMENTO)
            for k, (no, de, para, pen, proibido) in enumerate(linhas_mov, 1):
                w.writerow([k, no, de, para, '' if pen is None else repr(float(pen)),
                            'none' if proibido else 'auto', 1 if proibido else 0])
                n_mov += 1

    return {'nos': len(ids_no), 'links': len(reais), 'movimentos': n_mov}


def _linhas_movimento(regras, reais, ids_no):
    """Linhas ``(node_id, ib, ob, penalidade_s, proibido)`` de regras de/para (link_id ou arc_id)."""
    if not regras:
        return []
    if isinstance(regras, dict):
        regras = [{'de': k[0], 'para': k[1], 'penalidade_s': v} for k, v in regras.items()
                  if isinstance(k, (tuple, list)) and len(k) == 2]
    por_arc = {a.arc_id: a for a in reais}
    por_link = {}
    for a in reais:
        por_link.setdefault(str(a.link_id), []).append(a)

    def casar(ref):
        if ref in por_arc:
            return [por_arc[ref]]
        return por_link.get(str(ref), [])

    linhas = []
    for r in regras:
        if not isinstance(r, dict):
            continue
        pen = r.get('penalidade_s', r.get('penalidade'))
        proibido = r.get('proibido')
        if proibido is None:
            proibido = pen is None
        if not proibido and pen is None:
            continue
        for a_in in casar(r.get('de')):
            for a_out in casar(r.get('para')):
                if a_in.arc_id == a_out.arc_id or a_in.to_node != a_out.from_node:
                    continue
                linhas.append((ids_no[a_in.to_node], _id_link_arc(a_in), _id_link_arc(a_out),
                               None if proibido else float(pen), bool(proibido)))
    return linhas
