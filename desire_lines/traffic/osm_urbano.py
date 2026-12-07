# coding=utf-8
"""Conversão de arcos OSM do GISBR em feições urbanas para a alocação (decisões 2 e 4).

Traduz a saída topológica de ``gisbr.core.osm_topologia`` + payload Overpass JSON
em dicionários aceitos por ``traffic.network.build_network``, preservando a
distinção entre dado oficial (``lanes``/``maxspeed`` presentes no OSM) e dado
ausente (``None``, resolvido depois por ``params.resolve`` com proveniência
``'padrao'``), e consolida interseções complexas em nó único dentro de um raio
com limite de diâmetro (decisão 4).

Módulo em Python puro, sem dependências de QGIS ou GisBR.
"""

import math
import re

MPH_PARA_KMH = 1.609

_ONEWAY_DIRETO = frozenset({'yes', 'true', '1'})
_ONEWAY_INVERSO = frozenset({'-1', 'reverse'})
_ONEWAY_AMBOS = frozenset({'no', 'false', '0'})
_JUNCTION_ONEWAY_IMPLICITA = frozenset({'roundabout', 'circular'})
_SENTIDOS_VALIDOS = frozenset({'direto', 'inverso', 'ambos'})

_RE_MAXSPEED = re.compile(
    r'^\s*(\d+(?:[.,]\d+)?)\s*(km/h|kmh|kph|mph)?\s*$',
    re.IGNORECASE,
)

_EPS_DIST = 1e-9

_PARES_CHAVES_NO = (
    ('no_inicio', 'no_fim'),
    ('no_ini', 'no_fim'),
    ('no_origem', 'no_destino'),
    ('u', 'v'),
    ('from_node', 'to_node'),
    ('node_from', 'node_to'),
    ('start_node', 'end_node'),
    ('origem', 'destino'),
)
_CHAVES_LISTA_NOS = ('nodes', 'nos')


def _coercer_int(valor):
    """Converte um identificador OSM para ``int`` (ou ``None`` se inválido)."""
    if valor is None or isinstance(valor, bool):
        return None
    if isinstance(valor, int):
        return valor
    try:
        return int(str(valor).strip())
    except (TypeError, ValueError):
        return None


def _parse_faixas(valor):
    """Converte valor de tag de faixas para inteiro positivo, ou ``None``."""
    if valor is None or isinstance(valor, bool):
        return None
    if isinstance(valor, int):
        return valor if valor > 0 else None
    if isinstance(valor, float):
        if math.isfinite(valor) and valor > 0 and valor.is_integer():
            return int(valor)
        return None
    texto = str(valor).strip()
    if not texto:
        return None
    try:
        num = float(texto)
    except ValueError:
        return None
    if not math.isfinite(num) or num <= 0 or not num.is_integer():
        return None
    return int(num)


def _texto_ou_none(valor):
    """Retorna string aparada ou ``None`` quando ausente/vazia."""
    if valor is None:
        return None
    texto = str(valor).strip()
    return texto if texto else None


def _tag_case_insensitive(tags, chave):
    """Busca ``chave`` (em minúsculas) em ``tags`` tolerando caixa mista."""
    if not isinstance(tags, dict):
        return None
    if chave in tags:
        return tags[chave]
    for k, v in tags.items():
        if isinstance(k, str) and k.strip().lower() == chave:
            return v
    return None


def _sentido_padrao(arco):
    """Fallback puro de sentido compatível com ``gisbr.core.osm_topologia.sentido``."""
    oneway = str((arco or {}).get('oneway') or '').strip().lower()
    if oneway in _ONEWAY_DIRETO:
        return 'direto'
    if oneway in _ONEWAY_INVERSO:
        return 'inverso'
    if oneway in _ONEWAY_AMBOS:
        return 'ambos'

    junction = str((arco or {}).get('junction') or '').strip().lower()
    highway = str((arco or {}).get('highway') or '').strip().lower()
    if junction in _JUNCTION_ONEWAY_IMPLICITA or highway == 'motorway':
        return 'direto'
    return 'ambos'


def tags_por_way(payload):
    """Extrai mapa ``{way_id: dict_tags}`` a partir de ``elements`` do JSON Overpass.

    Apenas elementos com ``type == 'way'`` e ``id`` inteiro válido são incluídos.
    Ways sem ``tags`` aparecem mapeadas para ``{}``.

    Args:
        payload (dict | None): Objeto JSON decodificado do Overpass.

    Returns:
        dict[int, dict]: Dicionário ``way_id -> cópia rasa das tags``.
    """
    if not isinstance(payload, dict):
        return {}
    elements = payload.get('elements')
    if not isinstance(elements, list):
        return {}

    mapa = {}
    for el in elements:
        if not isinstance(el, dict):
            continue
        if str(el.get('type') or '').strip().lower() != 'way':
            continue
        wid = _coercer_int(el.get('id'))
        if wid is None:
            continue
        raw_tags = el.get('tags')
        mapa[wid] = dict(raw_tags) if isinstance(raw_tags, dict) else {}
    return mapa


def parse_maxspeed(valor):
    """Converte o valor de ``maxspeed`` do OSM para km/h (``float``) ou ``None``.

    Aceita números puros (em km/h), valores com sufixo ``km/h``/``kmh``/``kph``
    e valores em ``mph`` (multiplicados por ``MPH_PARA_KMH = 1.609``).
    Valores ausentes, não positivos ou não numéricos (ex.: ``'BR:urban'``,
    ``'none'``, ``'signals'``) devolvem ``None`` para que a camada de parâmetros
    aplique o padrão da classe com proveniência ``'padrao'``.

    Args:
        valor: Valor bruto da tag ``maxspeed`` (str, int, float ou None).

    Returns:
        float | None: Velocidade em km/h, ou ``None`` se não numérica/inválida.
    """
    if valor is None or isinstance(valor, bool):
        return None
    if isinstance(valor, (int, float)):
        num = float(valor)
        return num if math.isfinite(num) and num > 0.0 else None
    if not isinstance(valor, str):
        return None

    m = _RE_MAXSPEED.match(valor)
    if not m:
        return None

    num_str, unidade = m.group(1), m.group(2)
    try:
        num = float(num_str.replace(',', '.'))
    except ValueError:
        return None
    if not math.isfinite(num) or num <= 0.0:
        return None

    if unidade and unidade.lower() == 'mph':
        return num * MPH_PARA_KMH
    return num


def faixas_por_sentido(tags, sentido):
    """Calcula o número inteiro de faixas por sentido a partir das tags OSM.

    Regras por ``sentido`` (``'direto'``, ``'inverso'`` ou ``'ambos'``):
    - ``'direto'``: usa ``lanes:forward`` se válido; senão ``lanes`` inteiro.
    - ``'inverso'``: usa ``lanes:backward`` se válido; senão ``lanes`` inteiro.
    - ``'ambos'``: se ``lanes:forward`` e ``lanes:backward`` existirem, usa
      ``max(1, (fwd + bwd) // 2)``; se apenas um existir, usa-o diretamente;
      senão divide ``lanes`` por 2 com piso mínimo 1 (``max(1, total // 2)``).

    Args:
        tags (dict | None): Tags OSM da way.
        sentido (str): ``'direto'``, ``'inverso'`` ou ``'ambos'``.

    Returns:
        int | None: Número de faixas por sentido, ou ``None`` se ausente/inválido.

    Raises:
        ValueError: Se ``sentido`` não for ``'direto'``, ``'inverso'`` ou ``'ambos'``.
    """
    sent = str(sentido or '').strip().lower()
    if sent not in _SENTIDOS_VALIDOS:
        raise ValueError(
            f"Sentido inválido: {sentido!r} (esperado 'direto', 'inverso' ou 'ambos')."
        )

    fwd = _parse_faixas(_tag_case_insensitive(tags, 'lanes:forward'))
    bwd = _parse_faixas(_tag_case_insensitive(tags, 'lanes:backward'))
    total = _parse_faixas(_tag_case_insensitive(tags, 'lanes'))

    if sent == 'direto':
        return fwd if fwd is not None else total
    if sent == 'inverso':
        return bwd if bwd is not None else total

    # sent == 'ambos'
    if fwd is not None and bwd is not None:
        return max(1, (fwd + bwd) // 2)
    if fwd is not None:
        return fwd
    if bwd is not None:
        return bwd
    if total is not None:
        return max(1, total // 2)
    return None


def _extrair_pontos(arco):
    """Extrai lista de pontos ``[(x, y), ...]`` de ``coords`` ou ``geometry`` do arco."""
    raw = arco.get('coords')
    if raw is None:
        raw = arco.get('geometry')
    if not isinstance(raw, (list, tuple)) or len(raw) < 2:
        return []
    pontos = []
    for pt in raw:
        if not isinstance(pt, (list, tuple)) or len(pt) < 2:
            return []
        try:
            x, y = float(pt[0]), float(pt[1])
        except (TypeError, ValueError):
            return []
        if not (math.isfinite(x) and math.isfinite(y)):
            return []
        pontos.append((x, y))
    return pontos


def _buscar_tags_way(tags_map, way_id):
    """Localiza o dict de tags da way em ``tags_map`` aceitando chave int ou str."""
    if not tags_map or way_id is None:
        return {}
    if way_id in tags_map:
        return tags_map[way_id] or {}
    wid_int = _coercer_int(way_id)
    if wid_int is not None and wid_int in tags_map:
        return tags_map[wid_int] or {}
    wid_str = str(way_id)
    if wid_str in tags_map:
        return tags_map[wid_str] or {}
    return {}


def arcos_para_feicoes(arcos, tags_por_way=None, sentido_fn=None):
    """Converte arcos OSM em feições compatíveis com ``network.build_network`` (decisão 2).

    Cada arco veicular com ao menos 2 pontos vira um dict ``{'link_id',
    'geometry', 'attributes'}`` onde ``attributes`` contém:
    ``link_id``, ``osm_way_id``, ``name``, ``classe_funcional``, ``lanes``,
    ``vel_livre`` e ``mao_unica``. Atributos ausentes ou não numéricos ficam
    como ``None`` para preservar a proveniência ``'padrao'`` em
    ``network.build_network`` / ``params.resolve``.

    Quando ``sentido_fn(arco)`` retorna ``'inverso'`` (ex.: ``oneway=-1``),
    a geometria é invertida e ``mao_unica`` é definido como ``True``.

    Args:
        arcos (iterable[dict]): Arcos topológicos (ex.: ``osm_topologia.constroi_arcos``).
        tags_por_way (dict | None): Mapa ``{way_id: tags}`` gerado por ``tags_por_way(payload)``.
        sentido_fn (callable | None): Função ``arco -> 'direto' | 'inverso' | 'ambos'``
            (ex.: ``gisbr.core.osm_topologia.sentido``). Se ``None``, usa fallback interno.

    Returns:
        tuple[list[dict], dict]: ``(feicoes, relatorio)``, onde ``relatorio`` traz
            ``total``, ``sem_lanes``, ``sem_maxspeed`` e ``por_classe``
            (``{classe: {'total', 'sem_lanes', 'sem_maxspeed'}}``).
    """
    tags_map = tags_por_way if isinstance(tags_por_way, dict) else {}
    resolver_sentido = sentido_fn if callable(sentido_fn) else _sentido_padrao

    feicoes = []
    sem_lanes = 0
    sem_maxspeed = 0
    por_classe = {}

    seq_fallback = 0
    for arco in (arcos or ()):
        if not isinstance(arco, dict):
            continue
        if not arco.get('veicular', True):
            continue

        pontos = _extrair_pontos(arco)
        if len(pontos) < 2:
            continue

        seq_fallback += 1
        raw_link_id = arco.get('arc_id')
        if raw_link_id is None:
            raw_link_id = arco.get('link_id')
        link_id = raw_link_id if raw_link_id is not None else seq_fallback

        raw_way_id = arco.get('way_id')
        if raw_way_id is None:
            raw_way_id = arco.get('osm_way_id')
        osm_way_id = _coercer_int(raw_way_id)
        if osm_way_id is None and raw_way_id is not None:
            osm_way_id = raw_way_id

        way_tags = _buscar_tags_way(tags_map, osm_way_id)

        # Garante que sentido_fn enxergue oneway/junction/highway mesmo em arcos sintéticos
        # que só trouxeram essas tags em tags_por_way.
        precisa_enriquecer = any(
            not _texto_ou_none(arco.get(k)) and _texto_ou_none(_tag_case_insensitive(way_tags, k))
            for k in ('oneway', 'junction', 'highway')
        )
        if precisa_enriquecer:
            arco_sentido = dict(arco)
            for k in ('oneway', 'junction', 'highway'):
                if not _texto_ou_none(arco_sentido.get(k)):
                    val_tag = _tag_case_insensitive(way_tags, k)
                    if val_tag is not None:
                        arco_sentido[k] = val_tag
        else:
            arco_sentido = arco

        sent = str(resolver_sentido(arco_sentido) or '').strip().lower()
        if sent not in _SENTIDOS_VALIDOS:
            raise ValueError(
                f"Sentido inválido devolvido por sentido_fn para link {link_id!r}: {sent!r}."
            )

        if sent == 'inverso':
            geom = list(reversed(pontos))
        else:
            geom = list(pontos)
        mao_unica = sent != 'ambos'

        # Tags efetivas para faixas: way_tags tem precedência; fallback para o próprio arco.
        tags_efetivas = dict(way_tags)
        for k in ('lanes', 'lanes:forward', 'lanes:backward'):
            if _tag_case_insensitive(tags_efetivas, k) is None and arco.get(k) is not None:
                tags_efetivas[k] = arco[k]

        lanes = faixas_por_sentido(tags_efetivas, sent)

        raw_maxspeed = _tag_case_insensitive(way_tags, 'maxspeed')
        if _texto_ou_none(raw_maxspeed) is None:
            raw_maxspeed = arco.get('maxspeed')
        vel_livre = parse_maxspeed(raw_maxspeed)

        raw_name = _texto_ou_none(arco.get('name'))
        if raw_name is None:
            raw_name = _texto_ou_none(_tag_case_insensitive(way_tags, 'name'))
        name = raw_name

        raw_highway = _texto_ou_none(arco.get('highway'))
        if raw_highway is None:
            raw_highway = _texto_ou_none(_tag_case_insensitive(way_tags, 'highway'))
        classe_funcional = raw_highway.lower() if raw_highway is not None else None

        feicoes.append({
            'link_id': link_id,
            'geometry': geom,
            'attributes': {
                'link_id': link_id,
                'osm_way_id': osm_way_id,
                'name': name,
                'classe_funcional': classe_funcional,
                'lanes': lanes,
                'vel_livre': vel_livre,
                'mao_unica': mao_unica,
            },
        })

        classe_chave = classe_funcional or ''
        stats = por_classe.setdefault(
            classe_chave,
            {'total': 0, 'sem_lanes': 0, 'sem_maxspeed': 0},
        )
        stats['total'] += 1
        if lanes is None:
            sem_lanes += 1
            stats['sem_lanes'] += 1
        if vel_livre is None:
            sem_maxspeed += 1
            stats['sem_maxspeed'] += 1

    relatorio = {
        'total': len(feicoes),
        'sem_lanes': sem_lanes,
        'sem_maxspeed': sem_maxspeed,
        'por_classe': por_classe,
    }
    return feicoes, relatorio


def _extrair_xy(valor):
    """Extrai tupla finita ``(float, float)`` de ``(x, y)`` ou objeto com ``x``/``y``."""
    if valor is None:
        return None
    if hasattr(valor, 'x') and hasattr(valor, 'y'):
        raw_x = valor.x() if callable(valor.x) else valor.x
        raw_y = valor.y() if callable(valor.y) else valor.y
    elif isinstance(valor, (list, tuple)) and len(valor) >= 2:
        raw_x, raw_y = valor[0], valor[1]
    else:
        return None
    if isinstance(raw_x, bool) or isinstance(raw_y, bool):
        return None
    try:
        x = float(raw_x)
        y = float(raw_y)
    except (TypeError, ValueError):
        return None
    if not (math.isfinite(x) and math.isfinite(y)):
        return None
    return (x, y)


def _chave_ordenacao_no(no_id):
    """Chave determinística para ordenar IDs de nós (evita erro entre int e str)."""
    if isinstance(no_id, int) and not isinstance(no_id, bool):
        return (0, no_id)
    return (1, str(no_id))


def _buscar_coord_no(coords_map, no_id):
    """Localiza ``(x, y)`` de ``no_id`` em ``coords_map`` aceitando chave int ou str."""
    if not coords_map or no_id is None:
        return None
    if no_id in coords_map:
        return coords_map[no_id]
    nid_int = _coercer_int(no_id)
    if nid_int is not None and nid_int in coords_map:
        return coords_map[nid_int]
    nid_str = str(no_id)
    if nid_str in coords_map:
        return coords_map[nid_str]
    return None


def _extrair_extremos_no(arco, pontos, indice_coord):
    """Extrai o par de IDs de nó OSM ``(u, v)`` de um arco topológico."""
    for k_ini, k_fim in _PARES_CHAVES_NO:
        if k_ini in arco and k_fim in arco:
            u = arco.get(k_ini)
            v = arco.get(k_fim)
            if u is not None and v is not None:
                return u, v

    for k_lista in _CHAVES_LISTA_NOS:
        seq = arco.get(k_lista)
        if isinstance(seq, (list, tuple)) and len(seq) >= 2:
            if seq[0] is not None and seq[-1] is not None:
                return seq[0], seq[-1]

    if len(pontos) >= 2 and indice_coord:
        chave_ini = (round(pontos[0][0], 6), round(pontos[0][1], 6))
        chave_fim = (round(pontos[-1][0], 6), round(pontos[-1][1], 6))
        u = indice_coord.get(chave_ini)
        v = indice_coord.get(chave_fim)
        if u is not None and v is not None:
            return u, v

    return None, None


def _comprimento_polilinha(pontos):
    """Calcula o comprimento total em metros de uma polilinha em CRS métrico."""
    total = 0.0
    for (x1, y1), (x2, y2) in zip(pontos[:-1], pontos[1:]):
        total += math.hypot(x2 - x1, y2 - y1)
    return total


def _atualizar_coords_arco(pontos, coord_ini, coord_fim, mudou_ini, mudou_fim):
    """Atualiza extremidades da geometria do arco para os centróides dos grupos."""
    if len(pontos) >= 2:
        pts = list(pontos)
        if mudou_ini and coord_ini is not None:
            pts[0] = coord_ini
        if mudou_fim and coord_fim is not None:
            pts[-1] = coord_fim
        if len(pts) > 2:
            limpos = [pts[0]]
            for pt in pts[1:-1]:
                if math.hypot(pt[0] - limpos[-1][0], pt[1] - limpos[-1][1]) > _EPS_DIST:
                    limpos.append(pt)
            if math.hypot(pts[-1][0] - limpos[-1][0], pts[-1][1] - limpos[-1][1]) > _EPS_DIST:
                limpos.append(pts[-1])
            elif len(limpos) == 1:
                limpos.append(pts[-1])
            else:
                limpos[-1] = pts[-1]
            return limpos
        return pts

    if coord_ini is not None and coord_fim is not None:
        return [coord_ini, coord_fim]
    return None


def consolidar_intersecoes(arcos, coords_por_no, raio_m=20.0):
    """Consolida nós de interseções complexas em nó único com limite de diâmetro (decisão 4).

    Agrupa apenas nós topologicamente conectados por arcos veiculares curtos
    (comprimento e distância euclidiana ``<= raio_m``), em ordem crescente de
    comprimento, rejeitando qualquer fusão cujo diâmetro resultante exceda
    ``2 * raio_m``. Isso garante três propriedades essenciais:

    - Cruzamentos de pistas duplas (ex.: 4 junções a ~15 m) colapsam para um
      único nó no centróide do grupo e seus arcos internos são removidos;
    - Aproximações opostas ou vias desconexas próximas (ex.: pistas de sentido
      contrário fora do cruzamento, viadutos) nunca se fundem, evitando atalhos
      falsos;
    - Cadeias de trechos curtos ao longo de uma avenida não se fundem além do
      diâmetro ``2 * raio_m``, e nós separados por mais de ``raio_m`` ficam
      intactos.

    Args:
        arcos (iterable[dict]): Arcos topológicos (ex.: ``osm_topologia.constroi_arcos``).
        coords_por_no (dict | None): Mapa ``{no_osm: (x, y)}`` em coordenadas métricas (m).
        raio_m (float): Raio de consolidação em metros (padrão ``20.0``; diâmetro
            máximo ``2 * raio_m``). ``0.0`` desativa a consolidação.

    Returns:
        tuple[list[dict], dict]: ``(arcos_consolidados, relatorio)``, onde
            ``relatorio`` contém ``nos_antes``, ``nos_depois``, ``arcos_antes``,
            ``arcos_depois`` e ``grupos`` (``{no_osm: id_do_grupo}``).

    Raises:
        ValueError: Se ``raio_m`` não for número finito ``>= 0``.
    """
    if isinstance(raio_m, bool):
        raise ValueError(f"raio_m inválido: {raio_m!r} (esperado número finito >= 0).")
    try:
        raio = float(raio_m)
    except (TypeError, ValueError) as exc:
        raise ValueError(
            f"raio_m inválido: {raio_m!r} (esperado número finito >= 0)."
        ) from exc
    if not math.isfinite(raio) or raio < 0.0:
        raise ValueError(f"raio_m inválido: {raio_m!r} (esperado número finito >= 0).")

    coords_map = {}
    indice_coord = {}
    if isinstance(coords_por_no, dict):
        for nid, raw_xy in coords_por_no.items():
            xy = _extrair_xy(raw_xy)
            if xy is None:
                continue
            coords_map[nid] = xy
            chave_pt = (round(xy[0], 6), round(xy[1], 6))
            anterior = indice_coord.get(chave_pt)
            if anterior is None or _chave_ordenacao_no(nid) < _chave_ordenacao_no(anterior):
                indice_coord[chave_pt] = nid

    arcos_validos = [a for a in (arcos or ()) if isinstance(a, dict)]
    if not arcos_validos:
        return [], {
            'nos_antes': 0,
            'nos_depois': 0,
            'arcos_antes': 0,
            'arcos_depois': 0,
            'grupos': {},
        }

    registros = []
    nos_grafo = set()
    coords_nos = {}
    arestas_curtas = {}

    for arco in arcos_validos:
        pontos = _extrair_pontos(arco)
        u, v = _extrair_extremos_no(arco, pontos, indice_coord)

        coord_u = _buscar_coord_no(coords_map, u)
        if coord_u is None and len(pontos) >= 2:
            coord_u = pontos[0]
        coord_v = _buscar_coord_no(coords_map, v)
        if coord_v is None and len(pontos) >= 2:
            coord_v = pontos[-1]

        if u is not None:
            nos_grafo.add(u)
            if coord_u is not None and u not in coords_nos:
                coords_nos[u] = coord_u
        if v is not None:
            nos_grafo.add(v)
            if coord_v is not None and v not in coords_nos:
                coords_nos[v] = coord_v

        if len(pontos) >= 2:
            comp = _comprimento_polilinha(pontos)
        elif coord_u is not None and coord_v is not None:
            comp = math.hypot(coord_v[0] - coord_u[0], coord_v[1] - coord_u[1])
        else:
            comp = float('inf')

        registros.append((arco, pontos, u, v, comp))

        if (
            raio > 0.0
            and arco.get('veicular', True)
            and u is not None
            and v is not None
            and u != v
            and u in coords_nos
            and v in coords_nos
        ):
            xu, yu = coords_nos[u]
            xv, yv = coords_nos[v]
            dist_eucl = math.hypot(xv - xu, yv - yu)
            if dist_eucl <= raio + _EPS_DIST and comp <= raio + _EPS_DIST:
                if _chave_ordenacao_no(u) <= _chave_ordenacao_no(v):
                    par = (u, v)
                else:
                    par = (v, u)
                melhor = arestas_curtas.get(par)
                if melhor is None or comp < melhor:
                    arestas_curtas[par] = comp

    # Inicializa um cluster unitário por nó do grafo.
    pai = {n: n for n in nos_grafo}
    membros = {n: [n] for n in nos_grafo}
    bbox = {}
    for n in nos_grafo:
        xy = coords_nos.get(n)
        if xy is not None:
            bbox[n] = [xy[0], xy[1], xy[0], xy[1]]

    def _find(x):
        raiz = x
        while pai[raiz] != raiz:
            raiz = pai[raiz]
        while pai[x] != raiz:
            prox = pai[x]
            pai[x] = raiz
            x = prox
        return raiz

    if raio > 0.0 and arestas_curtas:
        diam_max = 2.0 * raio + _EPS_DIST
        diam_max_sq = diam_max * diam_max

        candidatas = sorted(
            arestas_curtas.items(),
            key=lambda item: (
                round(item[1], 9),
                _chave_ordenacao_no(item[0][0]),
                _chave_ordenacao_no(item[0][1]),
            ),
        )

        for (u, v), _ in candidatas:
            ru = _find(u)
            rv = _find(v)
            if ru == rv:
                continue

            bu = bbox[ru]
            bv = bbox[rv]
            min_x = bu[0] if bu[0] < bv[0] else bv[0]
            min_y = bu[1] if bu[1] < bv[1] else bv[1]
            max_x = bu[2] if bu[2] > bv[2] else bv[2]
            max_y = bu[3] if bu[3] > bv[3] else bv[3]
            if (max_x - min_x) > diam_max or (max_y - min_y) > diam_max:
                continue

            # Ambos os clusters já respeitam o diâmetro internamente; basta
            # verificar os pares cruzados entre ru e rv.
            mems_u = membros[ru]
            mems_v = membros[rv]
            cabe = True
            for na in mems_u:
                xa, ya = coords_nos[na]
                for nb in mems_v:
                    xb, yb = coords_nos[nb]
                    dx = xa - xb
                    dy = ya - yb
                    if dx * dx + dy * dy > diam_max_sq:
                        cabe = False
                        break
                if not cabe:
                    break
            if not cabe:
                continue

            # Une o menor cluster no maior.
            if len(mems_u) < len(mems_v):
                ru, rv = rv, ru
            pai[rv] = ru
            membros[ru].extend(membros.pop(rv))
            bbox[ru] = [min_x, min_y, max_x, max_y]
            del bbox[rv]

    grupos = {}
    tam_grupo = {}
    centroide_grupo = {}

    for mems in membros.values():
        gid = min(mems, key=_chave_ordenacao_no)
        tam = len(mems)
        tam_grupo[gid] = tam
        for n in mems:
            grupos[n] = gid
        if tam == 1:
            centroide_grupo[gid] = coords_nos.get(gid)
        else:
            sx = sum(coords_nos[n][0] for n in mems)
            sy = sum(coords_nos[n][1] for n in mems)
            centroide_grupo[gid] = (sx / tam, sy / tam)

    arcos_consolidados = []
    for arco, pontos, u, v, comp in registros:
        if u is None or v is None:
            arcos_consolidados.append(dict(arco))
            continue

        gu = grupos[u]
        gv = grupos[v]
        if gu == gv and (u != v or comp <= raio + _EPS_DIST):
            continue

        novo = dict(arco)
        for k_ini, k_fim in _PARES_CHAVES_NO:
            if k_ini in novo and k_fim in novo:
                novo[k_ini] = gu
                novo[k_fim] = gv
        for k_lista in _CHAVES_LISTA_NOS:
            seq = novo.get(k_lista)
            if isinstance(seq, (list, tuple)) and len(seq) >= 2:
                nova_seq = list(seq)
                nova_seq[0] = gu
                nova_seq[-1] = gv
                novo[k_lista] = nova_seq

        mudou_ini = tam_grupo[gu] > 1
        mudou_fim = tam_grupo[gv] > 1
        novos_pts = _atualizar_coords_arco(
            pontos,
            centroide_grupo.get(gu),
            centroide_grupo.get(gv),
            mudou_ini,
            mudou_fim,
        )
        if novos_pts is not None:
            if 'coords' in novo:
                novo['coords'] = novos_pts
            elif 'geometry' in novo:
                novo['geometry'] = novos_pts
            else:
                novo['coords'] = novos_pts

        arcos_consolidados.append(novo)

    relatorio = {
        'nos_antes': len(nos_grafo),
        'nos_depois': len(tam_grupo),
        'arcos_antes': len(arcos_validos),
        'arcos_depois': len(arcos_consolidados),
        'grupos': grupos,
    }
    return arcos_consolidados, relatorio


__all__ = [
    'MPH_PARA_KMH',
    'tags_por_way',
    'parse_maxspeed',
    'faixas_por_sentido',
    'arcos_para_feicoes',
    'consolidar_intersecoes',
]
