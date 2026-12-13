# coding=utf-8
"""Carga All-or-Nothing com o Dijkstra compilado do SciPy.

Motor padrão de `assignment.aon_load` quando numpy/SciPy estão disponíveis
(com volta automática para o Dijkstra em Python puro de `graph.py` caso
contrário). Mesma interface e mesmas estatísticas de `assignment.aon_load`, mas:

- o caminho mínimo vem de `scipy.sparse.csgraph.dijkstra`, em C, rodando várias
  origens por chamada (lotes limitados por memória, `_MAX_CELULAS`);
- o fluxo é acumulado de forma vetorizada com numpy: a massa de demanda parte
  dos destinos e "sobe" a árvore de predecessores, um salto por iteração, para
  todas as origens do lote ao mesmo tempo. O número de iterações é a maior
  quantidade de arcos de uma rota, não o número de pares OD.

Arcos paralelos (mesmo par de nós): a matriz esparsa somaria as entradas
duplicadas, então fica só o arco de menor custo corrente de cada par (empate:
menor índice). Isso é equivalente para o Dijkstra, já que o arco mais caro
nunca estaria num caminho mínimo.

Empates de caminho: com dois caminhos de custo igual, o SciPy pode escolher um
diferente do `heapq`. O custo de cada rota é o mesmo, mas o fluxo por arco
pode divergir nesses empates — na rede Sioux Falls (`t0` inteiros, 76 arcos),
o AoN a fluxo livre difere em 27 dos 76 arcos (máx. |Δfluxo| = 2 400 por arco),
com o mesmo custo total (Σ fluxo×custo) e convergência equivalente em FW/BFW.

Se numpy/SciPy não estiverem instalados, `DISPONIVEL` fica False e quem chama
deve usar o Dijkstra em Python puro de `graph.py`.
"""

try:
    import numpy as np
    from scipy.sparse import csr_matrix
    from scipy.sparse.csgraph import dijkstra as _cs_dijkstra
    DISPONIVEL = True
except ImportError:  # SciPy não vem em todas as instalações do QGIS
    np = None
    DISPONIVEL = False

# Limite de células (origens × nós) das matrizes dist/pred de um lote. Cada
# célula ocupa 8 B (dist) + 4 B (pred): 20 milhões ≈ 240 MB no pico.
_MAX_CELULAS = 20_000_000


class _Topologia(object):
    """Índices numpy da topologia do grafo (imutável, calculada uma vez)."""

    def __init__(self, graph):
        nodes = graph.nodes
        self.node_index = {node: i for i, node in enumerate(nodes)}
        self.n = len(nodes)
        idx = self.node_index
        self.from_idx = np.fromiter(
            (idx[a.from_node] for a in graph.arcs), dtype=np.int64, count=len(graph.arcs))
        self.to_idx = np.fromiter(
            (idx[a.to_node] for a in graph.arcs), dtype=np.int64, count=len(graph.arcs))
        self.pair_key = self.from_idx * self.n + self.to_idx
        self.arc_pos = np.arange(len(graph.arcs), dtype=np.int64)
        self.num_arcs = len(graph.arcs)


def _topologia(graph):
    """Devolve a topologia em cache no próprio grafo (a topologia não muda)."""
    topo = getattr(graph, '_cs_topologia', None)
    if topo is None or topo.num_arcs != len(graph.arcs):
        topo = _Topologia(graph)
        graph._cs_topologia = topo
    return topo


def _matriz(topo, costs):
    """Monta a matriz CSR com o arco mais barato de cada par de nós.

    Returns:
        tuple: (matriz, chaves_ordenadas, arco_escolhido) — `chaves_ordenadas`
            é a chave `from*n + to` de cada entrada, em ordem crescente, e
            `arco_escolhido` o índice do arco correspondente em `graph.arcs`.
    """
    c = np.asarray(costs, dtype=np.float64)
    order = np.lexsort((topo.arc_pos, c, topo.pair_key))
    keys = topo.pair_key[order]
    first = np.ones(len(keys), dtype=bool)
    first[1:] = keys[1:] != keys[:-1]
    chosen = order[first]
    # Zeros explícitos são mantidos pela CSR montada a partir de (data, (i, j)),
    # então arcos de custo 0 (conectores, movimentos) continuam sendo arestas.
    mat = csr_matrix(
        (c[chosen], (topo.from_idx[chosen], topo.to_idx[chosen])),
        shape=(topo.n, topo.n))
    return mat, keys[first], chosen


def _normaliza_od(od_pairs):
    """Mesma normalização de `assignment.aon_load` -> lista (o, d, fluxo)."""
    out = []
    if isinstance(od_pairs, dict):
        for key, val in od_pairs.items():
            if isinstance(key, (tuple, list)) and len(key) >= 2:
                out.append((key[0], key[1], float(val)))
        return out
    for item in od_pairs:
        if isinstance(item, (tuple, list)):
            if len(item) == 3:
                out.append((item[0], item[1], float(item[2])))
            elif len(item) == 2:
                if isinstance(item[0], (tuple, list)) and len(item[0]) >= 2:
                    out.append((item[0][0], item[0][1], float(item[1])))
                else:
                    out.append((item[0], item[1], 1.0))
    return out


def _resolver(zone_node):
    if zone_node is None:
        return lambda z: z
    if callable(zone_node):
        return zone_node
    if isinstance(zone_node, dict):
        return zone_node.get
    return lambda z: getattr(zone_node, 'get', lambda k: None)(z)


def _stats(allocated, unreachable, ignored):
    return {
        'allocated': allocated,
        'unreachable': unreachable,
        'ignored': ignored,
        'alocados': allocated,
        'inalcancaveis': unreachable,
        'ignorados': ignored,
    }


class ODPreparado(object):
    """Pares OD já classificados e convertidos em índices de nó do grafo.

    A classificação (normalizar, resolver zona -> nó, separar ignorados) é a
    parte em Python puro da carga AoN e não depende dos custos. Nos métodos
    iterativos (MSA, FW, CFW, BFW) ela é feita uma vez e reaproveitada.
    `aon_load` aceita este objeto no lugar de `od_pairs`.
    """

    def __init__(self, graph, od_pairs, zone_node=None):
        topo = _topologia(graph)
        node_index = topo.node_index
        resolve = _resolver(zone_node)
        self.num_arcs = topo.num_arcs

        by_origin = {}
        for o_zone, d_zone, flow in _normaliza_od(od_pairs):
            by_origin.setdefault(o_zone, []).append((d_zone, flow))

        ignored = 0
        orig_rows = []        # índice de nó de cada origem com pares válidos
        pair_row = []         # linha (posição em orig_rows) de cada par válido
        pair_dest = []        # índice de nó do destino
        pair_flow = []
        for o_zone, dest_list in by_origin.items():
            u = resolve(o_zone)
            ui = node_index.get(u) if u is not None else None
            if ui is None:
                ignored += len(dest_list)
                continue
            row = len(orig_rows)
            used = False
            for d_zone, flow in dest_list:
                if flow <= 0.0:
                    ignored += 1
                    continue
                v = resolve(d_zone)
                vi = node_index.get(v) if v is not None else None
                if vi is None or vi == ui:
                    ignored += 1
                    continue
                pair_row.append(row)
                pair_dest.append(vi)
                pair_flow.append(flow)
                used = True
            if used:
                orig_rows.append(ui)

        self.ignored = ignored
        self.orig_rows = np.asarray(orig_rows, dtype=np.int64)
        self.pair_row = np.asarray(pair_row, dtype=np.int64)
        self.pair_dest = np.asarray(pair_dest, dtype=np.int64)
        self.pair_flow = np.asarray(pair_flow, dtype=np.float64)

    def __bool__(self):
        return bool(self.pair_row.size or self.ignored)


def aon_load(graph, custos=None, od_pairs=None, zone_node=None):
    """Carga AoN equivalente a `assignment.aon_load`, com Dijkstra do SciPy.

    Args e Returns: idênticos a `assignment.aon_load`; `od_pairs` também pode
    ser um `ODPreparado` do mesmo grafo (então `zone_node` é ignorado).
    """
    if not DISPONIVEL:
        raise RuntimeError('numpy/SciPy indisponíveis; use assignment.aon_load.')

    if custos is not None:
        graph.update_costs(custos)  # valida tamanho e custo negativo

    num_arcs = len(graph.arcs)
    if not od_pairs:
        return [0.0] * num_arcs, _stats(0, 0, 0)

    od = od_pairs if isinstance(od_pairs, ODPreparado) else ODPreparado(
        graph, od_pairs, zone_node)
    if od.num_arcs != num_arcs:
        raise ValueError('ODPreparado montado para outro grafo.')

    flows = np.zeros(num_arcs, dtype=np.float64)
    if not od.orig_rows.size:
        return flows.tolist(), _stats(0, 0, od.ignored)

    topo = _topologia(graph)
    mat, keys_sorted, chosen = _matriz(topo, graph.costs)
    n = topo.n
    orig_rows, pair_row = od.orig_rows, od.pair_row

    allocated = 0
    unreachable = 0
    lote = max(1, _MAX_CELULAS // max(n, 1))

    # Os pares estão agrupados por linha (ordem de inserção), então cada lote
    # de origens corresponde a uma fatia contígua dos pares.
    limites = np.searchsorted(pair_row, np.arange(0, len(orig_rows) + lote, lote))
    for b, ini in enumerate(range(0, len(orig_rows), lote)):
        origens = orig_rows[ini:ini + lote]
        a, z = limites[b], limites[b + 1]
        rows = pair_row[a:z] - ini
        dests = od.pair_dest[a:z]
        mass = od.pair_flow[a:z]

        dist, pred = _cs_dijkstra(
            mat, directed=True, indices=origens, return_predecessors=True)

        ok = np.isfinite(dist[rows, dests])
        allocated += int(ok.sum())
        unreachable += int((~ok).sum())
        rows, dests, mass = rows[ok], dests[ok], mass[ok]

        # Sobe a árvore: em cada passo, todo destino/nó com massa credita o
        # arco que chega nele e passa a massa para o predecessor.
        chave = rows * n + dests
        while chave.size:
            chave, inv = np.unique(chave, return_inverse=True)
            mass = np.bincount(inv, weights=mass)
            r = chave // n
            v = chave - r * n
            ativo = v != origens[r]
            r, v, mass = r[ativo], v[ativo], mass[ativo]
            if not r.size:
                break
            p = pred[r, v].astype(np.int64)
            arco = chosen[np.searchsorted(keys_sorted, p * n + v)]
            flows += np.bincount(arco, weights=mass, minlength=num_arcs)
            chave = r * n + p

    return flows.tolist(), _stats(allocated, unreachable, od.ignored)
