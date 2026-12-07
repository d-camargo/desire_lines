# coding=utf-8
"""Análise de arco selecionado (select-link) sobre o registro da alocação (D3).

Recompõe a alocação a partir do ``registro`` gravado por ``assignment.assign``
ou ``multiclass.assign_multiclasse`` (``custos`` e ``pesos`` por carga AoN,
D2) e isola apenas as viagens cujos caminhos mínimos atravessam ao menos um
arco de ``arcos_sel``.

Como um mesmo caminho que percorre vários arcos selecionados (por exemplo, dois
arcos em série numa mesma rota) é testado por interseção com o conjunto
``arcos_sel``, cada viagem é contabilizada no máximo uma vez por iteração —
sem contagem dupla.

Módulo em Python puro, sem dependências de bibliotecas de SIG.
"""

import math

from . import multiclass, network


def _resolver_no(zone_node, z):
    """Resolve a zona ``z`` para um nó do grafo (mesma regra de ``aon_load``)."""
    if zone_node is None:
        return z
    if callable(zone_node):
        return zone_node(z)
    if isinstance(zone_node, dict):
        return zone_node.get(z)
    return getattr(zone_node, 'get', lambda k: None)(z)


def _normalizar_od(od_pairs):
    """Normaliza ``od_pairs`` em lista de triplas ``(o_zone, d_zone, flow)``."""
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


def _validar_arcos_sel(arcos_sel, num_arcs):
    """Valida ``arcos_sel`` e devolve ``(sel_set, sel_ordenados)``."""
    if arcos_sel is None or isinstance(arcos_sel, (str, bytes)):
        raise ValueError("arcos_sel deve ser uma coleção não vazia de índices inteiros.")
    try:
        itens = list(arcos_sel)
    except TypeError as err:
        raise ValueError("arcos_sel deve ser um iterável de índices inteiros.") from err
    if not itens:
        raise ValueError("arcos_sel não pode ser vazio.")

    sel_set = set()
    for idx in itens:
        if isinstance(idx, bool) or not isinstance(idx, int):
            raise ValueError(f"Índice de arco inválido em arcos_sel: {idx!r}.")
        if idx < 0 or idx >= num_arcs:
            raise ValueError(
                f"Índice de arco fora da faixa [0, {num_arcs - 1}]: {idx}."
            )
        sel_set.add(idx)
    return sel_set, sorted(sel_set)


def _validar_registro(registro, num_arcs):
    """Valida o ``registro`` (D2) e devolve ``(custos_lista, pesos)``."""
    if not isinstance(registro, dict) or 'custos' not in registro or 'pesos' not in registro:
        raise ValueError("registro deve ser um dict com as chaves 'custos' e 'pesos'.")
    custos_lista = [list(c) for c in (registro['custos'] or [])]
    pesos_raw = list(registro['pesos'] or [])
    if not custos_lista or len(custos_lista) != len(pesos_raw):
        raise ValueError(
            "registro inválido: 'custos' e 'pesos' devem ser não vazios e ter o mesmo tamanho."
        )
    pesos = []
    for w in pesos_raw:
        if isinstance(w, bool):
            raise ValueError(f"Peso inválido no registro: {w!r}.")
        try:
            wf = float(w)
        except (TypeError, ValueError) as err:
            raise ValueError(f"Peso inválido no registro: {w!r}.") from err
        if not math.isfinite(wf):
            raise ValueError(f"Peso não finito no registro: {w!r}.")
        pesos.append(wf)
    for k, custos in enumerate(custos_lista):
        if len(custos) != num_arcs:
            raise ValueError(
                f"Vetor de custos {k} tem {len(custos)} arcos; esperados {num_arcs}."
            )
    return custos_lista, pesos


def _chave_ordenacao(val):
    """Chave de ordenação estável para zonas/nós de tipos mistos."""
    if isinstance(val, tuple):
        return (2, tuple(_chave_ordenacao(x) for x in val))
    if isinstance(val, (int, float)) and not isinstance(val, bool):
        return (0, val)
    return (1, str(val))


def _ordenar_submatriz(mapa):
    """Converte ``{(o, d): val}`` em lista ordenada ``[(o, d, val)]`` com ``val > 0``."""
    pares = [
        (o, d, val)
        for (o, d), val in mapa.items()
        if val > 0.0
    ]
    pares.sort(key=lambda item: (_chave_ordenacao(item[0]), _chave_ordenacao(item[1])))
    return pares


def _agrupar_demandas_classe_unica(graph, od_pairs, zone_node):
    """Agrupa pares OD válidos (fluxo > 0, nós no grafo, u != v) por nó de origem."""
    agregado = {}
    for o_zone, d_zone, flow in _normalizar_od(od_pairs):
        if flow <= 0.0:
            continue
        u = _resolver_no(zone_node, o_zone)
        v = _resolver_no(zone_node, d_zone)
        if u is None or v is None or u == v:
            continue
        if not graph.has_node(u) or not graph.has_node(v):
            continue
        chave = (u, v, o_zone, d_zone)
        agregado[chave] = agregado.get(chave, 0.0) + flow

    por_origem = {}
    for (u, v, o_zone, d_zone), flow in agregado.items():
        por_origem.setdefault(u, []).append((o_zone, d_zone, v, flow))
    return por_origem


def _agrupar_demandas_multiclasse(graph, classes, zone_node):
    """Agrupa pares OD válidos de todas as classes por nó de origem."""
    # (u, v, o_zone, d_zone) -> {nome_classe: flow}
    agregado = {}
    for classe in classes:
        nome = classe.nome
        for o_zone, d_zone, flow in _normalizar_od(classe.od_pairs):
            if flow <= 0.0:
                continue
            u = _resolver_no(zone_node, o_zone)
            v = _resolver_no(zone_node, d_zone)
            if u is None or v is None or u == v:
                continue
            if not graph.has_node(u) or not graph.has_node(v):
                continue
            chave = (u, v, o_zone, d_zone)
            por_classe = agregado.setdefault(chave, {})
            por_classe[nome] = por_classe.get(nome, 0.0) + flow

    por_origem = {}
    for (u, v, o_zone, d_zone), por_classe in agregado.items():
        itens_classe = list(por_classe.items())
        por_origem.setdefault(u, []).append((o_zone, d_zone, v, itens_classe))
    return por_origem


def _agregar_por_zona_mapa(mapa, conectores_por_zona):
    """Reagrega um mapa ``{(o, d): val}`` de sub-zonas por zona (soma, D6-8).

    Devolve o mapa ``{(zona_o, zona_d): soma}`` com os rótulos de zona de
    ``conectores_por_zona``; sub-zonas fora do mapa passam como rótulo.
    """
    linhas = network.agregar_por_zona(
        _ordenar_submatriz(mapa), conectores_por_zona)
    return {(o, d): val for o, d, val in linhas}


def analisar(
    graph,
    registro,
    arcos_sel,
    od_pairs=None,
    classes=None,
    zone_node=None,
    conectores_por_zona=None,
    progress=None,
):
    """Executa análise de arco selecionado (select-link) sobre o registro D2 (D3).

    Reproduz exatamente as cargas AoN registradas em ``registro['custos']`` com
    seus pesos ``registro['pesos']``, acumulando apenas os caminhos mínimos que
    passam por ao menos um arco de ``arcos_sel``. Assim, para um arco isolado
    ``a``:

    - Em classe única: ``Σ demanda_sel == fluxos[a]`` e
      ``fluxos_sl[a] == fluxos[a]``.
    - Em multiclasse: ``Σ_c ucp_c · demanda_sel_c == fluxos_ucp[a]`` e
      ``fluxos_sl[a] == fluxos_ucp[a]``.
    - Com múltiplos arcos em ``arcos_sel`` (inclusive em série na mesma rota),
      cada viagem é contada uma única vez por iteração.

    Os custos correntes de ``graph`` são preservados ao final da chamada.

    Args:
        graph (Graph): Grafo direcionado de ``traffic/graph.py``.
        registro (dict): Dicionário preenchido por ``assignment.assign(...,
            registro=reg)`` ou ``multiclass.assign_multiclasse(...,
            registro=reg)``, com ``'custos'`` e ``'pesos'``.
        arcos_sel (iterable[int]): Índices (em ``graph.arcs``) dos arcos
            selecionados. Deve ser não vazio com todos os índices em
            ``[0, len(graph.arcs) - 1]``.
        od_pairs (iterable | dict | None): Demanda em classe única (mesmos
            formatos aceitos por ``assignment.aon_load``). Mutuamente exclusivo
            com ``classes``.
        classes (iterable[Classe] | None): Demanda multiclasse (objetos
            ``multiclass.Classe``). Mutuamente exclusivo com ``od_pairs``.
        zone_node (dict | callable | None): Mapeamento ``zona -> nó`` (ver
            ``assignment.aon_load``).
        conectores_por_zona (dict | None): ``{zona: [sub-zonas]}`` — o mapa
            ``report['conectores_por_zona']`` de
            ``network.anchor_centroids`` (decisão 6). Quando informado,
            ``od_pairs``/``classes`` já devem estar expandidos nas sub-zonas
            (``network.expandir_od_conectores``) e a submatriz — total e por
            classe — volta reagregada por zona (soma), rotulada pelas chaves
            do mapa.
        progress (callable | None): Callback opcional ``progress(passo, total)``.

    Returns:
        tuple: ``(fluxos_sl, submatriz, stats)``
            - ``fluxos_sl`` (list[float]): Fluxo por arco (na ordem de
              ``graph.arcs``) restrito às viagens que atravessam ``arcos_sel``.
              Em multiclasse, é o total em UCP (``Σ_c ucp_c · fluxos_classe[c]``).
            - ``submatriz`` (list[tuple]): Pares ``(origem, destino, demanda_sel)``
              com ``demanda_sel > 0`` (em veículos/demanda para classe única;
              em UCP total para multiclasse). Lista vazia se nenhum par usar
              os arcos selecionados.
            - ``stats`` (dict): Resumo com ``'arcos_sel'``, ``'pares'``,
              ``'demanda_total_sel'`` e ``'iteracoes_ativas'``. Em multiclasse,
              inclui também ``'fluxos_classe'`` (``{nome: [veículos por arco]}``),
              ``'submatriz_classe'`` (``{nome: [(o, d, demanda_sel_c)]}``) e
              ``'classes'`` (``[(nome, ucp, pesado)]``).

    Raises:
        ValueError: Se ``arcos_sel`` for vazio ou contiver índice inválido/fora
            da faixa; se ``registro`` for inválido; se ambos ou nenhum entre
            ``od_pairs`` e ``classes`` forem informados; ou se ``classes`` for
            inválida.
    """
    num_arcs = len(graph.arcs)
    sel_set, sel_ordenados = _validar_arcos_sel(arcos_sel, num_arcs)
    custos_lista, pesos = _validar_registro(registro, num_arcs)

    if od_pairs is not None and classes is not None:
        raise ValueError("Informe od_pairs ou classes, não ambos.")
    if od_pairs is None and classes is None:
        raise ValueError("Informe od_pairs ou classes.")

    multiclasse = classes is not None
    if multiclasse:
        classes_list = multiclass._validar_classes(classes)
        por_origem = _agrupar_demandas_multiclasse(graph, classes_list, zone_node)
        fluxos_classe = {c.nome: [0.0] * num_arcs for c in classes_list}
        demanda_sel_classe = {c.nome: {} for c in classes_list}
    else:
        classes_list = None
        por_origem = _agrupar_demandas_classe_unica(graph, od_pairs, zone_node)
        fluxos_sl = [0.0] * num_arcs
        demanda_sel = {}

    alvos_por_origem = {
        u: {v for _o, _d, v, _dem in itens}
        for u, itens in por_origem.items()
    }

    total_iters = len(custos_lista)
    iteracoes_ativas = 0
    custos_originais = list(graph.costs)
    try:
        for k, (custos, w) in enumerate(zip(custos_lista, pesos), start=1):
            if w == 0.0:
                if callable(progress):
                    progress(k, total_iters)
                continue

            iteracoes_ativas += 1
            graph.update_costs(custos)

            for u, itens in por_origem.items():
                _dist, pred_arc = graph.shortest_paths(u, targets=alvos_por_origem[u])
                caminhos_cache = {}
                for o_zone, d_zone, v, demanda in itens:
                    if v not in caminhos_cache:
                        path = graph.path_arcs(pred_arc, v, origin=u)
                        if path is None:
                            caminhos_cache[v] = None
                        else:
                            indices = [graph.index_of(arc.arc_id) for arc in path]
                            caminhos_cache[v] = (
                                indices if any(i in sel_set for i in indices) else None
                            )
                    indices = caminhos_cache[v]
                    if indices is None:
                        continue

                    par = (o_zone, d_zone)
                    if multiclasse:
                        for nome, flow_c in demanda:
                            contrib = w * flow_c
                            mapa_c = demanda_sel_classe[nome]
                            mapa_c[par] = mapa_c.get(par, 0.0) + contrib
                            vec_c = fluxos_classe[nome]
                            for i in indices:
                                vec_c[i] += contrib
                    else:
                        contrib = w * demanda
                        demanda_sel[par] = demanda_sel.get(par, 0.0) + contrib
                        for i in indices:
                            fluxos_sl[i] += contrib

            if callable(progress):
                progress(k, total_iters)
    finally:
        graph.update_costs(custos_originais)

    if multiclasse:
        fluxos_sl = [0.0] * num_arcs
        demanda_sel_ucp = {}
        submatriz_classe = {}
        for classe in classes_list:
            nome = classe.nome
            ucp = float(classe.ucp)
            vec_c = fluxos_classe[nome]
            for i in range(num_arcs):
                fluxos_sl[i] += ucp * vec_c[i]
            mapa_c = demanda_sel_classe[nome]
            for par, val in mapa_c.items():
                demanda_sel_ucp[par] = demanda_sel_ucp.get(par, 0.0) + ucp * val
            if conectores_por_zona:
                mapa_c = _agregar_por_zona_mapa(mapa_c, conectores_por_zona)
            submatriz_classe[nome] = _ordenar_submatriz(mapa_c)
        if conectores_por_zona:
            demanda_sel_ucp = _agregar_por_zona_mapa(
                demanda_sel_ucp, conectores_por_zona)
        submatriz = _ordenar_submatriz(demanda_sel_ucp)
        stats = {
            'arcos_sel': sel_ordenados,
            'pares': len(submatriz),
            'demanda_total_sel': sum(val for _, _, val in submatriz),
            'iteracoes_ativas': iteracoes_ativas,
            'fluxos_classe': fluxos_classe,
            'submatriz_classe': submatriz_classe,
            'classes': [(c.nome, float(c.ucp), bool(c.pesado)) for c in classes_list],
        }
    else:
        if conectores_por_zona:
            demanda_sel = _agregar_por_zona_mapa(
                demanda_sel, conectores_por_zona)
        submatriz = _ordenar_submatriz(demanda_sel)
        stats = {
            'arcos_sel': sel_ordenados,
            'pares': len(submatriz),
            'demanda_total_sel': sum(val for _, _, val in submatriz),
            'iteracoes_ativas': iteracoes_ativas,
        }

    return fluxos_sl, submatriz, stats


__all__ = ['analisar']
