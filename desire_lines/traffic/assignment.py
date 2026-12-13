# coding=utf-8
"""Módulo de alocação de tráfego em rodovias (D3, D4, D8, D10).

Implementa as funções de alocação de tráfego (BPR, AoN, MSA, Frank-Wolfe e suas
variantes conjugada e biconjugada; o equilíbrio estocástico SUE, de Dial + MSA,
vem de `sue.assign_sue` e é despachado por `assign`).

O custo por arco vem da função de atraso escolhida por arco (A1,
`vdf.especificacoes`/`vdf.tempo`/`vdf.derivada`); BPR é o padrão.
"""

import math

from . import vdf
from .sue import assign_sue
from . import aon_csgraph

# Motor da carga AoN: 'scipy' (padrão; usa aon_csgraph quando numpy/SciPy
# estiverem disponíveis e cai automaticamente no Python puro caso contrário)
# ou 'python' (heapq, em Python puro).
AON_MOTOR = 'scipy'


def motor_aon_efetivo():
    """Retorna o motor AoN efetivamente usado: `'scipy'` ou `'python'`.

    Devolve `'scipy'` quando `AON_MOTOR == 'scipy'` e numpy/SciPy estão
    disponíveis (`aon_csgraph.DISPONIVEL`); caso contrário, `'python'`.
    """
    if AON_MOTOR == 'scipy' and aon_csgraph.DISPONIVEL:
        return 'scipy'
    return 'python'


def bpr_time(t0, v, c, alpha=0.15, beta=4.0):
    """Calcula o tempo de viagem BPR (Bureau of Public Roads) para um arco.

    Fórmula: t = t0 * (1 + alpha * (v / c) ** beta)

    Args:
        t0 (float): Tempo de viagem a fluxo livre em minutos.
        v (float): Volume/fluxo alocado no arco (veíc/h).
        c (float): Capacidade do arco (veíc/h).
        alpha (float): Parâmetro alpha do BPR (padrão 0.15).
        beta (float): Parâmetro beta do BPR (padrão 4.0).

    Returns:
        float: Tempo de viagem ajustado pelo congestionamento.
    """
    t0 = float(t0)
    v = float(v)
    c = float(c)
    alpha = float(alpha)
    beta = float(beta)

    if v <= 0.0:
        return t0

    if c <= 0.0:
        # Quando a capacidade é <= 0 e v > 0, trata a capacidade com um valor mínimo positivo
        # para evitar divisão por zero, resultando em penalização alta e definida.
        c = 1e-6

    return t0 * (1.0 + alpha * ((v / c) ** beta))


def _bpr_coeffs(arcs, alpha=0.15, beta=4.0):
    """Extrai os coeficientes (alpha, beta) do BPR por arco (D4).

    Para cada arco, usa `arc.params.get('bpr_alpha')` e `'bpr_beta'` quando presentes,
    senão recorre aos argumentos `alpha` e `beta` (arcos com `params={}` usam o global).

    Args:
        arcs (iterable): Coleção de arcos (`network.Arc` ou compatíveis).
        alpha (float): Valor global padrão de alpha (padrão 0.15).
        beta (float): Valor global padrão de beta (padrão 4.0).

    Returns:
        tuple: (alphas, betas) como listas de floats na mesma ordem de `arcs`.
    """
    g_alpha = 0.15 if alpha is None else float(alpha)
    g_beta = 4.0 if beta is None else float(beta)

    alphas = []
    betas = []
    for arc in arcs:
        params = getattr(arc, 'params', None) or {}
        a = params.get('bpr_alpha')
        b = params.get('bpr_beta')
        try:
            a_val = float(a) if a is not None else g_alpha
        except (ValueError, TypeError):
            a_val = g_alpha
        try:
            b_val = float(b) if b is not None else g_beta
        except (ValueError, TypeError):
            b_val = g_beta
        alphas.append(a_val)
        betas.append(b_val)
    return alphas, betas



def _prepara_od(graph, od_pairs, zone_node):
    """Com o motor SciPy, classifica os pares OD uma vez para todas as iterações.

    O Dijkstra compilado deixa a classificação dos pares (Python puro) como o
    maior custo de cada carga AoN; preparar antes do laço evita repeti-la.
    """
    if motor_aon_efetivo() == 'scipy' and od_pairs:
        return aon_csgraph.ODPreparado(graph, od_pairs, zone_node)
    return od_pairs

def aon_load(graph, custos=None, od_pairs=None, zone_node=None):
    """Executa uma passada All-or-Nothing (AoN) sobre o grafo com os custos dados.

    Para cada par Origem-Destino, encontra o caminho mínimo pelo Dijkstra no grafo e
    carrega 100% do fluxo do par sobre os arcos do caminho mínimo (D4, D10).

    Args:
        graph (Graph): Grafo direcionado de `traffic/graph.py`.
        custos (dict | list | None): Custos correntes por arco para esta passada.
            Se informado, atualiza os custos no `graph`. Se None, usa `graph.costs`.
        od_pairs (iterable | None): Lista ou iterável de pares OD. Aceita:
            - tuplas `(o_zone, d_zone, flow)`
            - tuplas `((o_zone, d_zone), flow)`
            - dict `{(o_zone, d_zone): flow}`
        zone_node (dict | callable | None): Mapeamento `zone_id -> nó` de
            `network.anchor_centroids` — o nó virtual
            `(network.CONNECTOR_LINK_ID, zone_id)`, de onde o Dijkstra parte
            pelo conector. Se None ou se a zona não constar no
            dicionário/mapeamento, assume que `o_zone` e `d_zone` já são nós
            do grafo.

    Returns:
        tuple: (flows, stats)
            flows (list): Lista de floats com o fluxo acumulado por arco, na mesma
                ordem de `graph.arcs`.
            stats (dict): Contadores dos pares OD:
                - `'allocated'`: pares com rota encontrada e fluxo alocado.
                - `'unreachable'`: pares com nó de origem e destino na rede, mas sem rota.
                - `'ignored'`: pares com fluxo <= 0, origem == destino ou sem nó na rede.
    """
    if motor_aon_efetivo() == 'scipy':
        return aon_csgraph.aon_load(
            graph, custos=custos, od_pairs=od_pairs, zone_node=zone_node)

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

    # Normaliza od_pairs em uma lista de (o_zone, d_zone, flow)
    normalized_od = []
    if isinstance(od_pairs, dict):
        for key, val in od_pairs.items():
            if isinstance(key, (tuple, list)) and len(key) >= 2:
                normalized_od.append((key[0], key[1], float(val)))
    else:
        for item in od_pairs:
            if isinstance(item, (tuple, list)):
                if len(item) == 3:
                    normalized_od.append((item[0], item[1], float(item[2])))
                elif len(item) == 2:
                    if isinstance(item[0], (tuple, list)) and len(item[0]) >= 2:
                        normalized_od.append((item[0][0], item[0][1], float(item[1])))
                    else:
                        normalized_od.append((item[0], item[1], 1.0))

    # Função auxiliar para resolver nó da zona
    def resolve_node(z):
        if zone_node is None:
            return z
        if callable(zone_node):
            return zone_node(z)
        if isinstance(zone_node, dict):
            return zone_node.get(z)
        return getattr(zone_node, 'get', lambda k: None)(z)

    # Agrupa por origem para rodar 1 Dijkstra por origem (D4)
    by_origin = {}
    for o_zone, d_zone, flow in normalized_od:
        by_origin.setdefault(o_zone, []).append((d_zone, flow))

    for o_zone, dest_list in by_origin.items():
        u = resolve_node(o_zone)
        if u is None or not graph.has_node(u):
            ignored += len(dest_list)
            continue

        # Coleta destinos válidos que pertencem ao grafo
        valid_dest_nodes = set()
        for d_zone, flow in dest_list:
            if flow <= 0.0:
                continue
            v = resolve_node(d_zone)
            if v is not None and graph.has_node(v) and v != u:
                valid_dest_nodes.add(v)

        # Se houver alvos válidos, roda Dijkstra de u até fechar todos os alvos
        dist, pred_arc = graph.shortest_paths(u, targets=valid_dest_nodes) if valid_dest_nodes else ({}, {})

        for d_zone, flow in dest_list:
            if flow <= 0.0:
                ignored += 1
                continue

            v = resolve_node(d_zone)
            if v is None or not graph.has_node(v) or v == u:
                ignored += 1
                continue

            path = graph.path_arcs(pred_arc, v, origin=u)
            if path is None:
                unreachable += 1
            else:
                for arc in path:
                    idx = graph.index_of(arc.arc_id)
                    flows[idx] += flow
                allocated += 1

    stats = {
        'allocated': allocated,
        'unreachable': unreachable,
        'ignored': ignored,
        'alocados': allocated,
        'inalcancaveis': unreachable,
        'ignorados': ignored,
    }
    return flows, stats


def _comb(*termos):
    """Combinação linear Σ c·w de vetores de pesos por iteração (D2).

    `termos` são pares `(c, w)`; vetores mais curtos valem 0 nas posições que faltam.
    """
    n = max(len(w) for _, w in termos)
    out = [0.0] * n
    for c, w in termos:
        for j, val in enumerate(w):
            out[j] += c * val
    return out


def _unit(j, n):
    """Vetor de pesos com 1 na carga AoN `j` e 0 nas demais (n posições)."""
    w = [0.0] * n
    w[j] = 1.0
    return w


def _grava_registro(registro, custos, pesos):
    """Preenche o `registro` (D2) com as cópias dos custos e os pesos por carga AoN."""
    registro['custos'] = [list(c) for c in custos]
    registro['pesos'] = list(pesos) + [0.0] * (len(custos) - len(pesos))


def assign_aon(graph, arcs=None, od_pairs=None, zone_node=None, progress=None, registro=None):
    """Executa a alocação All-or-Nothing (AoN) sobre a rede.

    Uma passada sobre os custos de fluxo livre (t0). Todo o fluxo de cada par OD
    vai pelo menor caminho, sem realimentar congestionamento.

    Args:
        graph (Graph): Grafo direcionado de `traffic/graph.py`.
        arcs (list | None): Lista de arcos na mesma ordem do grafo. Se None, usa `graph.arcs`.
        od_pairs (iterable | None): Pares OD com demandas.
        zone_node (dict | callable | None): Mapeamento de centróides para nós da rede.
        progress (callable | None): Se informado, chamado como `progress(iter, max_iter)`.
        registro (dict | None): Se for um dict, recebe `'custos'` (vetores de custo de
            cada carga AoN) e `'pesos'` (Σ pesos == 1, fluxos = Σ pesos·AoN(custos)) (D2).

    Returns:
        tuple: (flows, historico, stats)
            - flows (list): Lista de floats com os fluxos por arco.
            - historico (list): Lista com dicionário de status da iteração.
            - stats (dict): Estatísticas acumuladas da alocação.
    """
    if arcs is None:
        arcs = graph.arcs

    t0_costs = [float(arc.t0) for arc in arcs]
    flows, stats = aon_load(graph, custos=t0_costs, od_pairs=od_pairs, zone_node=zone_node)

    if callable(progress):
        progress(1, 1)

    if registro is not None:
        _grava_registro(registro, [t0_costs], [1.0])

    historico = [{'iter': 1, 'max_diff': 0.0, 'gap': None}]
    stats = dict(stats)
    stats['gap'] = None
    stats['method'] = 'aon'
    stats['metodo'] = 'aon'
    stats['iterations'] = 1
    stats['iteracoes'] = 1

    return flows, historico, stats


def assign_msa(
    graph,
    arcs=None,
    od_pairs=None,
    zone_node=None,
    max_iter=10,
    gap_tol=0.01,
    alpha=0.15,
    beta=4.0,
    progress=None,
    registro=None,
):
    """Executa a alocação de Equilíbrio via MSA (Method of Successive Averages) + BPR.

    Itera AoN sobre custos atualizados pela relação fluxo/capacidade (BPR),
    distribuindo o tráfego entre rotas concorrentes.

    Args:
        graph (Graph): Grafo direcionado.
        arcs (list | None): Lista de arcos na mesma ordem do grafo. Se None, usa `graph.arcs`.
        od_pairs (iterable | None): Pares OD com demandas.
        zone_node (dict | callable | None): Mapeamento de centróides para nós da rede.
        max_iter (int): Número máximo de iterações (padrão 10).
        gap_tol (float): Tolerância de parada para o gap relativo (padrão 0.01).
        alpha (float): Parâmetro alpha do BPR (padrão 0.15).
        beta (float): Parâmetro beta do BPR (padrão 4.0).
        progress (callable | None): Se informado, chamado como `progress(iter, max_iter)`
            a cada iteração.
        registro (dict | None): Ver `assign_aon` (D2).

    Returns:
        tuple: (flows, historico, stats)
            - flows (list): Lista de floats com os fluxos equilibrados por arco.
            - historico (list): Dicionários por iteração com {'iter', 'max_diff', 'gap'}.
            - stats (dict): Estatísticas da última iteração.
    """
    if arcs is None:
        arcs = graph.arcs
    od_pairs = _prepara_od(graph, od_pairs, zone_node)

    num_arcs = len(arcs)
    t0_costs = [float(arc.t0) for arc in arcs]
    capacities = [float(arc.capacity) for arc in arcs]
    specs = vdf.especificacoes(arcs, alpha=alpha, beta=beta)

    # Iteração 1: AoN em t0
    v_current, last_stats = aon_load(
        graph, custos=t0_costs, od_pairs=od_pairs, zone_node=zone_node
    )
    historico = [{'iter': 1, 'max_diff': 0.0, 'gap': None}]
    if registro is not None:
        reg_custos = [list(t0_costs)]
        w_v = [1.0]

    if callable(progress):
        progress(1, max_iter)

    for k in range(2, max_iter + 1):
        # 1. Calcula tempos correntes (VDF por arco) com v_current
        current_times = [
            vdf.tempo(specs[i], t0_costs[i], v_current[i], capacities[i])
            for i in range(num_arcs)
        ]

        # 2. Carrega fluxo auxiliar (AoN) sobre os tempos correntes
        f_aux, last_stats = aon_load(
            graph, custos=current_times, od_pairs=od_pairs, zone_node=zone_node
        )

        # 3. Atualiza fluxos via MSA: V_k = V_{k-1} + (F_k - V_{k-1}) / k
        step_size = 1.0 / float(k)
        v_next = [
            v_current[i] + step_size * (f_aux[i] - v_current[i])
            for i in range(num_arcs)
        ]
        if registro is not None:
            reg_custos.append(list(current_times))
            w_f = _unit(len(reg_custos) - 1, len(reg_custos))
            w_v = _comb((1.0 - step_size, w_v), (step_size, w_f))

        # 4. Métricas de convergência
        max_diff = max(
            (abs(v_next[i] - v_current[i]) for i in range(num_arcs)), default=0.0
        )

        sum_v_t = sum(v_current[i] * current_times[i] for i in range(num_arcs))
        sum_f_t = sum(f_aux[i] * current_times[i] for i in range(num_arcs))
        gap = (sum_v_t - sum_f_t) / sum_v_t if sum_v_t > 0.0 else 0.0

        historico.append({'iter': k, 'max_diff': max_diff, 'gap': gap})

        v_current = v_next

        if callable(progress):
            progress(k, max_iter)

        if gap is not None and 0.0 <= gap <= gap_tol:
            break

    if registro is not None:
        _grava_registro(registro, reg_custos, w_v)

    stats = dict(last_stats)
    stats['gap'] = historico[-1]['gap']
    stats['method'] = 'msa'
    stats['metodo'] = 'msa'
    stats['iterations'] = len(historico)
    stats['iteracoes'] = len(historico)

    return v_current, historico, stats


def _beckmann_derivative(lam, v, y, t0_costs, capacities, specs):
    """Calcula a derivada da função de Beckmann ao longo da direção (y - v).

    d/dλ Σ ∫_0^{v_a + λ(y_a - v_a)} t_a(w) dw = Σ t_a(v_a + λ(y_a - v_a)) · (y_a - v_a)

    `specs` é a sequência de especificações VDF por arco (`vdf.especificacoes`).
    """
    total = 0.0
    for i in range(len(v)):
        diff = y[i] - v[i]
        if diff == 0.0:
            continue
        v_lam = v[i] + lam * diff
        t_lam = vdf.tempo(specs[i], t0_costs[i], v_lam, capacities[i])
        total += t_lam * diff
    return total


def _line_search_fw(v, y, t0_costs, capacities, specs, max_evals=30):
    """Busca linear por bisseção de λ ∈ [0, 1] na derivada da função de Beckmann (D3).

    Como todas as funções de atraso (`vdf`) são não-decrescentes em relação ao
    volume, a derivada é monotonicamente não-decrescente em λ.
    """
    d0 = _beckmann_derivative(0.0, v, y, t0_costs, capacities, specs=specs)
    if d0 >= 0.0:
        return 0.0
    d1 = _beckmann_derivative(1.0, v, y, t0_costs, capacities, specs=specs)
    if d1 <= 0.0:
        return 1.0

    low = 0.0
    high = 1.0
    for _ in range(max_evals):
        mid = (low + high) * 0.5
        d_mid = _beckmann_derivative(mid, v, y, t0_costs, capacities, specs=specs)
        if d_mid < 0.0:
            low = mid
        else:
            high = mid
    return (low + high) * 0.5


def assign_fw(
    graph,
    arcs=None,
    od_pairs=None,
    zone_node=None,
    max_iter=10,
    gap_tol=0.01,
    alpha=0.15,
    beta=4.0,
    progress=None,
    registro=None,
):
    """Executa a alocação de Equilíbrio via Frank-Wolfe (FW) + BPR (D3).

    Iteração: AoN em t0 -> a cada k: tempos BPR em v, AoN auxiliar y, gap relativo
    (mesma fórmula do MSA), para se 0 <= gap <= gap_tol; senão busca linear por
    bisseção de λ ∈ [0, 1] na derivada da função de Beckmann (30 bisseções),
    v ← v + λ(y - v).

    Args:
        graph (Graph): Grafo direcionado.
        arcs (list | None): Lista de arcos na mesma ordem do grafo. Se None, usa `graph.arcs`.
        od_pairs (iterable | None): Pares OD com demandas.
        zone_node (dict | callable | None): Mapeamento de centróides para nós da rede.
        max_iter (int): Número máximo de iterações (padrão 10).
        gap_tol (float): Tolerância de parada para o gap relativo (padrão 0.01).
        alpha (float): Parâmetro alpha do BPR (padrão 0.15).
        beta (float): Parâmetro beta do BPR (padrão 4.0).
        progress (callable | None): Se informado, chamado como `progress(iter, max_iter)`
            a cada iteração.
        registro (dict | None): Ver `assign_aon` (D2).

    Returns:
        tuple: (flows, historico, stats)
            - flows (list): Lista de floats com os fluxos equilibrados por arco.
            - historico (list): Dicionários por iteração com {'iter', 'max_diff', 'gap'}.
            - stats (dict): Estatísticas da última iteração.
    """
    if arcs is None:
        arcs = graph.arcs
    od_pairs = _prepara_od(graph, od_pairs, zone_node)

    num_arcs = len(arcs)
    t0_costs = [float(arc.t0) for arc in arcs]
    capacities = [float(arc.capacity) for arc in arcs]
    specs = vdf.especificacoes(arcs, alpha=alpha, beta=beta)

    # Iteração 1: AoN em t0
    v_current, last_stats = aon_load(
        graph, custos=t0_costs, od_pairs=od_pairs, zone_node=zone_node
    )
    historico = [{'iter': 1, 'max_diff': 0.0, 'gap': None}]
    if registro is not None:
        reg_custos = [list(t0_costs)]
        w_v = [1.0]

    if callable(progress):
        progress(1, max_iter)

    for k in range(2, max_iter + 1):
        # 1. Calcula tempos correntes (VDF por arco) com v_current
        current_times = [
            vdf.tempo(specs[i], t0_costs[i], v_current[i], capacities[i])
            for i in range(num_arcs)
        ]

        # 2. Carrega fluxo auxiliar (AoN) sobre os tempos correntes
        f_aux, last_stats = aon_load(
            graph, custos=current_times, od_pairs=od_pairs, zone_node=zone_node
        )
        if registro is not None:
            reg_custos.append(list(current_times))

        # 3. Gap relativo (mesma fórmula do MSA)
        sum_v_t = sum(v_current[i] * current_times[i] for i in range(num_arcs))
        sum_f_t = sum(f_aux[i] * current_times[i] for i in range(num_arcs))
        gap = (sum_v_t - sum_f_t) / sum_v_t if sum_v_t > 0.0 else 0.0

        if gap is not None and 0.0 <= gap <= gap_tol:
            historico.append({'iter': k, 'max_diff': 0.0, 'gap': gap,
                              'passo': 0.0, 'direcao': 'fw'})
            if callable(progress):
                progress(k, max_iter)
            break

        # 4. Busca linear por bisseção de lambda em [0, 1] (30 bisseções)
        lam = _line_search_fw(
            v_current, f_aux, t0_costs, capacities, specs=specs, max_evals=30
        )
        v_next = [
            v_current[i] + lam * (f_aux[i] - v_current[i])
            for i in range(num_arcs)
        ]
        if registro is not None:
            w_f = _unit(len(reg_custos) - 1, len(reg_custos))
            w_v = _comb((1.0 - lam, w_v), (lam, w_f))

        max_diff = max(
            (abs(v_next[i] - v_current[i]) for i in range(num_arcs)), default=0.0
        )
        historico.append({'iter': k, 'max_diff': max_diff, 'gap': gap,
                          'passo': lam, 'direcao': 'fw'})

        v_current = v_next

        if callable(progress):
            progress(k, max_iter)

    if registro is not None:
        _grava_registro(registro, reg_custos, w_v)

    stats = dict(last_stats)
    stats['gap'] = historico[-1]['gap']
    stats['method'] = 'fw'
    stats['metodo'] = 'fw'
    stats['iterations'] = len(historico)
    stats['iteracoes'] = len(historico)

    return v_current, historico, stats


def _bpr_derivative(t0, v, c, alpha=0.15, beta=4.0):
    """Derivada do tempo BPR em relação ao fluxo: t0·α·β·v^(β−1)/c^β.

    Vale 0 se v <= 0 ou beta == 0. Com c <= 0 usa o mesmo valor mínimo
    (1e-6) de `bpr_time`.
    """
    t0 = float(t0)
    v = float(v)
    c = float(c)
    alpha = float(alpha)
    beta = float(beta)
    if v <= 0.0 or beta == 0.0:
        return 0.0
    if c <= 0.0:
        c = 1e-6
    return t0 * alpha * beta * (v ** (beta - 1.0)) / (c ** beta)


def _h_dot(h, u, w):
    """Produto interno ponderado ⟨u, w⟩_H = Σ H_a·u_a·w_a."""
    return sum(h[i] * u[i] * w[i] for i in range(len(h)))


CFW_ALPHA_MAX = 0.99999
RESTART_LAMBDA = 1.0 - 1e-6


def _cfw_alpha(x, y, s_prev, h):
    """Coeficiente α do CFW (Mitradjieva e Lindberg, 2013).

    num = ⟨s_prev − x, y − x⟩_H; den = ⟨s_prev − x, y − s_prev⟩_H.
    Com den == 0 devolve 0; senão num/den limitado a [0, 0,99999].
    """
    n = len(x)
    d_prev = [s_prev[i] - x[i] for i in range(n)]
    num = _h_dot(h, d_prev, [y[i] - x[i] for i in range(n)])
    den = _h_dot(h, d_prev, [y[i] - s_prev[i] for i in range(n)])
    if den == 0.0:
        return 0.0
    return min(max(num / den, 0.0), CFW_ALPHA_MAX)


def _bfw_coefs(x, y, s, s_prev, lam, h):
    """Coeficientes (β0, β1, β2) do BFW; a nova direção é β0·y + β1·s + β2·s_prev.

    `s` é a direção-alvo mais recente, `s_prev` a anterior e `lam` o passo
    da iteração anterior (precisa ser < 1 − 1e-6).
    """
    n = len(x)
    dx = [lam * s[i] + (1.0 - lam) * s_prev[i] - x[i] for i in range(n)]
    dy = [y[i] - x[i] for i in range(n)]
    dz = [s[i] - x[i] for i in range(n)]
    dw = [s_prev[i] - s[i] for i in range(n)]

    den_mu = _h_dot(h, dx, dw)
    mu = -_h_dot(h, dx, dy) / den_mu if den_mu != 0.0 else 0.0
    mu = max(0.0, mu)

    den_nu = _h_dot(h, dz, dz)
    nu = (-_h_dot(h, dz, dy) / den_nu + mu * lam / (1.0 - lam)) if den_nu != 0.0 else 0.0
    nu = max(0.0, nu)

    b0 = 1.0 / (1.0 + mu + nu)
    return b0, nu * b0, mu * b0


def _assign_conjugado(
    graph,
    arcs,
    od_pairs,
    zone_node,
    max_iter,
    gap_tol,
    alpha,
    beta,
    progress,
    bi,
    registro=None,
):
    """Núcleo comum do CFW (bi=False) e do BFW (bi=True).

    Sequência: iteração 2 = FW; iteração 3 = CFW; do BFW, da 4 em diante, BFW.
    Reinício: se a busca linear devolve λ == 0 numa direção conjugada, refaz
    a iteração com s = y (FW) e a seguinte volta a ser CFW; no BFW, se o λ
    anterior >= 1 − 1e-6 usa-se CFW naquela iteração.

    Com `registro` (D2), x, s e s_prev carregam também vetores de pesos sobre as
    cargas AoN e recebem as mesmas combinações lineares que os fluxos.
    """
    if arcs is None:
        arcs = graph.arcs
    od_pairs = _prepara_od(graph, od_pairs, zone_node)

    num_arcs = len(arcs)
    t0_costs = [float(arc.t0) for arc in arcs]
    capacities = [float(arc.capacity) for arc in arcs]
    specs = vdf.especificacoes(arcs, alpha=alpha, beta=beta)
    nome = 'bfw' if bi else 'cfw'

    x, last_stats = aon_load(
        graph, custos=t0_costs, od_pairs=od_pairs, zone_node=zone_node
    )
    historico = [{'iter': 1, 'max_diff': 0.0, 'gap': None}]
    if registro is not None:
        reg_custos = [list(t0_costs)]
        w_x = [1.0]
        w_s = None
        w_sp = None

    if callable(progress):
        progress(1, max_iter)

    s = None          # direção-alvo mais recente
    s_prev = None     # a anterior
    lam_prev = 0.0
    so_cfw = False    # True: a próxima iteração conjugada deve ser CFW

    for k in range(2, max_iter + 1):
        times = [
            vdf.tempo(specs[i], t0_costs[i], x[i], capacities[i])
            for i in range(num_arcs)
        ]
        y, last_stats = aon_load(
            graph, custos=times, od_pairs=od_pairs, zone_node=zone_node
        )
        if registro is not None:
            reg_custos.append(list(times))
            w_y = _unit(len(reg_custos) - 1, len(reg_custos))

        sum_x_t = sum(x[i] * times[i] for i in range(num_arcs))
        sum_y_t = sum(y[i] * times[i] for i in range(num_arcs))
        gap = (sum_x_t - sum_y_t) / sum_x_t if sum_x_t > 0.0 else 0.0

        if 0.0 <= gap <= gap_tol:
            historico.append({'iter': k, 'max_diff': 0.0, 'gap': gap,
                              'passo': 0.0, 'direcao': 'fw'})
            if callable(progress):
                progress(k, max_iter)
            break

        # Direção-alvo desta iteração
        if s is None:
            direcao = 'fw'
            novo = list(y)
            if registro is not None:
                w_novo = w_y
        else:
            h = [
                vdf.derivada(specs[i], t0_costs[i], x[i], capacities[i])
                for i in range(num_arcs)
            ]
            usa_bfw = bi and s_prev is not None and not so_cfw and lam_prev < RESTART_LAMBDA
            if usa_bfw:
                direcao = 'bfw'
                b0, b1, b2 = _bfw_coefs(x, y, s, s_prev, lam_prev, h)
                novo = [b0 * y[i] + b1 * s[i] + b2 * s_prev[i] for i in range(num_arcs)]
                if registro is not None:
                    w_novo = _comb((b0, w_y), (b1, w_s), (b2, w_sp))
            else:
                direcao = 'cfw'
                a = _cfw_alpha(x, y, s, h)
                novo = [a * s[i] + (1.0 - a) * y[i] for i in range(num_arcs)]
                if registro is not None:
                    w_novo = _comb((a, w_s), (1.0 - a, w_y))

        lam = _line_search_fw(
            x, novo, t0_costs, capacities, specs=specs, max_evals=30
        )
        reinicio = False
        if lam == 0.0 and direcao != 'fw':
            # Reinício: refaz a iteração com a direção FW
            direcao = 'fw'
            novo = list(y)
            lam = _line_search_fw(
                x, novo, t0_costs, capacities, specs=specs, max_evals=30
            )
            reinicio = True
            if registro is not None:
                w_novo = w_y

        x_next = [x[i] + lam * (novo[i] - x[i]) for i in range(num_arcs)]
        max_diff = max((abs(x_next[i] - x[i]) for i in range(num_arcs)), default=0.0)
        historico.append({'iter': k, 'max_diff': max_diff, 'gap': gap,
                          'passo': lam, 'direcao': direcao})

        s_prev = s
        s = novo
        so_cfw = reinicio
        lam_prev = lam
        x = x_next
        if registro is not None:
            w_x = _comb((1.0 - lam, w_x), (lam, w_novo))
            w_sp = w_s
            w_s = w_novo

        if callable(progress):
            progress(k, max_iter)

    if registro is not None:
        _grava_registro(registro, reg_custos, w_x)

    stats = dict(last_stats)
    stats['gap'] = historico[-1]['gap']
    stats['method'] = nome
    stats['metodo'] = nome
    stats['iterations'] = len(historico)
    stats['iteracoes'] = len(historico)

    return x, historico, stats


def assign_cfw(
    graph,
    arcs=None,
    od_pairs=None,
    zone_node=None,
    max_iter=10,
    gap_tol=0.01,
    alpha=0.15,
    beta=4.0,
    progress=None,
    registro=None,
):
    """Alocação de Equilíbrio via Frank-Wolfe conjugado (CFW) + BPR.

    Mesma assinatura e mesmo retorno de `assign_fw`; o `historico` traz também
    `'passo'` (λ) e `'direcao'` ('fw' | 'cfw'). Ver `_assign_conjugado`.
    """
    return _assign_conjugado(
        graph, arcs, od_pairs, zone_node, max_iter, gap_tol, alpha, beta, progress, bi=False,
        registro=registro,
    )


def assign_bfw(
    graph,
    arcs=None,
    od_pairs=None,
    zone_node=None,
    max_iter=10,
    gap_tol=0.01,
    alpha=0.15,
    beta=4.0,
    progress=None,
    registro=None,
):
    """Alocação de Equilíbrio via Frank-Wolfe biconjugado (BFW) + BPR.

    Mesma assinatura e mesmo retorno de `assign_fw`; o `historico` traz também
    `'passo'` (λ) e `'direcao'` ('fw' | 'cfw' | 'bfw'). Ver `_assign_conjugado`.
    """
    return _assign_conjugado(
        graph, arcs, od_pairs, zone_node, max_iter, gap_tol, alpha, beta, progress, bi=True,
        registro=registro,
    )


VALID_METHODS = ('aon', 'msa', 'fw', 'cfw', 'bfw', 'sue')


def assign(
    graph,
    arcs=None,
    od_pairs=None,
    method='msa',
    zone_node=None,
    max_iter=10,
    gap_tol=0.01,
    alpha=0.15,
    beta=4.0,
    progress=None,
    registro=None,
    theta=None,
):
    """Ponto de entrada único para alocação de tráfego na rede (D10).

    Despacha para `assign_aon`, `assign_msa`, `assign_fw`, `assign_cfw`,
    `assign_bfw` ou `assign_sue` conforme `method`, mas todos
    devolvem sempre a mesma tripla `(fluxos, historico, stats)` — é seguro
    trocar de método sem mudar o código que consome o resultado.

    Args:
        graph (Graph): Grafo direcionado.
        arcs (list | None): Lista de arcos na mesma ordem do grafo. Se None, usa `graph.arcs`.
        od_pairs (iterable | None): Pares OD com demandas.
        method (str): Método de alocação, um de `VALID_METHODS` ('aon', 'msa', 'fw', 'cfw',
            'bfw' ou 'sue'). Padrão 'msa'.
        zone_node (dict | callable | None): Mapeamento de centróides para nós da rede.
        max_iter (int): Número máximo de iterações (para MSA, FW e SUE; ignorado no AoN).
        gap_tol (float): Tolerância de parada do gap (para MSA, FW e SUE; ignorado no AoN).
        alpha (float): Parâmetro alpha do BPR (para MSA, FW e SUE; ignorado no AoN).
        beta (float): Parâmetro beta do BPR (para MSA, FW e SUE; ignorado no AoN).
        progress (callable | None): Se informado, chamado como `progress(iter, max_iter)`.
        registro (dict | None): Repassado ao método; ver `assign_aon` (D2). Não
            suportado no SUE (levanta `ValueError`).
        theta (float | None): Parâmetro de dispersão logit em 1/min, exigido
            (finito e > 0) quando `method='sue'`; ignorado nos demais métodos.

    Returns:
        tuple: (flows, historico, stats)

    Raises:
        ValueError: Se `method` não estiver em `VALID_METHODS`; se
            `method='sue'` sem `theta > 0`.
    """
    method_norm = str(method).lower() if method else 'msa'
    if method_norm not in VALID_METHODS:
        raise ValueError(
            "Método de alocação desconhecido: {!r}. Métodos válidos: {}".format(
                method, ', '.join(VALID_METHODS)
            )
        )

    if method_norm == 'aon':
        return assign_aon(graph, arcs=arcs, od_pairs=od_pairs, zone_node=zone_node, progress=progress,
                          registro=registro)

    if method_norm == 'sue':
        theta_val = None
        if theta is not None:
            try:
                theta_val = float(theta)
            except (TypeError, ValueError):
                theta_val = None
        if theta_val is None or not math.isfinite(theta_val) or theta_val <= 0.0:
            raise ValueError(
                "O método 'sue' exige um parâmetro theta finito e > 0 "
                "(dispersão logit em 1/min); recebido: {!r}.".format(theta)
            )
        return assign_sue(
            graph,
            arcs=arcs,
            od_pairs=od_pairs,
            zone_node=zone_node,
            max_iter=max_iter,
            gap_tol=gap_tol,
            alpha=alpha,
            beta=beta,
            theta=theta_val,
            progress=progress,
            registro=registro,
        )

    if method_norm in ('cfw', 'bfw'):
        func = assign_cfw if method_norm == 'cfw' else assign_bfw
        return func(
            graph,
            arcs=arcs,
            od_pairs=od_pairs,
            zone_node=zone_node,
            max_iter=max_iter,
            gap_tol=gap_tol,
            alpha=alpha,
            beta=beta,
            progress=progress,
            registro=registro,
        )

    if method_norm == 'fw':
        return assign_fw(
            graph,
            arcs=arcs,
            od_pairs=od_pairs,
            zone_node=zone_node,
            max_iter=max_iter,
            gap_tol=gap_tol,
            alpha=alpha,
            beta=beta,
            progress=progress,
            registro=registro,
        )

    return assign_msa(
        graph,
        arcs=arcs,
        od_pairs=od_pairs,
        zone_node=zone_node,
        max_iter=max_iter,
        gap_tol=gap_tol,
        alpha=alpha,
        beta=beta,
        progress=progress,
        registro=registro,
    )


__all__ = [
    'motor_aon_efetivo',
    'bpr_time',
    'aon_load',
    'assign_aon',
    'assign_msa',
    'assign_fw',
    'assign_cfw',
    'assign_bfw',
    'assign_sue',
    'assign',
    'VALID_METHODS',
]

