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

Paralelismo: a carga roda em `AON_TRABALHADORES` (2) processos `spawn`
separados, porque o `scipy.sparse.csgraph.dijkstra` NÃO libera o GIL (medido em
2026-12-13, SciPy 1.17.1, n=5000, 400 origens: threads 1,01× contra serial em 2
vCPU). Cada trabalhador recebe um bloco contíguo de origens; o executor é
persistente e reaproveitado entre iterações. `_MAX_CELULAS` é dividido pelo
número de trabalhadores, então o pico somado de dist/pred continua ≈ 240 MB.
Abaixo de `_MIN_CELULAS_PARALELO` a carga é serial. Qualquer falha do modo
paralelo faz voltar ao serial pelo resto da sessão e registra um aviso em
'Desire Lines'. `encerrar_trabalhadores()` mata os processos (atexit, unload e
fim de cada execução do painel).

Se numpy/SciPy não estiverem instalados, `DISPONIVEL` fica False e quem chama
deve usar o Dijkstra em Python puro de `graph.py`.
"""

import atexit
import math
import multiprocessing
import os
import shutil
import sys
import warnings
from concurrent.futures import ProcessPoolExecutor

_DIR_PARALELO = os.path.join(
    os.path.dirname(os.path.abspath(__file__)), '_paralelo')
if _DIR_PARALELO not in sys.path:
    sys.path.append(_DIR_PARALELO)

try:
    import numpy as np
    from scipy.sparse import csr_matrix
    import dl_aon_trabalhador
    DISPONIVEL = True
except ImportError:  # SciPy não vem em todas as instalações do QGIS
    np = None
    dl_aon_trabalhador = None
    DISPONIVEL = False

# Limite TOTAL (somado entre os trabalhadores) de células (origens × nós) das
# matrizes dist/pred. Cada célula ocupa 8 B (dist) + 4 B (pred): 20 milhões
# ≈ 240 MB no pico.
_MAX_CELULAS = 20_000_000

# Número de processos da carga AoN (1 = serial; sem opção na interface).
AON_TRABALHADORES = 2

# Abaixo de origens × nós isto, o custo de IPC não compensa; os testes zeram
# este valor para forçar o modo paralelo.
_MIN_CELULAS_PARALELO = 1_000_000

_EXECUTOR = None
_PARALELO_DESATIVADO = False


def _avisar(msg):
    """Registra um aviso no log do QGIS (ou `warnings` fora do QGIS)."""
    try:
        from qgis.core import Qgis, QgsMessageLog
    except ImportError:
        warnings.warn(msg, RuntimeWarning, stacklevel=2)
        return
    QgsMessageLog.logMessage(msg, 'Desire Lines', Qgis.MessageLevel.Warning)


def _python_executavel():
    """Interpretador Python para os trabalhadores `spawn`.

    Dentro do QGIS `sys.executable` é o `qgis`, não o Python; nesse caso procura
    o interpretador ao lado. Devolve None quando `sys.executable` já é Python.
    """
    if os.path.basename(sys.executable).lower().startswith('python'):
        return None
    candidatos = []
    base = getattr(sys, '_base_executable', '')
    if base and os.path.basename(base).lower().startswith('python'):
        candidatos.append(base)
    candidatos.extend([
        os.path.join(sys.exec_prefix, 'python.exe'),
        os.path.join(sys.exec_prefix, 'python3.exe'),
        os.path.join(sys.exec_prefix, 'bin', 'python3'),
        os.path.join(sys.exec_prefix, 'bin', 'python'),
        shutil.which('python3'),
        shutil.which('python'),
    ])
    for cand in candidatos:
        if cand and os.path.isfile(cand):
            return cand
    raise RuntimeError('Python executable for the AoN workers not found.')


def _executor():
    """Executor persistente (criado sob demanda) dos trabalhadores AoN."""
    global _EXECUTOR
    if _EXECUTOR is None:
        ctx = multiprocessing.get_context('spawn')
        exe = _python_executavel()
        if exe:
            ctx.set_executable(exe)
        _EXECUTOR = ProcessPoolExecutor(
            max_workers=AON_TRABALHADORES, mp_context=ctx)
    return _EXECUTOR


def encerrar_trabalhadores(reativar=False):
    """Mata os processos trabalhadores para que não retenham RAM entre execuções.

    Idempotente. Com `reativar=True` também reabilita o modo paralelo, caso
    tenha sido desativado por uma falha anterior.
    """
    global _EXECUTOR, _PARALELO_DESATIVADO
    ex, _EXECUTOR = _EXECUTOR, None
    if reativar:
        _PARALELO_DESATIVADO = False
    if ex is None:
        return
    try:
        if hasattr(ex, 'terminate_workers'):
            ex.terminate_workers()
        else:
            for proc in list((getattr(ex, '_processes', None) or {}).values()):
                proc.terminate()
            ex.shutdown(wait=True, cancel_futures=True)
    except Exception as exc:
        warnings.warn(
            'Failed to terminate AoN workers: {}: {}'.format(
                type(exc).__name__, exc), RuntimeWarning, stacklevel=2)


atexit.register(encerrar_trabalhadores)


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

    trab = max(1, int(AON_TRABALHADORES))
    lote = max(1, min(_MAX_CELULAS // trab // max(n, 1),
                      math.ceil(len(orig_rows) / trab)))
    lotes = _lotes(orig_rows, pair_row, od.pair_dest, od.pair_flow, lote, trab)

    paralelo = (trab > 1 and not _PARALELO_DESATIVADO
                and len(orig_rows) >= 2
                and len(orig_rows) * n >= _MIN_CELULAS_PARALELO)
    resultado = None
    if paralelo:
        resultado = _carrega_paralelo(mat, keys_sorted, chosen, num_arcs, lotes)
    if resultado is None:
        # Serial: soma lote a lote, sem guardar todos os vetores de fluxo.
        allocated = 0
        unreachable = 0
        for b in lotes:
            f_lote, al, inalc = dl_aon_trabalhador.carrega_origens(
                mat, keys_sorted, chosen, num_arcs, *b)
            flows += f_lote
            allocated += al
            unreachable += inalc
    else:
        flows, allocated, unreachable = resultado

    return flows.tolist(), _stats(allocated, unreachable, od.ignored)


def _lotes(orig_rows, pair_row, pair_dest, pair_flow, lote, trab):
    """Divide as origens em `trab` blocos contíguos, cada um em sublotes.

    Os pares estão agrupados por linha (ordem de inserção), então cada sublote
    de origens corresponde a uma fatia contígua dos pares.

    Returns:
        list: tuplas (origens, linhas, destinos, massas) por sublote.
    """
    total = len(orig_rows)
    bloco = math.ceil(total / trab)
    lotes = []
    for ini_bloco in range(0, total, bloco):
        fim_bloco = min(ini_bloco + bloco, total)
        for ini in range(ini_bloco, fim_bloco, lote):
            fim = min(ini + lote, fim_bloco)
            a, z = np.searchsorted(pair_row, [ini, fim])
            lotes.append((orig_rows[ini:fim], pair_row[a:z] - ini,
                          pair_dest[a:z], pair_flow[a:z]))
    return lotes


def _carrega_paralelo(mat, keys_sorted, chosen, num_arcs, lotes):
    """Executa os sublotes no pool de processos.

    Returns:
        tuple | None: (fluxos, alocado, inalcançável), ou None se o modo
            paralelo falhou (então quem chama refaz em serial).
    """
    global _PARALELO_DESATIVADO
    try:
        ex = _executor()
        futuros = [ex.submit(dl_aon_trabalhador.carrega_origens,
                             mat, keys_sorted, chosen, num_arcs, *b)
                   for b in lotes]
        flows = np.zeros(num_arcs, dtype=np.float64)
        allocated = unreachable = 0
        for f in futuros:  # na ordem de envio, para soma determinística
            fl, al, inalc = f.result()
            flows += fl
            allocated += al
            unreachable += inalc
        return flows, allocated, unreachable
    except Exception as exc:
        encerrar_trabalhadores()
        _PARALELO_DESATIVADO = True
        _avisar('Parallel all-or-nothing load failed ({}: {}); falling back to '
                'a single core for the rest of this QGIS session.'.format(
                    type(exc).__name__, exc))
        return None
    except BaseException:
        encerrar_trabalhadores()
        raise
