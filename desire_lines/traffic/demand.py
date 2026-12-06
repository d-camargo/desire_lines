# coding=utf-8
"""Modelo de demanda gravitacional com função de impedância (D2-D6).

Distribui produções e atrações por zona sobre os custos (tempo congestionado em
horas) entre zonas, com função de impedância exponencial, de potência ou gama,
balanceando a matriz em dupla restrição (Furness/IPF). Matrizes são
``dict {(origem, destino): valor}``; custos são ``dict {(origem, destino):
tempo_h}``. Pares inalcançáveis e a diagonal ficam fora dos custos e, portanto,
com demanda 0.

Módulo em Python puro, sem dependências de bibliotecas de SIG.
"""

import math

FUNCOES = ('exponencial', 'potencia', 'gama')


def impedancia(custo, funcao, beta, a=1.0):
    """Avalia a função de impedância ``f(c)`` para um custo ``c`` em horas (D3).

    - ``'exponencial'``: ``exp(-beta * c)``.
    - ``'potencia'``: ``c ** (-beta)``; para ``c <= 0`` o par é ignorado (0.0).
    - ``'gama'``: ``c ** (-a) * exp(-beta * c)``; para ``c <= 0`` o par é
      ignorado (0.0).

    Args:
        custo (float): Tempo congestionado ``c`` em horas.
        funcao (str): ``'exponencial'``, ``'potencia'`` ou ``'gama'``.
        beta (float): Parâmetro ``beta`` da função.
        a (float): Expoente de forma da função gama (padrão 1.0); ignorado nas
            demais funções.

    Returns:
        float: Valor de ``f(c)`` (0.0 quando o par é ignorado).

    Raises:
        ValueError: Se ``funcao`` não for uma das três suportadas.
    """
    if funcao not in FUNCOES:
        raise ValueError(
            f"Função de impedância inválida: {funcao!r}. "
            f"Use uma de: {', '.join(FUNCOES)}."
        )
    c = float(custo)
    if funcao == 'exponencial':
        return math.exp(-beta * c)
    if c <= 0:
        return 0.0
    if funcao == 'potencia':
        return c ** (-beta)
    return c ** (-a) * math.exp(-beta * c)


def furness(semente, producoes, atracoes, max_iter=100, tol=1e-6):
    """Balanceia a semente em dupla restrição pelo método de Furness/IPF (D4).

    Alterna fatores de linha (produções) e de coluna (atrações) até o erro
    relativo máximo das margens ficar abaixo de ``tol``. Se Σatrações diferir
    de Σproduções, as atrações são escaladas para Σproduções (as produções
    mandam) e isso é relatado em ``atracoes_escaladas``. Zona com
    produção/atração > 0 sem nenhum destino/origem alcançável na semente é
    registrada em ``zonas_sem_par`` (e fica fora do cálculo do erro).

    Args:
        semente (dict): ``{(o, d): valor >= 0}``, matriz semente.
        producoes (dict): ``{zona: produção}``.
        atracoes (dict): ``{zona: atração}``.
        max_iter (int): Máximo de iterações (padrão 100).
        tol (float): Tolerância do erro relativo máximo das margens (padrão
            1e-6).

    Returns:
        tuple[dict, dict]: ``(matriz, info)``. ``matriz`` é ``{(o, d): valor}``
        apenas com valores > 0. ``info`` tem ``iteracoes``, ``erro_margem``,
        ``convergiu``, ``atracoes_escaladas`` (bool) e ``zonas_sem_par``
        (lista de ``(papel, zona)`` com ``papel`` em ``'origem'``/``'destino'``).
    """
    prod = {z: float(v) for z, v in producoes.items() if v is not None and v > 0}
    atr = {z: float(v) for z, v in atracoes.items() if v is not None and v > 0}

    total_prod = sum(prod.values())
    total_atr = sum(atr.values())
    escaladas = False
    if total_prod > 0 and total_atr > 0 and abs(total_atr - total_prod) > 1e-9 * total_prod:
        fator = total_prod / total_atr
        atr = {z: v * fator for z, v in atr.items()}
        escaladas = True

    pares = {
        (o, d): float(v) for (o, d), v in semente.items()
        if v is not None and v > 0
    }
    tem_linha = {o for (o, _d) in pares}
    tem_coluna = {d for (_o, d) in pares}

    zonas_sem_par = []
    for z in prod:
        if z not in tem_linha:
            zonas_sem_par.append(('origem', z))
    for z in atr:
        if z not in tem_coluna:
            zonas_sem_par.append(('destino', z))
    zonas_sem_par.sort(key=lambda x: (x[0], isinstance(x[1], str), x[1]))

    alvo_l = {z: v for z, v in prod.items() if z in tem_linha}
    alvo_c = {z: v for z, v in atr.items() if z in tem_coluna}
    pares = {k: v for k, v in pares.items() if k[0] in alvo_l and k[1] in alvo_c}

    matriz = dict(pares)
    erro = float('inf') if matriz else 0.0
    iteracoes = 0
    convergiu = not matriz

    def _erro_margens(m):
        soma_l = {}
        soma_c = {}
        for (o, d), v in m.items():
            soma_l[o] = soma_l.get(o, 0.0) + v
            soma_c[d] = soma_c.get(d, 0.0) + v
        e = 0.0
        for z, alvo in alvo_l.items():
            e = max(e, abs(soma_l.get(z, 0.0) - alvo) / alvo)
        for z, alvo in alvo_c.items():
            e = max(e, abs(soma_c.get(z, 0.0) - alvo) / alvo)
        return e

    while matriz and iteracoes < max_iter:
        iteracoes += 1
        soma_l = {}
        for (o, _d), v in matriz.items():
            soma_l[o] = soma_l.get(o, 0.0) + v
        matriz = {
            (o, d): v * alvo_l[o] / soma_l[o] for (o, d), v in matriz.items()
        }
        soma_c = {}
        for (_o, d), v in matriz.items():
            soma_c[d] = soma_c.get(d, 0.0) + v
        matriz = {
            (o, d): v * alvo_c[d] / soma_c[d] for (o, d), v in matriz.items()
        }
        erro = _erro_margens(matriz)
        if erro < tol:
            convergiu = True
            break

    info = {
        'iteracoes': iteracoes,
        'erro_margem': erro,
        'convergiu': convergiu,
        'atracoes_escaladas': escaladas,
        'zonas_sem_par': zonas_sem_par,
    }
    return matriz, info


def distribuir(producoes, atracoes, custos, funcao, beta, a=1.0, **furness_kw):
    """Distribui produções e atrações sobre os custos (gravitacional + Furness).

    A semente de cada par ``(o, d)`` com custo conhecido (``o != d``) é
    ``f(custo)`` (:func:`impedancia`); pares sem custo ficam com demanda 0. A
    semente é então balanceada por :func:`furness`.

    Args:
        producoes (dict): ``{zona: produção}``.
        atracoes (dict): ``{zona: atração}``.
        custos (dict): ``{(o, d): tempo_h}``.
        funcao (str): ``'exponencial'``, ``'potencia'`` ou ``'gama'``.
        beta (float): Parâmetro ``beta`` da função.
        a (float): Expoente de forma da gama (padrão 1.0).
        **furness_kw: Repassados a :func:`furness` (``max_iter``, ``tol``).

    Returns:
        tuple[dict, dict]: ``(matriz, info)`` de :func:`furness`.

    Raises:
        ValueError: Se ``funcao`` for inválida.
    """
    if funcao not in FUNCOES:
        raise ValueError(
            f"Função de impedância inválida: {funcao!r}. "
            f"Use uma de: {', '.join(FUNCOES)}."
        )
    semente = {}
    for (o, d), c in custos.items():
        if o == d or c is None:
            continue
        if not (producoes.get(o) or 0) > 0 or not (atracoes.get(d) or 0) > 0:
            continue
        f = impedancia(c, funcao, beta, a)
        if f > 0:
            semente[(o, d)] = f
    return furness(semente, producoes, atracoes, **furness_kw)


def tempo_medio(matriz, custos):
    """Tempo médio de viagem ponderado pela demanda (em horas).

    Considera apenas os pares presentes em ``matriz`` **e** em ``custos``.

    Args:
        matriz (dict): ``{(o, d): demanda}``.
        custos (dict): ``{(o, d): tempo_h}``.

    Returns:
        float: ``Σ T·c / Σ T`` (0.0 se a demanda considerada for nula).
    """
    total = 0.0
    soma = 0.0
    for par, t in matriz.items():
        c = custos.get(par)
        if c is None or t is None or t <= 0:
            continue
        total += t
        soma += t * c
    return soma / total if total > 0 else 0.0


__all__ = ['impedancia', 'furness', 'distribuir', 'tempo_medio']
