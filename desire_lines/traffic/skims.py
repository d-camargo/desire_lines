# coding=utf-8
"""Cálculo de matrizes de skim (tempo e distância entre zonas) (D1).

Dado um grafo direcionado e os custos de equilíbrio por arco, executa um único
Dijkstra por zona de origem e acumula, ao longo do caminho mínimo, o tempo
congestionado, o tempo em fluxo livre e a distância (incluindo os conectores de
centróide).

Módulo em Python puro, sem dependências de bibliotecas de SIG.
"""

from . import network, odme, vdf


def _ordenar_ids(ids):
    """Ordena identificadores de zona com inteiros antes de texto."""
    return sorted(dict.fromkeys(ids), key=lambda z: (isinstance(z, str), z))


def custos_equilibrio(arcs, flows, method, alpha=0.15, beta=4.0):
    """Calcula os custos de equilíbrio por arco (em minutos) na ordem de ``arcs``.

    Para ``method='aon'`` devolve os tempos em fluxo livre (``arc.t0``); para os
    demais métodos aplica a função de atraso resolvida por arco
    (``vdf.especificacoes``), delegando o cálculo a
    ``odme._custos_equilibrio``.

    Args:
        arcs (iterable): Arcos direcionados (``network.Arc`` ou compatíveis com
            ``t0``, ``capacity`` e opcionalmente ``params``).
        flows (iterable | None): Fluxos finais por arco, na mesma ordem de
            ``arcs`` (pode ser vazio ou ``None`` quando ``method='aon'``).
        method (str): Método de alocação (``'aon'``, ``'msa'``, ``'fw'``,
            ``'cfw'``, ``'bfw'``, etc.; insensível a maiúsculas).
        alpha (float): Parâmetro ``alpha`` global do BPR (padrão 0.15).
        beta (float): Parâmetro ``beta`` global do BPR (padrão 4.0).

    Returns:
        list[float]: Custo de equilíbrio por arco (em minutos).

    Raises:
        ValueError: Se o método não for ``'aon'`` e o número de fluxos diferir
            do número de arcos.
    """
    arcs_list = list(arcs)
    t0_costs = [float(arc.t0) for arc in arcs_list]
    capacities = [float(arc.capacity) for arc in arcs_list]
    specs = vdf.especificacoes(arcs_list, alpha=alpha, beta=beta)
    method_norm = str(method).strip().lower() if method else ''
    flows_list = list(flows) if flows is not None else []
    if method_norm != 'aon' and len(flows_list) != len(arcs_list):
        raise ValueError(
            f"Esperados {len(arcs_list)} fluxos, recebidos {len(flows_list)}."
        )
    return odme._custos_equilibrio(
        method_norm, flows_list, t0_costs, capacities, specs
    )


def calcular_skims(graph, custos, zone_node, zonas=None,
                   conectores_por_zona=None, pesos=None):
    """Calcula a matriz longa de skims zona × zona nos custos dados (D1).

    Roda um único Dijkstra por zona de origem (``graph.shortest_paths``) e
    calcula, ao longo do mesmo caminho mínimo (incluindo conectores de
    centróide), o tempo congestionado (``tempo_h``), o tempo em fluxo livre
    (``tempo_livre_h``) e a distância (``dist_km``). A diagonal (``o == d``)
    fica fora da tabela; pares inalcançáveis (ou com zona sem nó / nó fora do
    grafo) recebem ``None`` nas três métricas e ``alcancavel = 0``.

    Com ``conectores_por_zona`` (decisão 6), cada zona é expandida nas suas
    sub-zonas de conector: o Dijkstra roda por sub-zona e as linhas voltam
    reagregadas por zona com média ponderada (``pesos`` por sub-par; pesos
    iguais quando ausentes) — sem o mapa, o comportamento é o de sempre.

    Aviso:
        Esta função **muta** ``graph`` in-place ao atualizar seus custos com
        ``graph.update_costs(custos)``.

    Args:
        graph (Graph): Grafo direcionado de ``traffic/graph.py``.
        custos (dict | list | None): Custos por arco em minutos (por exemplo, a
            saída de :func:`custos_equilibrio`). Atualiza ``graph`` via
            ``graph.update_costs(custos)``; se ``None``, usa ``graph.costs``.
        zone_node (dict): Mapeamento ``{zona: nó}`` (nós virtuais de centróide
            ou nós do grafo).
        zonas (iterable | None): Lista de zonas a incluir. Se ``None``, usa as
            chaves de ``zone_node``. As zonas são ordenadas com inteiros antes
            de strings.
        conectores_por_zona (dict | None): ``{zona: [sub-zonas]}`` — o mapa
            ``report['conectores_por_zona']`` de
            ``network.anchor_centroids`` (decisão 6). As chaves precisam bater
            com as de ``zone_node``; zonas ausentes do mapa ficam com o nó de
            ``zone_node``.
        pesos (dict | None): ``{(origem, destino): peso}`` por sub-par para a
            média ponderada da reagregação; ausente/``None`` usa pesos iguais.

    Returns:
        tuple[list[tuple], dict]: ``(linhas, resumo)``, onde:
            - ``linhas`` é uma lista de tuplas
              ``(origem, destino, tempo_h, tempo_livre_h, dist_km, alcancavel)``
              com ``tempo_h`` e ``tempo_livre_h`` em horas, ``dist_km`` em km e
              ``alcancavel`` em ``{0, 1}`` (sem diagonal, ``n * (n - 1)``
              linhas).
            - ``resumo`` é ``{'pares': n, 'inalcancaveis': m}``.
    """
    if custos is not None:
        graph.update_costs(custos)

    zone_map = zone_node or {}
    raw_zonas = zone_map.keys() if zonas is None else zonas
    zonas_ord = _ordenar_ids(raw_zonas)

    # Alvos (rótulo, nó): sem conectores, a própria zona (rótulo = zona,
    # comportamento de sempre); com conectores, cada sub-zona roda o seu
    # Dijkstra (rótulo = sub-zona, reagregado no final).
    alvos = []
    for zona in zonas_ord:
        if conectores_por_zona:
            subs = conectores_por_zona.get(zona)
            if subs:
                alvos.extend((sub, sub) for sub in subs)
                continue
        alvos.append((zona, zone_map.get(zona)))
    rotulos = [rotulo for rotulo, _no in alvos]

    linhas = []
    inalcancaveis = 0

    for o, u in alvos:
        if u is None or not graph.has_node(u):
            for d in rotulos:
                if d == o:
                    continue
                linhas.append((o, d, None, None, None, 0))
                inalcancaveis += 1
            continue

        targets = set()
        for d, v in alvos:
            if d == o:
                continue
            if v is not None and graph.has_node(v) and v != u:
                targets.add(v)

        if targets:
            dist, pred = graph.shortest_paths(u, targets=targets)
        else:
            dist, pred = {u: 0.0}, {}

        for d, v in alvos:
            if d == o:
                continue
            if v is None or not graph.has_node(v):
                linhas.append((o, d, None, None, None, 0))
                inalcancaveis += 1
                continue

            path = graph.path_arcs(pred, v, origin=u)
            if path is None:
                linhas.append((o, d, None, None, None, 0))
                inalcancaveis += 1
                continue

            tempo_h = dist[v] / 60.0
            tempo_livre_h = sum(float(arc.t0) for arc in path) / 60.0
            dist_km = sum(float(arc.length) for arc in path) / 1000.0
            linhas.append((o, d, tempo_h, tempo_livre_h, dist_km, 1))

    if conectores_por_zona:
        linhas = network.agregar_por_zona(
            linhas, conectores_por_zona, media=True, pesos=pesos)
        inalcancaveis = sum(1 for linha in linhas if not linha[5])

    resumo = {
        'pares': len(linhas),
        'inalcancaveis': inalcancaveis,
    }
    return linhas, resumo


__all__ = ['custos_equilibrio', 'calcular_skims']
