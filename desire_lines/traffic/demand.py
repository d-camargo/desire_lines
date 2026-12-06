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


def _margens(matriz, custos):
    """Produções e atrações da matriz, só nos pares com custo e fora da diagonal."""
    prod = {}
    atr = {}
    for (o, d), t in matriz.items():
        if o == d or t is None or t <= 0 or custos.get((o, d)) is None:
            continue
        prod[o] = prod.get(o, 0.0) + t
        atr[d] = atr.get(d, 0.0) + t
    return prod, atr


def calibrar(
    matriz_obs, custos, funcao, a=1.0, tol=1e-4, max_iter=100,
    beta_min=1e-6, beta_max=50.0, **furness_kw
):
    """Calibra ``beta`` pelo tempo médio de viagem observado (D5, Hyman simplificado).

    Busca ``beta > 0`` tal que o tempo médio ponderado da matriz modelada
    (distribuída com as margens da matriz observada) iguale o observado, por
    **bissecção** — o tempo médio é monótono decrescente em ``beta``. O
    intervalo inicial ``[beta_min, beta_max]`` é expandido (``beta_min``
    dividido por 10, ``beta_max`` dobrado) enquanto não contiver o alvo. As
    margens e o tempo médio observado consideram apenas os pares com custo e
    fora da diagonal.

    Args:
        matriz_obs (dict): ``{(o, d): demanda}`` observada.
        custos (dict): ``{(o, d): tempo_h}``.
        funcao (str): ``'exponencial'``, ``'potencia'`` ou ``'gama'``.
        a (float): Expoente de forma da gama (padrão 1.0).
        tol (float): Tolerância relativa do tempo médio (padrão 1e-4).
        max_iter (int): Máximo de iterações da bissecção (padrão 100).
        beta_min (float): Limite inferior inicial (padrão 1e-6).
        beta_max (float): Limite superior inicial (padrão 50).
        **furness_kw: Repassados a :func:`furness` (``max_iter``, ``tol``).

    Returns:
        dict: ``{'beta', 'tempo_medio_obs', 'tempo_medio_mod', 'iteracoes',
        'convergiu'}``.

    Raises:
        ValueError: Se a função for inválida, se a matriz observada não tiver
            demanda nos pares com custo, ou se o tempo médio observado estiver
            fora do alcance da função.
    """
    if funcao not in FUNCOES:
        raise ValueError(
            f"Função de impedância inválida: {funcao!r}. "
            f"Use uma de: {', '.join(FUNCOES)}."
        )
    prod, atr = _margens(matriz_obs, custos)
    if not prod:
        raise ValueError(
            "A matriz observada não tem demanda nos pares com custo conhecido; "
            "não há como calibrar o modelo."
        )
    obs_validos = {
        par: t for par, t in matriz_obs.items()
        if par[0] != par[1] and custos.get(par) is not None
    }
    t_obs = tempo_medio(obs_validos, custos)

    def _medio(beta):
        m, _info = distribuir(prod, atr, custos, funcao, beta, a, **furness_kw)
        return tempo_medio(m, custos) if m else None

    def _fora_do_alcance(detalhe):
        return ValueError(
            f"Tempo médio observado ({t_obs:.4f} h) fora do alcance da função "
            f"'{funcao}': {detalhe}."
        )

    lo, hi = float(beta_min), float(beta_max)
    m_lo = _medio(lo)
    for _ in range(12):
        if m_lo is not None and m_lo >= t_obs * (1.0 - tol):
            break
        lo /= 10.0
        m_lo = _medio(lo)
    if m_lo is None or m_lo < t_obs * (1.0 - tol):
        raise _fora_do_alcance(
            f"mesmo com beta={lo:g} o tempo médio modelado é "
            f"{'indefinido' if m_lo is None else f'{m_lo:.4f} h'} (menor que o observado)"
        )

    m_hi = _medio(hi)
    for _ in range(12):
        if m_hi is None or m_hi <= t_obs * (1.0 + tol):
            break
        hi *= 2.0
        m_hi = _medio(hi)
    if m_hi is not None and m_hi > t_obs * (1.0 + tol):
        raise _fora_do_alcance(
            f"mesmo com beta={hi:g} o tempo médio modelado é {m_hi:.4f} h "
            "(maior que o observado)"
        )

    beta = lo
    m_mod = m_lo
    iteracoes = 0
    convergiu = False
    while iteracoes < max_iter:
        iteracoes += 1
        beta = (lo + hi) / 2.0
        m_mod = _medio(beta)
        if m_mod is None:
            hi = beta
            continue
        if t_obs <= 0 or abs(m_mod - t_obs) / t_obs < tol:
            convergiu = True
            break
        if m_mod > t_obs:
            lo = beta
        else:
            hi = beta

    return {
        'beta': beta,
        'tempo_medio_obs': t_obs,
        'tempo_medio_mod': m_mod,
        'iteracoes': iteracoes,
        'convergiu': convergiu,
    }


def realimentar(
    producoes, atracoes, funcao, beta, alocar_e_skim, custos0,
    a=1.0, max_iter=10, tol=0.01, **furness_kw
):
    """Laço de realimentação distribuição <-> alocação por MSA sobre matrizes (D6).

    A cada iteração ``n``: ``T_novo = distribuir(custos_n)``;
    ``T_n = T_{n-1} + (T_novo - T_{n-1}) / n`` (com ``T_0`` vazia, logo
    ``T_1 = T_novo``); ``custos_{n+1} = alocar_e_skim(T_n)``. Converge quando a
    diferença relativa entre matrizes sucessivas
    ``Σ|T_n - T_{n-1}| / ΣT_n`` fica abaixo de ``tol`` (a 1ª iteração compara
    com a matriz vazia e portanto nunca converge). ``beta`` fica fixo (calibrado
    uma vez no ano-base). O callback não é chamado após a última iteração.

    Args:
        producoes (dict): ``{zona: produção}``.
        atracoes (dict): ``{zona: atração}``.
        funcao (str): ``'exponencial'``, ``'potencia'`` ou ``'gama'``.
        beta (float): ``beta`` fixo da função de impedância.
        alocar_e_skim (callable): ``f(matriz) -> custos``, onde ``matriz`` é
            ``{(o, d): demanda}`` e ``custos`` é ``{(o, d): tempo_h}``.
        custos0 (dict): Custos iniciais ``{(o, d): tempo_h}`` (ex.: do skim da
            matriz observada).
        a (float): Expoente de forma da gama (padrão 1.0).
        max_iter (int): Máximo de iterações (padrão 10).
        tol (float): Tolerância da diferença relativa (padrão 0.01).
        **furness_kw: Repassados a :func:`furness`.

    Returns:
        tuple[dict, list[dict], dict]: ``(matriz, historico, info)``.
        ``historico`` tem um item por iteração (``{'iter', 'diferenca'}``);
        ``info`` tem ``iteracoes``, ``convergiu``, ``diferenca_final`` e
        ``furness`` (``info`` do último :func:`distribuir`).
    """
    matriz = {}
    custos = custos0
    historico = []
    convergiu = False
    diferenca = float('inf')
    info_furness = {}
    iteracoes = 0

    for n in range(1, max(int(max_iter), 1) + 1):
        iteracoes = n
        t_novo, info_furness = distribuir(
            producoes, atracoes, custos, funcao, beta, a, **furness_kw
        )
        anterior = matriz
        pares = set(anterior) | set(t_novo)
        matriz = {}
        for par in pares:
            t_ant = anterior.get(par, 0.0)
            v = t_ant + (t_novo.get(par, 0.0) - t_ant) / n
            if v > 0:
                matriz[par] = v
        total = sum(matriz.values())
        dif_abs = sum(
            abs(matriz.get(par, 0.0) - anterior.get(par, 0.0)) for par in pares
        )
        diferenca = dif_abs / total if total > 0 else 0.0
        historico.append({'iter': n, 'diferenca': diferenca})
        if diferenca < tol:
            convergiu = True
            break
        if n < max_iter:
            custos = alocar_e_skim(matriz)

    info = {
        'iteracoes': iteracoes,
        'convergiu': convergiu,
        'diferenca_final': diferenca,
        'furness': info_furness,
    }
    return matriz, historico, info


__all__ = [
    'impedancia', 'furness', 'distribuir', 'tempo_medio', 'calibrar', 'realimentar',
]
