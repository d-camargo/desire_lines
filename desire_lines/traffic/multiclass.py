# coding=utf-8
"""Alocação multiclasse de tráfego em equilíbrio, em UCP (issue #4).

Modelo (decisões fixas):

1. **Equilíbrio multiclasse em UCP.** Todas as classes enxergam o mesmo custo:
   o BPR sobre o fluxo **total em UCP**, ``v_ucp = Σ_c UCP_c · x_c``, com ``x_c``
   em veículos. O AoN carrega todas as classes nos mesmos caminhos mínimos (um
   Dijkstra por origem para todas as classes). Em MSA/FW/CFW/BFW o passo λ e
   os coeficientes (α do CFW; β do BFW) são calculados sobre os vetores totais
   em UCP, exatamente como no classe única, e aplicados **igualmente a cada
   classe**: ``x_c ← x_c + λ·(s_c − x_c)``. O gap relativo usa os totais em UCP.
2. **Capacidade em UCP/h** (ver `network.build_network(capacidade_em_ucp=True)`):
   os pesados já entram pela UCP, então a capacidade HCM é calculada sem f_HV.
3. **Fator K**: converte demanda diária (VMDa) em demanda de hora de pico
   (`aplicar_fator_k`).

Módulo em Python puro: não importa nada do QGIS. O comportamento do
`assignment.py` em classe única não é alterado; aqui só se reaproveitam as suas
funções (BPR, busca linear, coeficientes CFW/BFW).
"""

from collections import namedtuple

from . import progresso
from . import vdf
from .assignment import (
    VALID_METHODS,
    RESTART_LAMBDA,
    _bfw_coefs,
    _cfw_alpha,
    _comb,
    _grava_registro,
    _line_search_fw,
    _unit,
)

# Uma classe de demanda: `od_pairs` são triplas (nó_o, nó_d, veículos).
Classe = namedtuple('Classe', ['nome', 'od_pairs', 'ucp', 'pesado'])

# Preset do PNT: (nome da matriz, UCP, pesado).
# Classes: DNIT (2018), Síntese do desenvolvimento técnico-científico da
# metodologia do VMDa: matrizes da Pesquisa Nacional de Tráfego (PNT) 2016-2017
# em Veículos Leves (L), Pesados_I (P_I), caminhões e ônibus com até 4 eixos, e
# Pesados_II (P_II), caminhões com 5 ou mais eixos.
# UCP: DNIT (2026), Síntese da metodologia para estimativa do VMDa 2025,
# item iii: PCE 1 para Leves e 2 para Pesados. O DNIT agrega P_I e P_II em
# Pesados; por isso os dois recebem 2.
PRESET_PNT = [
    ('Matriz_L', 1.0, False),
    ('Matriz_P_I', 2.0, True),
    ('Matriz_P_II', 2.0, True),
]

# Fator K do preset: K = 0,10 é a razão cap/hora ÷ cap/dia da Tabela 3.1 do
# DNIT (2023–2026), uma inferência e não um parâmetro declarado. O K não é
# parâmetro do modelo do DNIT; com capacidade diária na camada, o caminho
# equivalente é `Unidade da capacidade = veh/dia`.
PRESET_PNT_K = 0.10


def fator_conversao(k=None, d=None):
    """Combina fator de hora de pico K e divisão direcional D num único fator.

    Quando ambos são ``None``, devolve ``None`` (nenhuma conversão a aplicar).
    Caso contrário, devolve o produto dos fatores informados, sempre em ``(0, 1]``.

    Args:
        k (float | None): Fator de hora de pico K, com ``0 < K <= 1``, ou None.
        d (float | None): Divisão direcional D, com ``0.5 <= D <= 1``, ou None.

    Returns:
        float | None: Fator combinado em ``(0, 1]``, ou ``None`` se ambos forem None.

    Raises:
        ValueError: se K estiver fora de ``(0, 1]`` ou D fora de ``[0.5, 1]``.
    """
    if k is None and d is None:
        return None
    fator = 1.0
    if k is not None:
        if isinstance(k, bool):
            raise ValueError("Fator K inválido: {!r}. Esperado 0 < K <= 1.".format(k))
        try:
            k_val = float(k)
        except (TypeError, ValueError):
            raise ValueError("Fator K inválido: {!r}. Esperado 0 < K <= 1.".format(k))
        if not (0.0 < k_val <= 1.0):
            raise ValueError("Fator K inválido: {!r}. Esperado 0 < K <= 1.".format(k))
        fator *= k_val
    if d is not None:
        if isinstance(d, bool):
            raise ValueError("Fator D inválido: {!r}. Esperado 0.5 <= D <= 1.".format(d))
        try:
            d_val = float(d)
        except (TypeError, ValueError):
            raise ValueError("Fator D inválido: {!r}. Esperado 0.5 <= D <= 1.".format(d))
        if not (0.5 <= d_val <= 1.0):
            raise ValueError("Fator D inválido: {!r}. Esperado 0.5 <= D <= 1.".format(d))
        fator *= d_val
    return fator


def aplicar_fator_k(classes, k):
    """Multiplica a demanda de todas as classes pelo fator de hora de pico K.

    Converte demanda diária (VMDa) em demanda de hora de pico: ``x_hora = K · x_dia``.

    Args:
        classes (iterable): Objetos `Classe`.
        k (float): Fator K, com 0 < K <= 1.

    Returns:
        list: Novas `Classe` (as originais não são alteradas) com demanda × K.

    Raises:
        ValueError: se K não for um número com 0 < K <= 1.
    """
    try:
        k_val = float(k)
    except (TypeError, ValueError):
        raise ValueError("Fator K inválido: {!r}. Esperado 0 < K <= 1.".format(k))
    if not (0.0 < k_val <= 1.0):
        raise ValueError("Fator K inválido: {!r}. Esperado 0 < K <= 1.".format(k))
    novas = []
    for classe in classes:
        pares = [(o, d, float(f) * k_val) for o, d, f in classe.od_pairs]
        novas.append(classe._replace(od_pairs=pares))
    return novas


def _validar_classes(classes):
    """Valida e devolve a lista de classes (nomes únicos, UCP > 0)."""
    classes = list(classes or [])
    if not classes:
        raise ValueError("É preciso ao menos uma classe de demanda.")
    nomes = set()
    for classe in classes:
        if classe.nome in nomes:
            raise ValueError("Nome de classe repetido: {!r}.".format(classe.nome))
        nomes.add(classe.nome)
        try:
            ucp = float(classe.ucp)
        except (TypeError, ValueError):
            raise ValueError(
                "UCP inválida na classe {!r}: {!r}.".format(classe.nome, classe.ucp))
        if not ucp > 0.0:
            raise ValueError(
                "UCP deve ser > 0 na classe {!r}: {!r}.".format(classe.nome, classe.ucp))
    return classes


def _resolver_no(zone_node, z):
    """Resolve a zona `z` para um nó do grafo (mesma regra de `aon_load`)."""
    if zone_node is None:
        return z
    if callable(zone_node):
        return zone_node(z)
    if isinstance(zone_node, dict):
        return zone_node.get(z)
    return getattr(zone_node, 'get', lambda k: None)(z)


def aon_load_multi(graph, custos, classes, zone_node=None):
    """All-or-Nothing multiclasse: um Dijkstra por origem para todas as classes.

    Mesmas regras de `assignment.aon_load` para pares ignorados (fluxo <= 0,
    origem == destino, nó fora da rede) e inalcançáveis, contados por par e por
    classe.

    Args:
        graph (Graph): Grafo direcionado.
        custos (list | None): Custos por arco; se informado, atualiza o grafo.
        classes (iterable): Objetos `Classe`.
        zone_node (dict | callable | None): Mapeamento zona -> nó (ver `aon_load`).

    Returns:
        tuple: (fluxos, stats)
            fluxos (dict): {nome da classe: [veículos por arco]}.
            stats (dict): `allocated`/`unreachable`/`ignored` (somados nas classes,
                com os aliases em português) e `por_classe`
                {nome: {'allocated', 'unreachable', 'ignored'}}.
    """
    classes = list(classes)
    if custos is not None:
        graph.update_costs(custos)

    n_arcs = len(graph.arcs)
    fluxos = {c.nome: [0.0] * n_arcs for c in classes}
    por_classe = {c.nome: {'allocated': 0, 'unreachable': 0, 'ignored': 0}
                  for c in classes}

    # origem -> [(classe, destino, fluxo)]
    por_origem = {}
    for classe in classes:
        for o_zone, d_zone, flow in classe.od_pairs or []:
            por_origem.setdefault(o_zone, []).append((classe.nome, d_zone, float(flow)))

    for o_zone, itens in por_origem.items():
        u = _resolver_no(zone_node, o_zone)
        if u is None or not graph.has_node(u):
            for nome, _d, _f in itens:
                por_classe[nome]['ignored'] += 1
            continue

        alvos = set()
        for nome, d_zone, flow in itens:
            if flow <= 0.0:
                continue
            v = _resolver_no(zone_node, d_zone)
            if v is not None and graph.has_node(v) and v != u:
                alvos.add(v)

        dist, pred_arc = graph.shortest_paths(u, targets=alvos) if alvos else ({}, {})

        for nome, d_zone, flow in itens:
            if flow <= 0.0:
                por_classe[nome]['ignored'] += 1
                continue
            v = _resolver_no(zone_node, d_zone)
            if v is None or not graph.has_node(v) or v == u:
                por_classe[nome]['ignored'] += 1
                continue
            caminho = graph.path_arcs(pred_arc, v, origin=u)
            if caminho is None:
                por_classe[nome]['unreachable'] += 1
            else:
                vetor = fluxos[nome]
                for arc in caminho:
                    vetor[graph.index_of(arc.arc_id)] += flow
                por_classe[nome]['allocated'] += 1

    allocated = sum(s['allocated'] for s in por_classe.values())
    unreachable = sum(s['unreachable'] for s in por_classe.values())
    ignored = sum(s['ignored'] for s in por_classe.values())
    stats = {
        'allocated': allocated,
        'unreachable': unreachable,
        'ignored': ignored,
        'alocados': allocated,
        'inalcancaveis': unreachable,
        'ignorados': ignored,
        'por_classe': por_classe,
    }
    return fluxos, stats


def _total_ucp(classes, vetores):
    """Fluxo total em UCP: Σ_c UCP_c · x_c, arco a arco."""
    n = len(next(iter(vetores.values())))
    total = [0.0] * n
    for classe in classes:
        ucp = float(classe.ucp)
        vetor = vetores[classe.nome]
        for i in range(n):
            total[i] += ucp * vetor[i]
    return total


def _combinar(classes, termos):
    """Combinação linear por classe: Σ coef · vetores[nome] para cada classe.

    Args:
        termos (list): [(coeficiente, {nome: vetor})].
    """
    n = len(next(iter(termos[0][1].values())))
    saida = {}
    for classe in classes:
        nome = classe.nome
        vetor = [0.0] * n
        for coef, vetores in termos:
            fonte = vetores[nome]
            for i in range(n):
                vetor[i] += coef * fonte[i]
        saida[nome] = vetor
    return saida


def _passo(classes, x, novo, lam):
    """x_c ← x_c + λ·(novo_c − x_c) para cada classe."""
    saida = {}
    for classe in classes:
        xc = x[classe.nome]
        nc = novo[classe.nome]
        saida[classe.nome] = [xc[i] + lam * (nc[i] - xc[i]) for i in range(len(xc))]
    return saida


def _stats_finais(last_stats, classes, x, metodo, historico):
    """Monta os `stats` de saída (contrato da D10 mais os campos multiclasse)."""
    stats = dict(last_stats)
    stats['gap'] = historico[-1]['gap']
    stats['method'] = metodo
    stats['metodo'] = metodo
    stats['iterations'] = len(historico)
    stats['iteracoes'] = len(historico)
    stats['fluxos_classe'] = {c.nome: list(x[c.nome]) for c in classes}
    stats['classes'] = [(c.nome, float(c.ucp), bool(c.pesado)) for c in classes]
    return stats


def assign_multiclasse(
    graph,
    arcs=None,
    classes=None,
    method='bfw',
    zone_node=None,
    max_iter=10,
    gap_tol=0.01,
    alpha=0.15,
    beta=4.0,
    progress=None,
    registro=None,
):
    """Alocação multiclasse (AoN, MSA, FW, CFW ou BFW) com custo BPR em UCP.

    Mesmo contrato da D10: devolve `(fluxos, historico, stats)`, onde `fluxos`
    é o fluxo **total em UCP** por arco (a capacidade dos arcos deve estar em
    UCP/h). Em `stats`: `fluxos_classe` ({nome: [veículos por arco]}),
    `classes` ([(nome, ucp, pesado)]) e os campos usuais (`metodo`, `gap`,
    `iteracoes`...). A sequência de direções e o reinício do CFW/BFW são os de
    `assignment._assign_conjugado`, calculados sobre os totais em UCP.

    Args:
        graph (Graph): Grafo direcionado.
        arcs (list | None): Arcos na ordem do grafo; None usa `graph.arcs`.
        classes (iterable): Objetos `Classe`.
        method (str): Um de `assignment.VALID_METHODS`, exceto `'sue'`
            (SUE é classe única).
        zone_node (dict | callable | None): Mapeamento zona -> nó.
        max_iter (int): Máximo de iterações.
        gap_tol (float): Tolerância do gap relativo.
        alpha (float): alpha global do BPR.
        beta (float): beta global do BPR.
        progress (callable | None): `progress(iter, max_iter)`.
        registro (dict | None): Ver `assignment.assign_aon` (D2). Os pesos valem
            para todas as classes: fluxos_classe[nome] = Σ pesos·AoN(custos, classe).

    Returns:
        tuple: (fluxos_ucp_total, historico, stats)

    Raises:
        ValueError: método desconhecido, `method='sue'` (o SUE de Dial é
            classe única — use `assignment.assign(method='sue', theta=...)`
            com a demanda agregada), classes vazias/repetidas ou UCP <= 0.
    """
    metodo = str(method).lower() if method else 'bfw'
    if metodo not in VALID_METHODS:
        raise ValueError(
            "Método de alocação desconhecido: {!r}. Métodos válidos: {}".format(
                method, ', '.join(VALID_METHODS)))
    if metodo == 'sue':
        raise ValueError(
            "O método SUE (carregamento estocástico de Dial) é classe única e "
            "não é suportado por assign_multiclasse; agregue a demanda e use "
            "assignment.assign(method='sue', theta=...)."
        )
    classes = _validar_classes(classes)
    if arcs is None:
        arcs = graph.arcs

    n = len(arcs)
    t0_costs = [float(arc.t0) for arc in arcs]
    capacities = [float(arc.capacity) for arc in arcs]
    specs = vdf.especificacoes(arcs, alpha=alpha, beta=beta)

    x, last_stats = aon_load_multi(graph, t0_costs, classes, zone_node=zone_node)
    historico = [{'iter': 1, 'max_diff': 0.0, 'gap': None}]
    if registro is not None:
        reg_custos = [list(t0_costs)]
        w_x = [1.0]
        w_s = None
        w_sp = None
    progresso.notificar(progress, 1, 1 if metodo == 'aon' else max_iter, gap=None)

    if metodo == 'aon':
        if registro is not None:
            _grava_registro(registro, reg_custos, w_x)
        stats = _stats_finais(last_stats, classes, x, 'aon', historico)
        stats['iterations'] = 1
        stats['iteracoes'] = 1
        return _total_ucp(classes, x), historico, stats

    s = None          # direção-alvo mais recente (por classe)
    s_prev = None     # a anterior
    lam_prev = 0.0
    so_cfw = False
    conjugado = metodo in ('cfw', 'bfw')
    bi = metodo == 'bfw'

    for k in range(2, max_iter + 1):
        x_tot = _total_ucp(classes, x)
        times = [
            vdf.tempo(specs[i], t0_costs[i], x_tot[i], capacities[i])
            for i in range(n)
        ]
        y, last_stats = aon_load_multi(graph, times, classes, zone_node=zone_node)
        y_tot = _total_ucp(classes, y)
        if registro is not None:
            reg_custos.append(list(times))
            w_y = _unit(len(reg_custos) - 1, len(reg_custos))

        sum_x_t = sum(x_tot[i] * times[i] for i in range(n))
        sum_y_t = sum(y_tot[i] * times[i] for i in range(n))
        gap = (sum_x_t - sum_y_t) / sum_x_t if sum_x_t > 0.0 else 0.0

        if metodo == 'msa':
            lam = 1.0 / float(k)
            x_next = _passo(classes, x, y, lam)
            if registro is not None:
                w_x = _comb((1.0 - lam, w_x), (lam, w_y))
            x_next_tot = _total_ucp(classes, x_next)
            max_diff = max((abs(x_next_tot[i] - x_tot[i]) for i in range(n)), default=0.0)
            historico.append({'iter': k, 'max_diff': max_diff, 'gap': gap})
            x = x_next
            progresso.notificar(progress, k, max_iter, gap=gap)
            if 0.0 <= gap <= gap_tol:
                break
            continue

        if 0.0 <= gap <= gap_tol:
            historico.append({'iter': k, 'max_diff': 0.0, 'gap': gap,
                              'passo': 0.0, 'direcao': 'fw' if not conjugado else 'fw'})
            progresso.notificar(progress, k, max_iter, gap=gap)
            break

        if not conjugado:
            direcao = 'fw'
            novo = y
            novo_tot = y_tot
            if registro is not None:
                w_novo = w_y
            lam = _line_search_fw(
                x_tot, novo_tot, t0_costs, capacities, specs=specs, max_evals=30)
        else:
            if s is None:
                direcao = 'fw'
                novo = {c.nome: list(y[c.nome]) for c in classes}
                if registro is not None:
                    w_novo = w_y
            else:
                s_tot = _total_ucp(classes, s)
                h = [
                    vdf.derivada(specs[i], t0_costs[i], x_tot[i], capacities[i])
                    for i in range(n)
                ]
                usa_bfw = bi and s_prev is not None and not so_cfw and lam_prev < RESTART_LAMBDA
                if usa_bfw:
                    direcao = 'bfw'
                    sp_tot = _total_ucp(classes, s_prev)
                    b0, b1, b2 = _bfw_coefs(x_tot, y_tot, s_tot, sp_tot, lam_prev, h)
                    novo = _combinar(classes, [(b0, y), (b1, s), (b2, s_prev)])
                    if registro is not None:
                        w_novo = _comb((b0, w_y), (b1, w_s), (b2, w_sp))
                else:
                    direcao = 'cfw'
                    a = _cfw_alpha(x_tot, y_tot, s_tot, h)
                    novo = _combinar(classes, [(a, s), (1.0 - a, y)])
                    if registro is not None:
                        w_novo = _comb((a, w_s), (1.0 - a, w_y))
            novo_tot = _total_ucp(classes, novo)
            lam = _line_search_fw(
                x_tot, novo_tot, t0_costs, capacities, specs=specs, max_evals=30)
            reinicio = False
            if lam == 0.0 and direcao != 'fw':
                direcao = 'fw'
                novo = {c.nome: list(y[c.nome]) for c in classes}
                novo_tot = y_tot
                lam = _line_search_fw(
                    x_tot, novo_tot, t0_costs, capacities,
                    specs=specs, max_evals=30)
                reinicio = True
                if registro is not None:
                    w_novo = w_y

        x_next = _passo(classes, x, novo, lam)
        x_next_tot = _total_ucp(classes, x_next)
        max_diff = max((abs(x_next_tot[i] - x_tot[i]) for i in range(n)), default=0.0)
        historico.append({'iter': k, 'max_diff': max_diff, 'gap': gap,
                          'passo': lam, 'direcao': direcao})

        if conjugado:
            s_prev = s
            s = novo
            so_cfw = reinicio
            lam_prev = lam
        x = x_next
        if registro is not None:
            w_x = _comb((1.0 - lam, w_x), (lam, w_novo))
            if conjugado:
                w_sp = w_s
                w_s = w_novo

        progresso.notificar(progress, k, max_iter, gap=gap)

    if registro is not None:
        _grava_registro(registro, reg_custos, w_x)
    stats = _stats_finais(last_stats, classes, x, metodo, historico)
    return _total_ucp(classes, x), historico, stats


__all__ = [
    'Classe',
    'PRESET_PNT',
    'PRESET_PNT_K',
    'aplicar_fator_k',
    'aon_load_multi',
    'assign_multiclasse',
    'fator_conversao',
]
