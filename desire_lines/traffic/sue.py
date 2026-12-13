# coding=utf-8
"""Alocação estocástica por carregamento de Dial (SUE — passo A2).

Implementa o carregamento estocástico logit de Dial (1971) usando eficiência
definida pela **ordem de fechamento do Dijkstra** (A2): um arco ``(i, j)`` é
eficiente em relação à origem ``u`` se e somente se ``i`` fecha antes de ``j``
no Dijkstra a partir de ``u`` (``rank[i] < rank[j]``).

``assign_sue`` fecha o equilíbrio estocástico (SUE) por MSA (Sheffi & Powell,
1982) sobre o carregamento de Dial, com custos pela função de atraso por arco
(``vdf``, A1) e critério de parada pelo gap relativo de fluxo (ver
``assign_sue``).

Esse critério:
- coincide com o critério clássico ``r(i) < r(j)`` sempre que os custos são
  estritamente positivos;
- garante um grafo acíclico dirigido (DAG) em ordem topológica mesmo na
  presença de arcos ou ciclos de custo zero (por exemplo, conectores de
  centróide), sem bloquear o fluxo;
- permite acumular pesos em espaço logarítmico (log-sum-exp) na passada para
  frente e distribuir todos os destinos da mesma origem de uma só vez na
  passada para trás, sem overflow nem underflow para qualquer ``theta >= 0``.

Módulo em Python puro, sem dependências de bibliotecas de SIG.
"""

import heapq
import math

from . import progresso
from . import vdf

THETA_DEFAULT = 1.0
_INFINITY = float('inf')


def _normalizar_od(od_pairs):
    """Normaliza ``od_pairs`` em lista de ``(o_zone, d_zone, float(flow))``."""
    normalizados = []
    if isinstance(od_pairs, dict):
        for key, val in od_pairs.items():
            if isinstance(key, (tuple, list)) and len(key) >= 2:
                normalizados.append((key[0], key[1], float(val)))
    else:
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


def _resolver_no(zona, zone_node):
    """Resolve uma zona para nó do grafo segundo o mesmo contrato de ``aon_load``."""
    if zone_node is None:
        return zona
    if callable(zone_node):
        return zone_node(zona)
    if isinstance(zone_node, dict):
        return zone_node.get(zona)
    return getattr(zone_node, 'get', lambda _k: None)(zona)


def _dijkstra_fechamento(graph, origin, targets=None):
    """Executa Dijkstra a partir de ``origin`` devolvendo distâncias e ordem de fechamento.

    Usa tuplas ``(dist, seq, node)`` no heap para desempate determinístico
    (FIFO) e para evitar comparação direta entre nós de tipos heterogêneos
    (por exemplo tuplas ``(x, y)`` e nós virtuais de conector).

    Args:
        graph (Graph): Grafo direcionado de ``traffic/graph.py``.
        origin: Nó de origem pertencente ao grafo.
        targets (iterable | None): Nós de destino de interesse; quando
            informado, encerra assim que todos os alvos estiverem fechados.

    Returns:
        tuple: ``(dist, order, rank)``
            - ``dist`` (dict): ``{nó: menor custo desde origin}``.
            - ``order`` (list): Nós na ordem em que foram fechados
              (``order[0] == origin``).
            - ``rank`` (dict): ``{nó: índice em order}``.
    """
    pending = set(targets) if targets is not None else None
    if pending is not None:
        pending.discard(origin)

    adjacency = graph.adjacency
    arcs = graph.arcs
    costs = graph.costs

    dist = {origin: 0.0}
    order = []
    rank = {}
    seq = 0
    heap = [(0.0, seq, origin)]

    while heap:
        d, _seq, node = heapq.heappop(heap)
        if node in rank:
            continue
        rank[node] = len(order)
        order.append(node)

        if pending is not None:
            pending.discard(node)
            if not pending:
                break

        for arc_idx in adjacency[node]:
            nxt = arcs[arc_idx].to_node
            if nxt in rank:
                continue
            cand = d + costs[arc_idx]
            if cand < dist.get(nxt, _INFINITY):
                dist[nxt] = cand
                seq += 1
                heapq.heappush(heap, (cand, seq, nxt))

    return dist, order, rank


def _carregar_origem_dial(graph, dist, order, rank, node_flow, theta, flows):
    """Executa as passadas para frente e para trás do Dial para uma origem.

    Acumula diretamente em ``flows`` os fluxos de todos os destinos alcançáveis
    dessa origem (já somados em ``node_flow``).
    """
    k = len(order)
    log_w = [0.0] * k
    incoming = [[] for _ in range(k)]
    probs = [None] * k

    adjacency = graph.adjacency
    arcs = graph.arcs
    costs = graph.costs

    # Passada para frente: ordem crescente de fechamento do Dijkstra
    for r_i in range(k):
        if r_i > 0:
            inc = incoming[r_i]
            if len(inc) == 1:
                arc_idx, r_from, lw = inc[0]
                log_w[r_i] = lw
                probs[r_i] = [(arc_idx, r_from, 1.0)]
            else:
                max_lw = max(lw for _, _, lw in inc)
                rels = [math.exp(lw - max_lw) for _, _, lw in inc]
                sum_rel = sum(rels)
                log_w[r_i] = max_lw + math.log(sum_rel)
                probs[r_i] = [
                    (arc_idx, r_from, rel / sum_rel)
                    for (arc_idx, r_from, _), rel in zip(inc, rels)
                    if rel > 0.0
                ]
            incoming[r_i] = None

        u_node = order[r_i]
        du = dist[u_node]
        lwu = log_w[r_i]
        for arc_idx in adjacency[u_node]:
            v_node = arcs[arc_idx].to_node
            r_v = rank.get(v_node)
            if r_v is not None and r_i < r_v:
                delta = du + costs[arc_idx] - dist[v_node]
                if delta < 0.0:
                    delta = 0.0
                incoming[r_v].append((arc_idx, r_i, lwu - theta * delta))

    # Passada para trás: ordem decrescente de fechamento, todos os destinos juntos
    for r_j in range(k - 1, 0, -1):
        y = node_flow[r_j]
        if y == 0.0:
            continue
        for arc_idx, r_i, prob in probs[r_j]:
            f = y * prob
            flows[arc_idx] += f
            node_flow[r_i] += f


def dial_load(graph, custos=None, od_pairs=None, zone_node=None, theta=THETA_DEFAULT):
    """Executa uma passada estocástica de Dial (logit) sobre o grafo.

    Para cada nó de origem com demanda positiva, roda um único Dijkstra para
    obter distâncias mínimas e ordem de fechamento (A2), marca como eficientes
    os arcos ``(i, j)`` com ``rank[i] < rank[j]``, calcula os pesos em espaço
    logarítmico na passada para frente e carrega todos os destinos da origem de
    uma vez na passada para trás.

    Args:
        graph (Graph): Grafo direcionado de ``traffic/graph.py``.
        custos (dict | list | None): Custos correntes por arco para esta
            passada. Se informado, atualiza ``graph`` via ``update_costs``.
            Se None, usa ``graph.costs``.
        od_pairs (iterable | dict | None): Pares OD nos mesmos formatos aceitos
            por ``assignment.aon_load``:
            - tuplas ``(o_zone, d_zone, flow)``
            - tuplas ``((o_zone, d_zone), flow)``
            - dict ``{(o_zone, d_zone): flow}``
        zone_node (dict | callable | None): Mapeamento ``zone_id -> nó`` do
            grafo. Se None, assume que as zonas já são nós do grafo.
        theta (float): Parâmetro de dispersão logit ``theta >= 0`` (em
            ``1/custo``, padrão ``1.0``). Quanto maior ``theta``, mais
            concentrado no menor caminho (tende ao AoN); quando ``theta -> 0``,
            divide igualmente entre todas as rotas eficientes.

    Returns:
        tuple: ``(flows, stats)`` com o mesmo contrato de ``assignment.aon_load``:
            - ``flows`` (list[float]): Fluxo acumulado por arco, na mesma ordem
              de ``graph.arcs``.
            - ``stats`` (dict): ``{'allocated', 'unreachable', 'ignored',
              'alocados', 'inalcancaveis', 'ignorados'}``.

    Raises:
        ValueError: Se ``theta`` for negativo ou não finito, ou se ``custos``
            for inválido.
    """
    theta = float(theta)
    if not math.isfinite(theta) or theta < 0.0:
        raise ValueError(
            f"O parâmetro theta do carregamento de Dial deve ser finito e >= 0 "
            f"(recebido: {theta!r})."
        )

    if custos is not None:
        graph.update_costs(custos)

    num_arcs = len(graph.arcs)
    flows = [0.0] * num_arcs

    allocated = 0
    unreachable = 0
    ignored = 0

    if not od_pairs:
        stats = {
            'allocated': 0,
            'unreachable': 0,
            'ignored': 0,
            'alocados': 0,
            'inalcancaveis': 0,
            'ignorados': 0,
        }
        return flows, stats

    normalized_od = _normalizar_od(od_pairs)

    # Agrupa por nó de origem válido (1 Dijkstra + 1 par de passadas por origem)
    by_origin = {}
    for o_zone, d_zone, flow in normalized_od:
        u = _resolver_no(o_zone, zone_node)
        if u is None or not graph.has_node(u):
            ignored += 1
            continue
        if flow <= 0.0:
            ignored += 1
            continue
        v = _resolver_no(d_zone, zone_node)
        if v is None or not graph.has_node(v) or v == u:
            ignored += 1
            continue
        by_origin.setdefault(u, []).append((v, flow))

    for u, dest_list in by_origin.items():
        targets = {v for v, _ in dest_list}
        dist, order, rank = _dijkstra_fechamento(graph, u, targets=targets)

        node_flow = [0.0] * len(order)
        has_reachable = False
        for v, flow in dest_list:
            r_v = rank.get(v)
            if r_v is None:
                unreachable += 1
            else:
                node_flow[r_v] += flow
                allocated += 1
                has_reachable = True

        if has_reachable:
            _carregar_origem_dial(graph, dist, order, rank, node_flow, theta, flows)

    stats = {
        'allocated': allocated,
        'unreachable': unreachable,
        'ignored': ignored,
        'alocados': allocated,
        'inalcancaveis': unreachable,
        'ignorados': ignored,
    }
    return flows, stats


def assign_sue(
    graph,
    arcs=None,
    od_pairs=None,
    zone_node=None,
    max_iter=10,
    gap_tol=0.01,
    alpha=0.15,
    beta=4.0,
    theta=None,
    progress=None,
    registro=None,
):
    """Executa a alocação de Equilíbrio Estocástico (SUE) via Dial + MSA (A2).

    Itera o carregamento estocástico de Dial (`dial_load`) sobre tempos
    atualizados pela função de atraso por arco (VDF, A1) e acumula os fluxos
    pela MSA (Method of Successive Averages; Sheffi & Powell, 1982):
    ``x_{k+1} = x_k + (y_k - x_k) / k``, onde ``y_k = dial_load`` com custos
    VDF em ``x_k``. A iteração 1 é o carregamento de Dial em ``t0``.

    O critério de parada é o **gap relativo de fluxo** da SUE (A2):
    ``gap = Σ|y_k - x_k| / Σ x_k`` — a distância entre a carga estocástica
    corrente e os fluxos acumulados. É um gap de fluxo, diferente (e
    documentado como tal) do gap de Wardrop ``(Σ x·t - Σ y·t) / Σ x·t`` usado
    nos métodos determinísticos (MSA/FW/CFW/BFW): com θ grande a carga de
    Dial alterna entre rotas quase-ótimas e o gap de fluxo não vai a zero
    mesmo perto do equilíbrio estocástico.

    Args:
        graph (Graph): Grafo direcionado de ``traffic/graph.py``.
        arcs (list | None): Lista de arcos na mesma ordem do grafo. Se None, usa ``graph.arcs``.
        od_pairs (iterable | None): Pares OD com demandas (mesmos formatos de
            ``assignment.aon_load``).
        zone_node (dict | callable | None): Mapeamento de centróides para nós da rede.
        max_iter (int): Número máximo de iterações (padrão 10).
        gap_tol (float): Tolerância de parada para o gap relativo de fluxo (padrão 0.01).
        alpha (float): Parâmetro alpha global do BPR (padrão 0.15).
        beta (float): Parâmetro beta global do BPR (padrão 4.0).
        theta (float | None): Parâmetro de dispersão logit em 1/min, ``> 0``.
            Se None, usa ``THETA_DEFAULT`` (1.0).
        progress (callable | None): Se informado, chamado como ``progress(iter, max_iter)``
            a cada iteração.
        registro (dict | None): Não suportado — o SUE não mantém pesos por
            carga AoN (insumo do ODME e do select-link); informar um dict
            levanta ``ValueError``.

    Returns:
        tuple: (flows, historico, stats) — mesmo contrato da D10:
            - flows (list): Fluxos equilibrados por arco.
            - historico (list): Dicionários por iteração com ``{'iter', 'max_diff', 'gap'}``.
            - stats (dict): Contadores da última carga, mais ``'gap'``,
              ``'method'``/``'metodo'`` = ``'sue'``, ``'iterations'``/
              ``'iteracoes'``, ``'theta'`` (o θ efetivamente usado) e
              ``'theta_origem'`` (``'padrao'`` se ``theta is None`` na entrada,
              senão ``'usuario'``).

    Raises:
        ValueError: Se ``theta`` não for um número finito e ``> 0``, ou se
            ``registro`` for informado.
    """
    if registro is not None:
        raise ValueError(
            "O método SUE não suporta `registro` (pesos por carga AoN): "
            "ODME e select-link não aceitam SUE."
        )

    if theta is None:
        theta_origem = 'padrao'
        theta = THETA_DEFAULT
    else:
        theta_origem = 'usuario'
        try:
            theta = float(theta)
        except (TypeError, ValueError):
            theta = None
    if theta is None or not math.isfinite(theta) or theta <= 0.0:
        raise ValueError(
            f"O parâmetro theta do SUE deve ser finito e > 0 "
            f"(recebido: {theta!r})."
        )

    if arcs is None:
        arcs = graph.arcs

    num_arcs = len(arcs)
    t0_costs = [float(arc.t0) for arc in arcs]
    capacities = [float(arc.capacity) for arc in arcs]
    specs = vdf.especificacoes(arcs, alpha=alpha, beta=beta)

    # Iteração 1: Dial em t0
    v_current, last_stats = dial_load(
        graph, custos=t0_costs, od_pairs=od_pairs, zone_node=zone_node,
        theta=theta,
    )
    historico = [{'iter': 1, 'max_diff': 0.0, 'gap': None}]

    progresso.notificar(progress, 1, max_iter, gap=None)

    for k in range(2, max_iter + 1):
        # 1. Calcula tempos correntes (VDF por arco) com v_current
        current_times = [
            vdf.tempo(specs[i], t0_costs[i], v_current[i], capacities[i])
            for i in range(num_arcs)
        ]

        # 2. Carrega fluxo auxiliar (Dial) sobre os tempos correntes
        f_aux, last_stats = dial_load(
            graph, custos=current_times, od_pairs=od_pairs, zone_node=zone_node,
            theta=theta,
        )

        # 3. Gap relativo de fluxo (A2): Σ|y_k - x_k| / Σ x_k
        sum_abs = sum(abs(f_aux[i] - v_current[i]) for i in range(num_arcs))
        sum_x = sum(v_current)
        gap = sum_abs / sum_x if sum_x > 0.0 else 0.0

        # 4. Atualiza fluxos via MSA: x_{k+1} = x_k + (y_k - x_k) / k
        step_size = 1.0 / float(k)
        v_next = [
            v_current[i] + step_size * (f_aux[i] - v_current[i])
            for i in range(num_arcs)
        ]

        max_diff = max(
            (abs(v_next[i] - v_current[i]) for i in range(num_arcs)), default=0.0
        )

        historico.append({'iter': k, 'max_diff': max_diff, 'gap': gap})

        v_current = v_next

        progresso.notificar(progress, k, max_iter, gap=gap)

        if 0.0 <= gap <= gap_tol:
            break

    stats = dict(last_stats)
    stats['gap'] = historico[-1]['gap']
    stats['method'] = 'sue'
    stats['metodo'] = 'sue'
    stats['iterations'] = len(historico)
    stats['iteracoes'] = len(historico)
    stats['theta'] = theta
    stats['theta_origem'] = theta_origem

    return v_current, historico, stats


__all__ = ['THETA_DEFAULT', 'dial_load', 'assign_sue']
