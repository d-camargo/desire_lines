# coding=utf-8
"""Funções de atraso volume-tempo (VDF) e suas derivadas em relação ao fluxo.

Implementa três funções de impedância por arco (tempo em minutos, volume e
capacidade em veíc/h):

- **BPR** (Bureau of Public Roads):
  ``t(v) = t0 * (1 + alpha * (v / c) ** beta)``
- **Cônica** (Spiess, 1990), com ``alpha > 1`` e
  ``beta = (2 * alpha - 1) / (2 * alpha - 2)``:
  ``t(v) = t0 * (2 + sqrt(alpha^2 * (1 - x)^2 + beta^2) - alpha * (1 - x) - beta)``
- **Akçelik** (1991), com ``j >= 0`` e período de análise ``t > 0`` em horas
  (atraso convertido para minutos pelo fator 60):
  ``t(v) = t0 + 15 * T * ((x - 1) + sqrt((x - 1)^2 + 8 * J * x / (c * T)))``

onde ``x = v / c``.

Módulo em Python puro, sem dependências de bibliotecas de SIG.
"""

import math

FUNCOES = ('bpr', 'conica', 'akcelik')

CAPACIDADE_MINIMA = 1e-6

BPR_ALPHA_DEFAULT = 0.15
BPR_BETA_DEFAULT = 4.0
CONICA_ALPHA_DEFAULT = 4.0
AKCELIK_J_DEFAULT = 0.2
AKCELIK_T_DEFAULT = 1.0


def bpr(t0, v, c, alpha=BPR_ALPHA_DEFAULT, beta=BPR_BETA_DEFAULT):
    """Calcula o tempo de viagem BPR em minutos.

    Idêntica a ``assignment.bpr_time``: devolve ``t0`` quando ``v <= 0`` e
    substitui ``c <= 0`` por ``CAPACIDADE_MINIMA`` (1e-6).

    Args:
        t0 (float): Tempo de viagem a fluxo livre em minutos.
        v (float): Volume alocado no arco (veíc/h).
        c (float): Capacidade do arco (veíc/h).
        alpha (float): Parâmetro alpha da BPR (padrão 0.15).
        beta (float): Parâmetro beta da BPR (padrão 4.0).

    Returns:
        float: Tempo de viagem em minutos.
    """
    t0 = float(t0)
    v = float(v)
    c = float(c)
    alpha = float(alpha)
    beta = float(beta)

    if v <= 0.0:
        return t0
    if c <= 0.0:
        c = CAPACIDADE_MINIMA

    return t0 * (1.0 + alpha * ((v / c) ** beta))


def bpr_derivada(t0, v, c, alpha=BPR_ALPHA_DEFAULT, beta=BPR_BETA_DEFAULT):
    """Calcula a derivada ``dt/dv`` da função BPR em min/(veíc/h).

    Args:
        t0 (float): Tempo de viagem a fluxo livre em minutos.
        v (float): Volume alocado no arco (veíc/h).
        c (float): Capacidade do arco (veíc/h).
        alpha (float): Parâmetro alpha da BPR (padrão 0.15).
        beta (float): Parâmetro beta da BPR (padrão 4.0).

    Returns:
        float: Derivada do tempo em relação ao volume.
    """
    t0 = float(t0)
    v = float(v)
    c = float(c)
    alpha = float(alpha)
    beta = float(beta)

    if v <= 0.0 or beta == 0.0:
        return 0.0
    if c <= 0.0:
        c = CAPACIDADE_MINIMA

    return t0 * alpha * beta * (v ** (beta - 1.0)) / (c ** beta)


def conica(t0, v, c, alpha=CONICA_ALPHA_DEFAULT):
    """Calcula o tempo de viagem pela função cônica de Spiess (1990) em minutos.

    Satisfaz ``t(0) = t0`` e ``t(c) = 2 * t0`` para qualquer ``alpha > 1``.

    Args:
        t0 (float): Tempo de viagem a fluxo livre em minutos.
        v (float): Volume alocado no arco (veíc/h).
        c (float): Capacidade do arco (veíc/h).
        alpha (float): Parâmetro de forma ``alpha > 1`` (padrão 4.0).

    Returns:
        float: Tempo de viagem em minutos.

    Raises:
        ValueError: Se ``alpha <= 1``.
    """
    t0 = float(t0)
    v = float(v)
    c = float(c)
    alpha = float(alpha)

    if alpha <= 1.0:
        raise ValueError(
            f"O parâmetro alpha da função cônica deve ser > 1 (recebido: {alpha})."
        )
    if v <= 0.0:
        return t0
    if c <= 0.0:
        c = CAPACIDADE_MINIMA

    x = v / c
    beta = (2.0 * alpha - 1.0) / (2.0 * alpha - 2.0)
    au = alpha * (1.0 - x)
    r = math.hypot(au, beta)
    # Racionaliza r - au quando au > 0 para evitar cancelamento catastrófico
    diff = (beta * beta) / (r + au) if au > 0.0 else (r - au)
    return t0 * (2.0 + diff - beta)


def conica_derivada(t0, v, c, alpha=CONICA_ALPHA_DEFAULT):
    """Calcula a derivada ``dt/dv`` da função cônica de Spiess (1990).

    Args:
        t0 (float): Tempo de viagem a fluxo livre em minutos.
        v (float): Volume alocado no arco (veíc/h).
        c (float): Capacidade do arco (veíc/h).
        alpha (float): Parâmetro de forma ``alpha > 1`` (padrão 4.0).

    Returns:
        float: Derivada do tempo em relação ao volume em min/(veíc/h).

    Raises:
        ValueError: Se ``alpha <= 1``.
    """
    t0 = float(t0)
    v = float(v)
    c = float(c)
    alpha = float(alpha)

    if alpha <= 1.0:
        raise ValueError(
            f"O parâmetro alpha da função cônica deve ser > 1 (recebido: {alpha})."
        )
    if v < 0.0:
        return 0.0
    if c <= 0.0:
        c = CAPACIDADE_MINIMA

    x = v / c
    beta = (2.0 * alpha - 1.0) / (2.0 * alpha - 2.0)
    au = alpha * (1.0 - x)
    r = math.hypot(au, beta)
    fator = (beta * beta) / (r * (r + au)) if au > 0.0 else (1.0 - au / r)
    return (t0 * alpha / c) * fator


def akcelik(t0, v, c, j=AKCELIK_J_DEFAULT, t=AKCELIK_T_DEFAULT):
    """Calcula o tempo de viagem pela função de Akçelik (1991) em minutos.

    O atraso dependente do tempo ``0.25 * T * ((x - 1) + sqrt((x - 1)^2 + 8*J*x/(c*T)))``
    é expresso em horas quando ``T`` está em horas e ``c`` em veíc/h, sendo
    multiplicado por 60 (``15 * T``) para somar a ``t0`` em minutos.

    Args:
        t0 (float): Tempo de viagem a fluxo livre em minutos.
        v (float): Volume alocado no arco (veíc/h).
        c (float): Capacidade do arco (veíc/h).
        j (float): Parâmetro de atraso ``J >= 0`` (padrão 0.2).
        t (float): Duração do período de análise ``T > 0`` em horas (padrão 1.0).

    Returns:
        float: Tempo de viagem em minutos.

    Raises:
        ValueError: Se ``j < 0`` ou ``t <= 0``.
    """
    t0 = float(t0)
    v = float(v)
    c = float(c)
    j = float(j)
    t = float(t)

    if j < 0.0:
        raise ValueError(
            f"O parâmetro J da função de Akçelik deve ser >= 0 (recebido: {j})."
        )
    if t <= 0.0:
        raise ValueError(
            f"O período T da função de Akçelik deve ser > 0 (recebido: {t})."
        )
    if v <= 0.0:
        return t0
    if c <= 0.0:
        c = CAPACIDADE_MINIMA

    x = v / c
    z = x - 1.0
    if j == 0.0:
        return t0 if z <= 0.0 else t0 + 30.0 * t * z

    eps = (8.0 * j * x) / (c * t)
    r = math.hypot(z, math.sqrt(eps))
    # Racionaliza z + r quando z < 0 para preservar precisão perto de x < 1
    termo = eps / (r - z) if z < 0.0 else (z + r)
    return t0 + 15.0 * t * termo


def akcelik_derivada(t0, v, c, j=AKCELIK_J_DEFAULT, t=AKCELIK_T_DEFAULT):
    """Calcula a derivada ``dt/dv`` da função de Akçelik (1991).

    Args:
        t0 (float): Tempo de viagem a fluxo livre em minutos (mantido por
            uniformidade de assinatura; o atraso de Akçelik é aditivo).
        v (float): Volume alocado no arco (veíc/h).
        c (float): Capacidade do arco (veíc/h).
        j (float): Parâmetro de atraso ``J >= 0`` (padrão 0.2).
        t (float): Duração do período de análise ``T > 0`` em horas (padrão 1.0).

    Returns:
        float: Derivada do tempo em relação ao volume em min/(veíc/h).

    Raises:
        ValueError: Se ``j < 0`` ou ``t <= 0``.
    """
    float(t0)
    v = float(v)
    c = float(c)
    j = float(j)
    t = float(t)

    if j < 0.0:
        raise ValueError(
            f"O parâmetro J da função de Akçelik deve ser >= 0 (recebido: {j})."
        )
    if t <= 0.0:
        raise ValueError(
            f"O período T da função de Akçelik deve ser > 0 (recebido: {t})."
        )
    if v < 0.0:
        return 0.0
    if c <= 0.0:
        c = CAPACIDADE_MINIMA

    x = v / c
    z = x - 1.0
    if j == 0.0:
        return 0.0 if z <= 0.0 else (30.0 * t / c)

    k = (8.0 * j) / (c * t)
    r = math.hypot(z, math.sqrt(k * x))
    num = z + 0.5 * k
    if num < 0.0:
        # Quando num < 0 e x >= 0, vale k < 2 e r^2 - num^2 = k * (1 - k/4) > 0
        fator = (k * (1.0 - 0.25 * k)) / (r * (r - num))
    else:
        fator = 1.0 + num / r
    return (15.0 * t / c) * fator


def _normalizar_funcao(valor):
    """Normaliza o identificador da função de atraso; desconhecido cai em 'bpr'."""
    if valor is None:
        return 'bpr'
    s = str(valor).strip().lower()
    s = s.replace('ô', 'o').replace('ç', 'c')
    if s in FUNCOES:
        return s
    return 'bpr'


def _parse_float(raw, default, minimo=None, minimo_estrito=None):
    """Converte ``raw`` para float finito respeitando limites; senão devolve ``default``."""
    if raw is None or isinstance(raw, bool):
        return default
    try:
        val = float(raw)
    except (ValueError, TypeError):
        return default
    if not math.isfinite(val):
        return default
    if minimo is not None and val < minimo:
        return default
    if minimo_estrito is not None and val <= minimo_estrito:
        return default
    return val


def especificacoes(arcs, alpha=BPR_ALPHA_DEFAULT, beta=BPR_BETA_DEFAULT):
    """Extrai a especificação da função de atraso de cada arco.

    Lê ``arc.params`` para resolver a função (``'funcao_atraso'``) e seus
    parâmetros. Valores ausentes, inválidos ou desconhecidos caem em ``'bpr'``
    com ``(alpha, beta)`` globais (ou ``bpr_alpha``/``bpr_beta`` do arco).

    Args:
        arcs (iterable): Coleção de arcos (``network.Arc`` ou compatíveis).
        alpha (float | None): Parâmetro global padrão ``alpha`` da BPR.
        beta (float | None): Parâmetro global padrão ``beta`` da BPR.

    Returns:
        list[tuple]: Uma tupla de especificação por arco, na mesma ordem de
        ``arcs``:
            - ``('bpr', alpha, beta)``
            - ``('conica', conica_alpha)``
            - ``('akcelik', akcelik_j, akcelik_t)``
    """
    g_alpha = BPR_ALPHA_DEFAULT if alpha is None else float(alpha)
    g_beta = BPR_BETA_DEFAULT if beta is None else float(beta)

    specs = []
    for arc in arcs:
        p = getattr(arc, 'params', None) or {}
        nome = _normalizar_funcao(p.get('funcao_atraso'))
        if nome == 'conica':
            ca = _parse_float(
                p.get('conica_alpha'), CONICA_ALPHA_DEFAULT, minimo_estrito=1.0
            )
            specs.append(('conica', ca))
        elif nome == 'akcelik':
            aj = _parse_float(p.get('akcelik_j'), AKCELIK_J_DEFAULT, minimo=0.0)
            at = _parse_float(
                p.get('akcelik_t'), AKCELIK_T_DEFAULT, minimo_estrito=0.0
            )
            specs.append(('akcelik', aj, at))
        else:
            a_val = _parse_float(p.get('bpr_alpha'), g_alpha)
            b_val = _parse_float(p.get('bpr_beta'), g_beta)
            specs.append(('bpr', a_val, b_val))
    return specs


def tempo(spec, t0, v, c):
    """Avalia o tempo de viagem (minutos) segundo a especificação ``spec``.

    Se o nome da função em ``spec`` for desconhecido, recorre a ``bpr`` com os
    valores padrão.

    Args:
        spec (tuple): Especificação produzida por :func:`especificacoes`.
        t0 (float): Tempo de viagem a fluxo livre em minutos.
        v (float): Volume alocado no arco (veíc/h).
        c (float): Capacidade do arco (veíc/h).

    Returns:
        float: Tempo de viagem em minutos.
    """
    nome = spec[0] if spec else 'bpr'
    if nome == 'bpr':
        a = spec[1] if len(spec) > 1 else BPR_ALPHA_DEFAULT
        b = spec[2] if len(spec) > 2 else BPR_BETA_DEFAULT
        return bpr(t0, v, c, a, b)
    if nome == 'conica':
        ca = spec[1] if len(spec) > 1 else CONICA_ALPHA_DEFAULT
        return conica(t0, v, c, ca)
    if nome == 'akcelik':
        aj = spec[1] if len(spec) > 1 else AKCELIK_J_DEFAULT
        at = spec[2] if len(spec) > 2 else AKCELIK_T_DEFAULT
        return akcelik(t0, v, c, aj, at)
    return bpr(t0, v, c)


def derivada(spec, t0, v, c):
    """Avalia a derivada ``dt/dv`` segundo a especificação ``spec``.

    Se o nome da função em ``spec`` for desconhecido, recorre a ``bpr_derivada``
    com os valores padrão.

    Args:
        spec (tuple): Especificação produzida por :func:`especificacoes`.
        t0 (float): Tempo de viagem a fluxo livre em minutos.
        v (float): Volume alocado no arco (veíc/h).
        c (float): Capacidade do arco (veíc/h).

    Returns:
        float: Derivada ``dt/dv`` em min/(veíc/h).
    """
    nome = spec[0] if spec else 'bpr'
    if nome == 'bpr':
        a = spec[1] if len(spec) > 1 else BPR_ALPHA_DEFAULT
        b = spec[2] if len(spec) > 2 else BPR_BETA_DEFAULT
        return bpr_derivada(t0, v, c, a, b)
    if nome == 'conica':
        ca = spec[1] if len(spec) > 1 else CONICA_ALPHA_DEFAULT
        return conica_derivada(t0, v, c, ca)
    if nome == 'akcelik':
        aj = spec[1] if len(spec) > 1 else AKCELIK_J_DEFAULT
        at = spec[2] if len(spec) > 2 else AKCELIK_T_DEFAULT
        return akcelik_derivada(t0, v, c, aj, at)
    return bpr_derivada(t0, v, c)


__all__ = [
    'FUNCOES',
    'CAPACIDADE_MINIMA',
    'BPR_ALPHA_DEFAULT',
    'BPR_BETA_DEFAULT',
    'CONICA_ALPHA_DEFAULT',
    'AKCELIK_J_DEFAULT',
    'AKCELIK_T_DEFAULT',
    'bpr',
    'bpr_derivada',
    'conica',
    'conica_derivada',
    'akcelik',
    'akcelik_derivada',
    'especificacoes',
    'tempo',
    'derivada',
]
