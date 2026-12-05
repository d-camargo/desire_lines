# coding=utf-8
"""Estimação de matriz OD por contagens de tráfego (ODME — D1, D2).

Implementa o método de gradiente multiplicativo de Spiess (1990) sobre
caminhos mínimos All-or-Nothing e incidência em postos de contagem.

Módulo em Python puro, sem dependências de bibliotecas de SIG.
"""

import math

from . import assignment

# Limite de segurança no passo ótimo (D1): λ ≤ 0,9 / max(g_od > 0) garante que
# nenhuma demanda positiva zere ou fique negativa em uma iteração.
_STEP_SAFETY_FACTOR = 0.9

# Tolerância de parada no laço externo (D1): melhoria relativa do %RMSE < 0,1 %.
_OUTER_RMSE_REL_TOL = 1e-3

# Fatores de amortecimento tentados no laço externo quando o passo cheio de
# Spiess piora o erro após realocação em equilíbrio (MSA/FW).
_OUTER_BACKTRACK_FACTORS = (0.5, 0.25)


def _validar_nao_negativo(valor, nome):
    """Converte e valida um valor numérico finito e não negativo."""
    if isinstance(valor, bool):
        raise ValueError(f"{nome} deve ser numérico e não negativo: {valor!r}")
    try:
        num = float(valor)
    except (TypeError, ValueError) as err:
        raise ValueError(f"{nome} inválido: {valor!r}") from err
    if not math.isfinite(num) or num < 0.0:
        raise ValueError(f"{nome} deve ser finito e não negativo: {valor!r}")
    return num


def caminhos_aon(graph, custos, od_pairs):
    """Calcula os caminhos mínimos AoN para cada par OD como índices de arco (D2).

    Executa um único Dijkstra por origem (``graph.shortest_paths`` +
    ``graph.path_arcs`` + ``graph.index_of``), no mesmo padrão de
    ``assignment.aon_load``.

    Args:
        graph (Graph): Grafo direcionado de ``traffic/graph.py``.
        custos (dict | list | None): Custos correntes por arco. Se informado,
            atualiza ``graph`` via ``graph.update_costs(custos)``; se ``None``,
            usa ``graph.costs``.
        od_pairs (iterable[tuple]): Sequência de triplas
            ``(nó_o, nó_d, demanda)``.

    Returns:
        list[list[int] | None]: Lista paralela a ``od_pairs`` contendo, para
        cada par, a lista de índices de arco do caminho mínimo, ou ``None``
        quando o par é inalcançável ou ignorado (origem == destino, nó fora do
        grafo ou demanda == 0).

    Raises:
        ValueError: Se alguma demanda for negativa, não numérica ou não finita.
    """
    if custos is not None:
        graph.update_costs(custos)

    pares = list(od_pairs or [])
    caminhos = [None] * len(pares)
    if not pares:
        return caminhos

    por_origem = {}
    for idx, (o_node, d_node, demanda) in enumerate(pares):
        fluxo = _validar_nao_negativo(demanda, 'demanda')
        por_origem.setdefault(o_node, []).append((idx, d_node, fluxo))

    for o_node, destinos in por_origem.items():
        if o_node is None or not graph.has_node(o_node):
            continue

        alvos_validos = set()
        for _idx, d_node, fluxo in destinos:
            if fluxo <= 0.0:
                continue
            if d_node is not None and graph.has_node(d_node) and d_node != o_node:
                alvos_validos.add(d_node)

        if not alvos_validos:
            continue

        _dist, pred_arc = graph.shortest_paths(o_node, targets=alvos_validos)

        for idx, d_node, fluxo in destinos:
            if fluxo <= 0.0 or d_node is None or not graph.has_node(d_node) or d_node == o_node:
                continue
            path = graph.path_arcs(pred_arc, d_node, origin=o_node)
            if path is not None:
                caminhos[idx] = [graph.index_of(arc.arc_id) for arc in path]

    return caminhos


def incidencia_postos(caminhos, postos_arcos):
    """Calcula a incidência de cada par OD nos postos de contagem (D1, D2).

    Para cada caminho (lista de índices de arco ou ``None``), conta quantos
    arcos pertencentes a cada posto aparecem no caminho. Apenas postos com
    contagem estritamente positiva entram no dicionário do par.

    Args:
        caminhos (iterable[list[int] | None]): Lista de caminhos por par OD
            (por exemplo, a saída de :func:`caminhos_aon`).
        postos_arcos (iterable[iterable[int]]): Sequência (um item por posto)
            de conjuntos/iteráveis de índices de arco associados ao posto.

    Returns:
        list[dict[int, int]]: Lista paralela a ``caminhos``, com
        ``{i_posto: n_arcos_do_posto_no_caminho}`` (apenas entradas ``> 0``).
    """
    arco_para_postos = {}
    for i_posto, arcos_posto in enumerate(postos_arcos or []):
        for i_arco in set(arcos_posto):
            arco_para_postos.setdefault(i_arco, []).append(i_posto)

    resultado = []
    for caminho in caminhos or []:
        if not caminho:
            resultado.append({})
            continue
        contagem = {}
        for i_arco in caminho:
            postos = arco_para_postos.get(i_arco)
            if postos:
                for i_posto in postos:
                    contagem[i_posto] = contagem.get(i_posto, 0) + 1
        resultado.append(contagem)

    return resultado


def spiess(demandas, incidencia, alvos, max_iter=10, tol=1e-6):
    """Executa o laço interno multiplicativo de Spiess (1990) com P fixo (D1, D2).

    Minimiza ``Z = 0.5 * sum_p (v_p - c_p)^2``, onde
    ``v_p = sum_od P[od, p] * t_od``, aplicando a atualização multiplicativa
    ``t_od <- t_od * (1 - lambda * g_od)`` com passo ótimo limitado a
    ``lambda <= 0.9 / max(g_od > 0)``.

    Args:
        demandas (iterable[float]): Demandas iniciais por par OD (>= 0).
        incidencia (iterable[dict[int, int]]): Lista paralela a ``demandas``
            com ``{i_posto: P[od, p]}`` (saída de :func:`incidencia_postos`).
        alvos (iterable[float]): Volumes alvo ``ĉ_p`` por posto (>= 0,
            não vazia).
        max_iter (int): Número máximo de iterações internas (>= 1, padrão 10).
        tol (float): Tolerância de parada na melhoria relativa de ``Z``
            (>= 0, padrão 1e-6).

    Returns:
        tuple[list[float], list[dict]]: Tupla ``(novas_demandas, historico)``,
        onde ``novas_demandas`` é paralela a ``demandas`` e ``historico`` é
        uma lista de dicionários ``{'iter': k, 'z': z, 'lambda': lam}``.

    Raises:
        ValueError: Se ``max_iter < 1``, ``tol < 0``, ``alvos`` for vazio ou
            contiver valor negativo/inválido, ``demandas`` contiver valor
            negativo/inválido, ``len(demandas) != len(incidencia)`` ou algum
            índice de posto em ``incidencia`` estiver fora do intervalo de
            ``alvos``.
    """
    if isinstance(max_iter, bool) or not isinstance(max_iter, int) or max_iter < 1:
        raise ValueError(f"max_iter deve ser um inteiro >= 1: {max_iter!r}")
    tol_val = _validar_nao_negativo(tol, 'tol')

    alvos_list = [_validar_nao_negativo(c, 'alvo') for c in (alvos or [])]
    n_postos = len(alvos_list)
    if n_postos == 0:
        raise ValueError("É necessário informar ao menos um posto em alvos.")

    t = [_validar_nao_negativo(d, 'demanda') for d in (demandas or [])]
    inc_raw = list(incidencia or [])
    if len(t) != len(inc_raw):
        raise ValueError(
            f"demandas ({len(t)}) e incidencia ({len(inc_raw)}) devem ter o mesmo tamanho."
        )

    inc_clean = []
    for inc in inc_raw:
        pares_posto = []
        for i_posto, peso in (inc or {}).items():
            if (
                isinstance(i_posto, bool)
                or not isinstance(i_posto, int)
                or i_posto < 0
                or i_posto >= n_postos
            ):
                raise ValueError(
                    f"Índice de posto fora do intervalo [0, {n_postos - 1}]: {i_posto!r}"
                )
            peso_val = _validar_nao_negativo(peso, 'incidencia')
            if peso_val > 0.0:
                pares_posto.append((i_posto, peso_val))
        inc_clean.append(pares_posto)

    n_od = len(t)
    v = [0.0] * n_postos
    for t_od, pares_posto in zip(t, inc_clean):
        if t_od > 0.0 and pares_posto:
            for p, peso in pares_posto:
                v[p] += peso * t_od

    historico = []

    for k in range(1, max_iter + 1):
        diff = [v[p] - alvos_list[p] for p in range(n_postos)]
        z_before = 0.5 * sum(d * d for d in diff)

        g = [0.0] * n_od
        v_prime = [0.0] * n_postos
        max_pos_g = 0.0

        for i_od, (t_od, pares_posto) in enumerate(zip(t, inc_clean)):
            if t_od <= 0.0 or not pares_posto:
                continue
            g_od = 0.0
            for p, peso in pares_posto:
                g_od += peso * diff[p]
            g[i_od] = g_od
            if g_od > max_pos_g:
                max_pos_g = g_od
            if g_od != 0.0:
                tg = t_od * g_od
                for p, peso in pares_posto:
                    v_prime[p] -= peso * tg

        denom = sum(vp * vp for vp in v_prime)
        if denom <= 0.0:
            if not historico:
                historico.append({'iter': k, 'z': z_before, 'lambda': 0.0})
            break

        # Como v_p(λ) = v_p + λ * v'_p, dZ/dλ = 0 dá λ* = Σ v'_p (ĉ_p - v_p) / Σ v'_p².
        numer = sum(v_prime[p] * (alvos_list[p] - v[p]) for p in range(n_postos))
        lam_star = numer / denom
        if lam_star <= 0.0:
            if not historico:
                historico.append({'iter': k, 'z': z_before, 'lambda': 0.0})
            break

        lam = lam_star
        if max_pos_g > 0.0:
            lam_cap = _STEP_SAFETY_FACTOR / max_pos_g
            if lam > lam_cap:
                lam = lam_cap

        t_new = list(t)
        for i_od, (t_od, pares_posto) in enumerate(zip(t, inc_clean)):
            if t_od <= 0.0 or not pares_posto:
                continue
            g_od = g[i_od]
            if g_od != 0.0:
                novo = t_od * (1.0 - lam * g_od)
                t_new[i_od] = novo if novo > 0.0 else 0.0

        v_new = [0.0] * n_postos
        for t_od, pares_posto in zip(t_new, inc_clean):
            if t_od > 0.0 and pares_posto:
                for p, peso in pares_posto:
                    v_new[p] += peso * t_od

        z_after = 0.5 * sum((v_new[p] - alvos_list[p]) ** 2 for p in range(n_postos))
        if z_after > z_before:
            if not historico:
                historico.append({'iter': k, 'z': z_before, 'lambda': 0.0})
            break

        t = t_new
        v = v_new
        historico.append({'iter': k, 'z': z_after, 'lambda': lam})

        if z_after == 0.0:
            break
        if z_before > 0.0 and (z_before - z_after) <= tol_val * z_before:
            break

    return t, historico


def _validar_inteiro_positivo(valor, nome):
    """Valida que um parâmetro é um inteiro >= 1 (excluindo bool)."""
    if isinstance(valor, bool) or not isinstance(valor, int) or valor < 1:
        raise ValueError(f"{nome} deve ser um inteiro >= 1: {valor!r}")
    return valor


def _resolver_no(zona, zone_node):
    """Resolve um identificador de zona para nó do grafo quando zone_node é dado."""
    if zone_node is None:
        return zona
    if callable(zone_node):
        return zone_node(zona)
    if isinstance(zone_node, dict):
        return zone_node.get(zona)
    return getattr(zone_node, 'get', lambda _k: None)(zona)


def _metricas_postos(flows, postos_sets, alvos):
    """Calcula (%RMSE, Z) a partir dos fluxos nos arcos e dos alvos por posto.

    Usa a mesma fórmula de ``calibration.resumo``:
    ``%RMSE = 100 * sqrt(sum((v_p - c_p)^2) / n) / (sum(c_p) / n)``,
    retornando ``None`` quando ``sum(c_p) == 0``.
    """
    n = len(alvos)
    sum_sq = 0.0
    sum_c = 0.0
    for arcos_posto, alvo in zip(postos_sets, alvos):
        v_p = sum(flows[i] for i in arcos_posto)
        diff = v_p - alvo
        sum_sq += diff * diff
        sum_c += alvo
    z = 0.5 * sum_sq
    if sum_c == 0.0:
        rmse_pct = None
    else:
        rmse_pct = 100.0 * math.sqrt(sum_sq / n) / (sum_c / n)
    return rmse_pct, z


def _custos_equilibrio(method_norm, flows, t0_costs, capacities, alphas, betas):
    """Calcula os custos finais por arco usados no AoN de caminhos (D1)."""
    if method_norm == 'aon':
        return t0_costs
    return [
        assignment.bpr_time(
            t0_costs[i], flows[i], capacities[i], alpha=alphas[i], beta=betas[i]
        )
        for i in range(len(t0_costs))
    ]


def _melhoria_relativa_insuficiente(rmse_prev, z_prev, rmse_new, z_new, tol):
    """Verifica se a melhoria relativa do %RMSE (ou sqrt(Z)) ficou abaixo de tol."""
    if rmse_prev is not None and rmse_new is not None:
        if rmse_prev <= 0.0:
            return True
        return (rmse_prev - rmse_new) < tol * rmse_prev
    err_prev = math.sqrt(z_prev)
    err_new = math.sqrt(z_new)
    if err_prev <= 0.0:
        return True
    return (err_prev - err_new) < tol * err_prev


def estimar_matriz(
    graph,
    arcs,
    od_pairs,
    postos_arcos,
    alvos,
    method='msa',
    max_outer=5,
    max_inner=10,
    assign_kwargs=None,
    progress=None,
):
    """Executa o laço externo bi-nível de estimação de matriz OD (D1, D2).

    A cada iteração externa: obtém os custos correntes (``t0`` no AoN; BPR nos
    fluxos correntes no MSA/FW), calcula caminhos mínimos AoN (``P``), executa
    ``max_inner`` iterações do gradiente multiplicativo de Spiess e realoca a
    matriz com ``assignment.assign``. Para em ``max_outer`` iterações ou quando
    a melhoria relativa do ``%RMSE`` for inferior a 0,1 %.

    Args:
        graph (Graph): Grafo direcionado de ``traffic/graph.py``.
        arcs (sequence | None): Arcos na mesma ordem de ``graph.arcs``. Se
            ``None``, usa ``graph.arcs``.
        od_pairs (iterable[tuple]): Sequência de triplas
            ``(nó_o, nó_d, demanda)``.
        postos_arcos (iterable[iterable[int]]): Sequência (um item por posto)
            de conjuntos/iteráveis de índices de arco associados ao posto.
        alvos (iterable[float]): Volumes alvo ``ĉ_p`` por posto (>= 0, mesmo
            tamanho de ``postos_arcos``).
        method (str): Método de alocação (qualquer um de
            ``assignment.VALID_METHODS``: ``'aon'``, ``'msa'``, ``'fw'``,
            ``'cfw'`` ou ``'bfw'``; padrão ``'msa'``).
        max_outer (int): Máximo de iterações externas (>= 1, padrão 5).
        max_inner (int): Máximo de iterações internas de Spiess por alocação
            (>= 1, padrão 10).
        assign_kwargs (dict | None): Argumentos adicionais encaminhados a
            ``assignment.assign`` (como ``max_iter``, ``gap_tol``, ``alpha``,
            ``beta``, ``zone_node``).
        progress (callable | None): Callback opcional chamado como
            ``progress(outer, max_outer)`` ao fim de cada iteração externa.

    Returns:
        tuple: ``(od_pairs_estimados, flows_finais, historico, stats_assign_final)``
            - ``od_pairs_estimados`` (list[tuple]): Lista paralela à entrada
              (mesma ordem, mesmo tamanho e mesmos nós ``(nó_o, nó_d)``).
            - ``flows_finais`` (list[float]): Fluxos finais por arco.
            - ``historico`` (list[dict]): Lista de dicionários
              ``{'outer': k, 'rmse_pct': rmse_pct, 'z': z}``.
            - ``stats_assign_final`` (dict): Estatísticas da alocação final.

    Raises:
        ValueError: Se ``max_outer < 1``, ``max_inner < 1``, ``postos_arcos``
            for vazio, ``len(alvos) != len(postos_arcos)``, algum alvo/demanda
            for negativo ou inválido, algum índice de arco estiver fora do
            intervalo ou ``method`` for desconhecido.
    """
    _validar_inteiro_positivo(max_outer, 'max_outer')
    _validar_inteiro_positivo(max_inner, 'max_inner')

    arcs_list = list(graph.arcs) if arcs is None else list(arcs)
    num_arcs = len(arcs_list)
    if num_arcs != len(graph.arcs):
        raise ValueError(
            f"arcs ({num_arcs}) e graph.arcs ({len(graph.arcs)}) devem ter o mesmo tamanho."
        )

    method_norm = str(method).lower() if method else 'msa'
    if method_norm not in assignment.VALID_METHODS:
        raise ValueError(
            f"Método de alocação desconhecido: {method!r}. "
            f"Métodos válidos: {', '.join(assignment.VALID_METHODS)}"
        )

    postos_raw = list(postos_arcos or [])
    if not postos_raw:
        raise ValueError("É necessário informar ao menos um posto em postos_arcos.")

    postos_sets = []
    for arcos_posto in postos_raw:
        conjunto = set()
        for i_arco in (arcos_posto or ()):
            if (
                isinstance(i_arco, bool)
                or not isinstance(i_arco, int)
                or i_arco < 0
                or i_arco >= num_arcs
            ):
                raise ValueError(
                    f"Índice de arco fora do intervalo [0, {num_arcs - 1}]: {i_arco!r}"
                )
            conjunto.add(i_arco)
        postos_sets.append(conjunto)

    alvos_list = [_validar_nao_negativo(c, 'alvo') for c in (alvos or [])]
    if len(alvos_list) != len(postos_sets):
        raise ValueError(
            f"alvos ({len(alvos_list)}) e postos_arcos ({len(postos_sets)}) "
            "devem ter o mesmo tamanho."
        )

    pares_orig = []
    demandas_cur = []
    for o_node, d_node, demanda in (od_pairs or []):
        pares_orig.append((o_node, d_node))
        demandas_cur.append(_validar_nao_negativo(demanda, 'demanda'))

    extra_assign = dict(assign_kwargs) if assign_kwargs else {}
    zone_node = extra_assign.get('zone_node')
    if zone_node is not None:
        pares_nos = [
            (_resolver_no(o, zone_node), _resolver_no(d, zone_node))
            for o, d in pares_orig
        ]
    else:
        pares_nos = pares_orig

    t0_costs = [float(arc.t0) for arc in arcs_list]
    capacities = [float(arc.capacity) for arc in arcs_list]
    alphas, betas = assignment._bpr_coeffs(
        arcs_list,
        alpha=extra_assign.get('alpha', 0.15),
        beta=extra_assign.get('beta', 4.0),
    )

    od_cur = [(o, d, t_val) for (o, d), t_val in zip(pares_orig, demandas_cur)]
    flows_cur, _hist_assign, stats_cur = assignment.assign(
        graph,
        arcs=arcs_list,
        od_pairs=od_cur,
        method=method_norm,
        **extra_assign,
    )
    rmse_cur, z_cur = _metricas_postos(flows_cur, postos_sets, alvos_list)

    historico = []

    for outer in range(1, max_outer + 1):
        if z_cur == 0.0:
            if not historico:
                historico.append({'outer': outer, 'rmse_pct': rmse_cur, 'z': z_cur})
            if callable(progress):
                progress(outer, max_outer)
            break

        custos = _custos_equilibrio(
            method_norm, flows_cur, t0_costs, capacities, alphas, betas
        )
        od_para_caminhos = [
            (o, d, t_val) for (o, d), t_val in zip(pares_nos, demandas_cur)
        ]
        caminhos = caminhos_aon(graph, custos, od_para_caminhos)
        incidencia = incidencia_postos(caminhos, postos_sets)
        demandas_cand, _hist_inner = spiess(
            demandas_cur, incidencia, alvos_list, max_iter=max_inner
        )
        od_cand = [
            (o, d, t_val) for (o, d), t_val in zip(pares_orig, demandas_cand)
        ]

        flows_cand, _hist_assign, stats_cand = assignment.assign(
            graph,
            arcs=arcs_list,
            od_pairs=od_cand,
            method=method_norm,
            **extra_assign,
        )
        rmse_cand, z_cand = _metricas_postos(flows_cand, postos_sets, alvos_list)

        if z_cand > z_cur:
            for fator_passo in _OUTER_BACKTRACK_FACTORS:
                dem_try = [
                    d_cur + fator_passo * (d_cand - d_cur)
                    for d_cur, d_cand in zip(demandas_cur, demandas_cand)
                ]
                od_try = [
                    (o, d, t_val) for (o, d), t_val in zip(pares_orig, dem_try)
                ]
                flows_try, _hist_assign, stats_try = assignment.assign(
                    graph,
                    arcs=arcs_list,
                    od_pairs=od_try,
                    method=method_norm,
                    **extra_assign,
                )
                rmse_try, z_try = _metricas_postos(flows_try, postos_sets, alvos_list)
                if z_try <= z_cur:
                    demandas_cand = dem_try
                    od_cand = od_try
                    flows_cand = flows_try
                    stats_cand = stats_try
                    rmse_cand = rmse_try
                    z_cand = z_try
                    break

        if z_cand > z_cur:
            if not historico:
                historico.append({'outer': outer, 'rmse_pct': rmse_cur, 'z': z_cur})
            if callable(progress):
                progress(outer, max_outer)
            break

        rmse_prev, z_prev = rmse_cur, z_cur
        demandas_cur = demandas_cand
        od_cur = od_cand
        flows_cur = flows_cand
        stats_cur = stats_cand
        rmse_cur, z_cur = rmse_cand, z_cand

        historico.append({'outer': outer, 'rmse_pct': rmse_cur, 'z': z_cur})
        if callable(progress):
            progress(outer, max_outer)

        if z_cur == 0.0:
            break
        if _melhoria_relativa_insuficiente(
            rmse_prev, z_prev, rmse_cur, z_cur, _OUTER_RMSE_REL_TOL
        ):
            break

    return od_cur, flows_cur, historico, stats_cur


__all__ = ['caminhos_aon', 'incidencia_postos', 'spiess', 'estimar_matriz']
