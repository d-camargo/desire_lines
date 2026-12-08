# coding=utf-8
"""Grafo próprio de roteamento sobre os arcos direcionados (D4, D8, 7b).

Por que não `QgsGraph`/`QgsVectorLayerDirector` (D4): o director cria uma
aresta **por segmento geométrico** e não devolve o vínculo aresta->feição, o
que impede acumular fluxo **por link** (a capacidade é do link) e congela o
custo no `makeGraph` — obrigaria a reconstruir o grafo a cada iteração do MSA.

Aqui o grafo é montado **uma vez** sobre os `Arc` de `network.py`: os nós
(tuplas `(x, y)` arredondadas à tolerância de snap e nós virtuais de
centróide) são mapeados para índices inteiros `0..N-1`, a adjacência fica em
listas planas (CSR: `_adj_offsets`, `_adj_arcs`, `_adj_to`), o custo é um
vetor plano paralelo aos arcos **atualizado in-place** entre iterações, e o
Dijkstra (`heapq`, stdlib) opera sobre índices inteiros reutilizando os
buffers internos entre chamadas sem recriar estruturas por iteração (decisão
7b). O mesmo grafo serve às N iterações do MSA/FW/CFW/BFW/SUE e ao AoN de
passada única, preservando integralmente a API pública e os tipos de retorno.

Módulo em Python puro: não importa nada do QGIS e é testável sem ele.
"""

from array import array
from collections.abc import Mapping
import heapq

INFINITY = float('inf')


class _AdjacencyView(Mapping):
    """Visão somente-leitura ``{nó: [índices dos arcos que saem]}`` sobre o CSR.

    Preserva o contrato público de ``Graph.adjacency`` (indexação por nó,
    ``len``, iteração e pertinência) sem manter um ``dict`` de listas separadas
    em memória.
    """

    __slots__ = ('_node_to_idx', '_idx_to_node', '_offsets', '_adj_arcs')

    def __init__(self, node_to_idx, idx_to_node, offsets, adj_arcs):
        self._node_to_idx = node_to_idx
        self._idx_to_node = idx_to_node
        self._offsets = offsets
        self._adj_arcs = adj_arcs

    def __getitem__(self, node):
        idx = self._node_to_idx[node]
        return self._adj_arcs[self._offsets[idx]:self._offsets[idx + 1]]

    def __iter__(self):
        return iter(self._idx_to_node)

    def __len__(self):
        return len(self._idx_to_node)

    def __contains__(self, node):
        return node in self._node_to_idx


class Graph(object):
    """Grafo direcionado de roteamento, com custo por arco mutável.

    Os arcos são indexados por posição; `costs[i]` é o custo corrente do arco
    `arcs[i]` (inicialmente `arc.t0`, o tempo a fluxo livre). A topologia é
    imutável depois da construção — só o vetor de custos muda entre iterações.

    Internamente os nós são mapeados para inteiros `0..N-1` e a adjacência é
    armazenada em formato plano (CSR), com buffers pré-alocados reutilizados a
    cada execução do Dijkstra (decisão 7b).

    Attributes:
        arcs (list): Arcos direcionados (objetos `network.Arc`), na ordem de entrada.
        costs (list): Custo corrente de cada arco, na mesma ordem de `arcs`.
        adjacency (Mapping): Visão `{nó: [índices dos arcos que saem do nó]}`.
    """

    def __init__(self, arcs):
        """Monta a topologia a partir dos arcos direcionados.

        Args:
            arcs (iterable): Arcos direcionados (`network.Arc` ou objetos com
                `arc_id`, `from_node`, `to_node` e `t0`), incluindo os
                conectores de centróide de `network.anchor_centroids`.

        Raises:
            ValueError: se dois arcos compartilharem o mesmo `arc_id`.
        """
        arcs_list = list(arcs)
        self.arcs = arcs_list
        n_arcs = len(arcs_list)
        self.costs = [
            arc.t0 if type(arc.t0) is float else float(arc.t0)
            for arc in arcs_list
        ]

        index_by_id = {}
        node_to_idx = {}
        idx_to_node = []
        get_node = node_to_idx.get
        arc_from = array('I', [0]) * n_arcs
        arc_to = [0] * n_arcs
        counts = []

        for i, arc in enumerate(arcs_list):
            aid = arc.arc_id
            if aid in index_by_id:
                raise ValueError(f"Arco duplicado no grafo: arc_id={aid!r}.")
            index_by_id[aid] = i

            fn = arc.from_node
            u = get_node(fn)
            if u is None:
                u = len(idx_to_node)
                node_to_idx[fn] = u
                idx_to_node.append(fn)
                counts.append(1)
            else:
                counts[u] += 1

            # Um nó só de chegada (sem arco saindo) também precisa existir como
            # destino alcançável do Dijkstra.
            tn = arc.to_node
            v = get_node(tn)
            if v is None:
                v = len(idx_to_node)
                node_to_idx[tn] = v
                idx_to_node.append(tn)
                counts.append(0)

            arc_from[i] = u
            arc_to[i] = v

        n_nodes = len(idx_to_node)
        offsets = array('I', [0]) * (n_nodes + 1)
        cursor = array('I', [0]) * n_nodes
        acc = 0
        for u, c in enumerate(counts):
            offsets[u] = acc
            cursor[u] = acc
            acc += c
        offsets[n_nodes] = acc
        del counts

        adj_arcs = [0] * n_arcs
        adj_to = [0] * n_arcs
        for i, u, v in zip(index_by_id.values(), arc_from, arc_to):
            pos = cursor[u]
            adj_arcs[pos] = i
            adj_to[pos] = v
            cursor[u] = pos + 1
        del arc_from, arc_to, cursor

        self._index_by_id = index_by_id
        self._node_to_idx = node_to_idx
        self._idx_to_node = idx_to_node
        self._adj_offsets = offsets
        self._adj_arcs = adj_arcs
        self._adj_to = adj_to
        self.adjacency = _AdjacencyView(
            node_to_idx, idx_to_node, offsets, adj_arcs
        )

        # Buffers reutilizáveis do Dijkstra (alocados uma vez por grafo, 7b).
        self._dist = [INFINITY] * n_nodes
        self._pred = [-1] * n_nodes
        self._inf_template = [INFINITY] * n_nodes
        self._is_target = bytearray(n_nodes)
        self._heap = []

    def __len__(self):
        """Retorna o número de arcos do grafo."""
        return len(self.arcs)

    @property
    def nodes(self):
        """list: Nós do grafo — tuplas (x, y) arredondadas à tolerância de
        snap, além dos nós virtuais de centróide
        (`(network.CONNECTOR_LINK_ID, zona)`)."""
        return list(self._idx_to_node)

    def has_node(self, node):
        """Informa se o nó existe no grafo.

        Args:
            node (tuple): Nó (x, y) na convenção de `network.node_key`.

        Returns:
            bool: True se o nó pertence ao grafo.
        """
        return node in self._node_to_idx

    def index_of(self, arc_id):
        """Retorna o índice do arco a partir do seu `arc_id`.

        Args:
            arc_id: Identificador do arco direcionado.

        Returns:
            int: Índice em `arcs`/`costs`.

        Raises:
            KeyError: se o `arc_id` não existir no grafo.
        """
        return self._index_by_id[arc_id]

    def cost_of(self, arc_id):
        """Retorna o custo corrente de um arco.

        Args:
            arc_id: Identificador do arco direcionado.

        Returns:
            float: Custo corrente (minutos).
        """
        return self.costs[self._index_by_id[arc_id]]

    def set_cost(self, arc_id, cost):
        """Atualiza in-place o custo de um arco (D4).

        Args:
            arc_id: Identificador do arco direcionado.
            cost (float): Novo custo, não negativo (Dijkstra exige custo >= 0).

        Raises:
            ValueError: se `cost` for negativo.
        """
        value = cost if type(cost) is float else float(cost)
        if value < 0.0:
            raise ValueError(f"Custo negativo não é admitido no Dijkstra: {value!r}.")
        self.costs[self._index_by_id[arc_id]] = value

    def update_costs(self, costs):
        """Atualiza in-place os custos de vários arcos de uma vez.

        Chamada a cada iteração do MSA com os custos realimentados pelo BPR.

        Args:
            costs (dict | list): {arc_id: custo} ou sequência de custos na
                mesma ordem de `arcs`.

        Raises:
            ValueError: se a sequência tiver tamanho diferente de `arcs` ou se
                algum custo for negativo.
        """
        if isinstance(costs, dict):
            for arc_id, cost in costs.items():
                self.set_cost(arc_id, cost)
            return

        if not isinstance(costs, (list, tuple)):
            costs = list(costs)
        n_arcs = len(self.arcs)
        if len(costs) != n_arcs:
            raise ValueError(
                f"Esperados {n_arcs} custos, recebidos {len(costs)}."
            )
        self_costs = self.costs
        for i, cost in enumerate(costs):
            value = cost if type(cost) is float else float(cost)
            if value < 0.0:
                raise ValueError(f"Custo negativo não é admitido no Dijkstra: {value!r}.")
            self_costs[i] = value

    def reset_costs(self):
        """Devolve todos os custos ao tempo de fluxo livre (`t0`).

        Útil para rodar AoN e MSA sobre o mesmo grafo sem reconstruí-lo.
        """
        self_costs = self.costs
        for i, arc in enumerate(self.arcs):
            t0 = arc.t0
            self_costs[i] = t0 if type(t0) is float else float(t0)

    def shortest_paths(self, origin, targets=None):
        """Roda um Dijkstra a partir de `origin` (uma execução por origem, D4).

        Usa `heapq` sobre índices inteiros de nós com remoção preguiçosa
        (entradas obsoletas são descartadas ao serem retiradas) e reutiliza os
        buffers internos do grafo entre chamadas (7b). Se `targets` for
        informado, encerra assim que todos os destinos pedidos estiverem
        fechados.

        Args:
            origin (tuple): Nó de origem.
            targets (iterable | None): Nós de destino de interesse; se None,
                varre o grafo inteiro.

        Returns:
            tuple: (dist, pred_arc)
                dist (dict): {nó: custo mínimo desde `origin`}; nós não
                    alcançados ficam de fora (equivalem a `INFINITY`).
                pred_arc (dict): {nó: índice do arco usado para chegar nele};
                    a origem não aparece. É o **predecessor-arco** que
                    `path_arcs` usa para remontar a rota.

        Raises:
            KeyError: se `origin` não pertencer ao grafo.
        """
        node_to_idx = self._node_to_idx
        s = node_to_idx.get(origin)
        if s is None:
            raise KeyError(f"Nó de origem fora do grafo: {origin!r}.")

        dist = self._dist
        pred = self._pred
        heap = self._heap
        offsets = self._adj_offsets
        adj_arcs = self._adj_arcs
        adj_to = self._adj_to
        costs = self.costs
        idx_to_node = self._idx_to_node
        n_nodes = len(idx_to_node)
        inf = INFINITY

        dist[:] = self._inf_template
        dist[s] = 0.0
        pred[s] = -1
        heap.clear()

        heappush = heapq.heappush
        heappop = heapq.heappop
        reached = 1

        if targets is not None:
            is_target = self._is_target
            target_idxs = []
            get_node = node_to_idx.get
            for t in targets:
                ti = get_node(t)
                if ti is not None and ti != s and not is_target[ti]:
                    is_target[ti] = 1
                    target_idxs.append(ti)
            remaining = len(target_idxs)
            if remaining:
                try:
                    heappush(heap, (0.0, s))
                    while heap:
                        d, u = heappop(heap)
                        if d > dist[u]:
                            continue
                        if is_target[u]:
                            is_target[u] = 0
                            remaining -= 1
                            if not remaining:
                                break
                        for p in range(offsets[u], offsets[u + 1]):
                            v = adj_to[p]
                            ai = adj_arcs[p]
                            cand = d + costs[ai]
                            dv = dist[v]
                            if cand < dv:
                                if dv == inf:
                                    reached += 1
                                dist[v] = cand
                                pred[v] = ai
                                heappush(heap, (cand, v))
                finally:
                    if remaining:
                        for ti in target_idxs:
                            is_target[ti] = 0
        else:
            heappush(heap, (0.0, s))
            while heap:
                d, u = heappop(heap)
                if d > dist[u]:
                    continue
                for p in range(offsets[u], offsets[u + 1]):
                    v = adj_to[p]
                    ai = adj_arcs[p]
                    cand = d + costs[ai]
                    dv = dist[v]
                    if cand < dv:
                        if dv == inf:
                            reached += 1
                        dist[v] = cand
                        pred[v] = ai
                        heappush(heap, (cand, v))

        if reached == n_nodes:
            dist_out = dict(zip(idx_to_node, dist))
            pred_out = dict(zip(idx_to_node, pred))
            del pred_out[origin]
        elif reached * 4 >= n_nodes * 3:
            dist_out = dict(zip(idx_to_node, dist))
            pred_out = dict(zip(idx_to_node, pred))
            del pred_out[origin]
            for u, dv in enumerate(dist):
                if dv == inf:
                    node = idx_to_node[u]
                    del dist_out[node]
                    del pred_out[node]
        else:
            dist_out = {}
            pred_out = {}
            for node, dv, pv in zip(idx_to_node, dist, pred):
                if dv < inf:
                    dist_out[node] = dv
                    if pv >= 0:
                        pred_out[node] = pv

        return dist_out, pred_out

    def path_arcs(self, pred_arc, destination, origin=None):
        """Remonta a rota até `destination` como lista de arcos (D4).

        Args:
            pred_arc (dict): Predecessores-arco devolvidos por `shortest_paths`.
            destination (tuple): Nó de destino.
            origin (tuple | None): Nó de origem do Dijkstra. Informe-o para que
                o auto-par (origem == destino) devolva caminho vazio em vez de
                `None` — a origem nunca tem predecessor.

        Returns:
            list: Arcos, na ordem origem -> destino. Lista vazia se o destino
                for a própria origem; None se o destino for inalcançável
                (grafo desconexo), distinguindo os dois casos.
        """
        get_pred = pred_arc.get
        i = get_pred(destination)
        if i is not None:
            path = []
            arcs = self.arcs
            append = path.append
            while i is not None:
                arc = arcs[i]
                append(arc)
                i = get_pred(arc.from_node)
            path.reverse()
            return path

        if origin is not None and destination == origin:
            return []

        return None

    def path_to(self, origin, destination):
        """Atalho de conveniência: Dijkstra de `origin` e rota até `destination`.

        Para vários destinos a partir da mesma origem, prefira chamar
        `shortest_paths` uma vez e `path_arcs` por destino — é justamente a
        economia de "1 Dijkstra por origem, não por par OD" (D4).

        Args:
            origin (tuple): Nó de origem.
            destination (tuple): Nó de destino.

        Returns:
            tuple: (arcos, custo). `arcos` é None e `custo` é `INFINITY` se o
                destino for inalcançável.
        """
        if origin == destination:
            return [], 0.0

        dist, pred_arc = self.shortest_paths(origin, targets=[destination])
        if destination not in dist:
            return None, INFINITY
        return self.path_arcs(pred_arc, destination), dist[destination]


def build_graph(arcs):
    """Constrói o grafo de roteamento a partir dos arcos direcionados.

    Args:
        arcs (iterable): Arcos de `network.anchor_centroids`: a malha de
            `network.build_network` (com os links divididos nas âncoras
            substituídos pelos pedaços) somada aos conectores de centróide.

    Returns:
        Graph: Grafo pronto para o AoN e para as iterações do MSA.
    """
    return Graph(arcs)


__all__ = ['Graph', 'build_graph', 'INFINITY']
