# coding=utf-8
"""Trabalhador isolado para a carga All-or-Nothing com SciPy.

Módulo sem dependência do pacote `desire_lines` nem do QGIS, mantido fora da
árvore de pacotes para ser importado pelo nome top-level `dl_aon_trabalhador`
(via `sys.path`). Assim, processos filhos podem carregar apenas numpy e SciPy,
sem disparar `desire_lines/__init__.py`.
"""

import numpy as np


def carrega_origens(
    mat, keys_sorted, chosen, num_arcs, origens, rows, dests, mass
):
    """Executa Dijkstra e acumula fluxos para um lote de origens.

    Args:
        mat: Matriz CSR `(n, n)` de custos por par de nós.
        keys_sorted: Chaves `from * n + to` em ordem crescente.
        chosen: Índice do arco correspondente a cada entrada de `keys_sorted`.
        num_arcs: Quantidade total de arcos do grafo.
        origens: Índices de nó das origens do lote (1D, `int64`).
        rows: Posição (`0..len(origens)-1`) da origem de cada par OD do lote.
        dests: Índice de nó do destino de cada par OD do lote.
        mass: Demanda de cada par OD do lote (`float64`).

    Returns:
        tuple: `(flows, allocated, unreachable)` onde `flows` é um array
            `float64` de tamanho `num_arcs`.
    """
    flows = np.zeros(num_arcs, dtype=np.float64)
    if not len(origens) or not len(rows):
        return flows, 0, 0

    # Import tardio: o módulo precisa ser importável sem SciPy (smoke do QGIS).
    from scipy.sparse.csgraph import dijkstra as _cs_dijkstra
    n = int(mat.shape[0])
    dist, pred = _cs_dijkstra(
        mat, directed=True, indices=origens, return_predecessors=True)

    ok = np.isfinite(dist[rows, dests])
    allocated = int(ok.sum())
    unreachable = int((~ok).sum())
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

    return flows, allocated, unreachable
