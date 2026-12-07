# coding=utf-8
"""Expansão de interseções com proibições, penalidades e atraso por aproximação (A3, A10.1–A10.2).

Modela restrições e atrasos de conversão em interseções dividindo **apenas os
nós** que possuem controle ou regra explícita (expansão seletiva A3):

- Cada arco real que chega a um nó expandido ``N`` passa a terminar em um nó
  virtual de chegada ``N_in`` (cópia do ``Arc`` com ``arc_id`` preservado; os
  arcos originais nunca são mutados). Quando ``atraso_fluxo=True`` e o nó
  possui controle com tipo diferente de ``'sem_controle'``/``None`` (A10.1),
  cada arco real de chegada passa a terminar num nó virtual de aproximação
  ``'0_aprox'``, ligado ao nó ``'2_in'`` por um arco virtual de aproximação
  (``scope = 'movimento'``, ``params['movimento'] = 'aproximacao'``,
  ``t0 = 0.0``, ``funcao_atraso = 'akcelik'``, ``akcelik_t = 1.0``) cujo fluxo
  é a soma dos movimentos daquele braço.
- Cada arco real que sai de ``N`` passa a partir de um nó virtual de saída
  ``N_out`` (também cópia com ``arc_id`` preservado).
- Cada movimento permitido ``(arc_in -> arc_out)`` vira um arco virtual com
  ``scope = 'movimento'``, ``length = 0.0``, ``t0 = penalidade_s / 60.0``
  (em minutos) e função de atraso fixa (``bpr_alpha = 0.0``, para que a
  penalidade não varie com o volume). Quando ``atraso_fluxo=True``, a
  penalidade fixa soma-se ao atraso dependente do fluxo da aproximação.
  Movimentos proibidos simplesmente não recebem arco virtual.
- Conectores de centróide (``scope == 'conector'``) permanecem livres: entram
  em todos os arcos de saída e recebem de todos os arcos de entrada com
  penalidade zero, sem passar pelo arco de aproximação e sem sujeição a
  controles nem proibições.
- Nós sem controle nem regra não são divididos. Sem controles nem regras
  válidas, a lista devolvida é idêntica à entrada (inclusive com
  ``atraso_fluxo=True``).

Módulo em Python puro, sem dependências de bibliotecas de SIG.
"""

import math
import unicodedata

from .network import (
    Arc,
    CONNECTOR_CAPACITY_VPH,
    CONNECTOR_LINK_ID,
    MOVIMENTO_SCOPE,
    VIRTUAL_SCOPES,
    node_key,
)
from .vdf import AKCELIK_T_DEFAULT

MOVIMENTOS = ('frente', 'direita', 'esquerda', 'retorno')

# Limiares angulares (graus) para classificação da deflexão entre o vetor de
# chegada e o vetor de saída no plano cartesiano (+x leste, +y norte):
#   |ang| <= 30°        -> 'frente'
#   30° < ang < 150°    -> 'esquerda' (anti-horário)
#   -150° < ang < -30°  -> 'direita'  (horário)
#   |ang| >= 150°       -> 'retorno'  (U-turn)
ANGULO_FRENTE_GRAUS = 30.0
ANGULO_RETORNO_GRAUS = 150.0

# Penalidades padrão por tipo de controle e movimento, em segundos (A3).
# Valores macroscópicos de referência para interseções urbanas (HCM /
# Ortúzar & Willumsen), convertidos para minutos (`s / 60.0`) no `t0` do arco
# virtual de movimento. As quatro primeiras linhas são a tabela da decisão A3;
# `preferencial` é extensão própria (sinônimo de `give_way` do OSM).
PENALIDADE_PADRAO_S = {
    'sem_controle': {
        'frente': 0.0,
        'direita': 2.0,
        'esquerda': 5.0,
        'retorno': 10.0,
    },
    'pare': {
        'frente': 10.0,
        'direita': 8.0,
        'esquerda': 15.0,
        'retorno': 20.0,
    },
    'rotatoria': {
        'frente': 8.0,
        'direita': 5.0,
        'esquerda': 12.0,
        'retorno': 15.0,
    },
    'semaforo': {
        'frente': 20.0,
        'direita': 15.0,
        'esquerda': 30.0,
        'retorno': 40.0,
    },
    'preferencial': {
        'frente': 0.0,
        'direita': 5.0,
        'esquerda': 12.0,
        'retorno': 20.0,
    },
}

# Parâmetros padrão de atraso dependente do fluxo por aproximação (A10.2).
# Valores macroscópicos de referência por faixa de aproximação (Akçelik 1991;
# HCM): `semaforo` assume 1800 veíc/h de saturação com g/C = 0,5.
# Nós com `sem_controle` não recebem arco de aproximação.
CAPACIDADE_APROX_PADRAO_VPH = {
    'semaforo': 900.0,
    'pare': 450.0,
    'preferencial': 700.0,
    'rotatoria': 1200.0,
}

AKCELIK_J_APROX_PADRAO = {
    'semaforo': 0.8,
    'pare': 0.8,
    'preferencial': 0.4,
    'rotatoria': 0.4,
}

_CONTROLE_ALIASES = {
    'sem_controle': 'sem_controle',
    'semaforo': 'semaforo',
    'sinal': 'semaforo',
    'sinalizado': 'semaforo',
    'signal': 'semaforo',
    'traffic_signals': 'semaforo',
    'pare': 'pare',
    'stop': 'pare',
    'parada': 'pare',
    'rotatoria': 'rotatoria',
    'roundabout': 'rotatoria',
    'preferencial': 'preferencial',
    'give_way': 'preferencial',
    'yield': 'preferencial',
    'prioridade': 'preferencial',
    'nenhum': None,
    'livre': None,
    'none': None,
    '': None,
}

_EPS_VETOR = 1e-9


def _normalizar_texto(val):
    """Remove acentos, espaços extras e converte para minúsculas ASCII."""
    if val is None:
        return ''
    base = unicodedata.normalize('NFKD', str(val)).encode('ascii', 'ignore').decode('ascii')
    return ' '.join(base.strip().lower().split()).replace(' ', '_')


def _normalizar_controle(raw):
    """Normaliza o tipo de controle; devolve ``(tipo_ou_None, valido)``."""
    if raw is None:
        return None, True
    chave = _normalizar_texto(raw)
    if chave in _CONTROLE_ALIASES:
        return _CONTROLE_ALIASES[chave], True
    return None, False


def _coercer_bool(val):
    """Converte valor de ``proibido`` para bool; levanta ``ValueError`` se inválido."""
    if val is None or val == '':
        return False
    if isinstance(val, bool):
        return val
    if isinstance(val, (int, float)):
        return bool(val)
    s = _normalizar_texto(val)
    if s in ('true', '1', 'sim', 's', 'yes', 'y', 't'):
        return True
    if s in ('false', '0', 'nao', 'n', 'no', 'f'):
        return False
    raise ValueError(f"Valor booleano inválido para 'proibido': {val!r}.")


def _coercer_penalidade_s(val):
    """Converte penalidade em segundos para float >= 0 (ou None se ausente)."""
    if val is None or val == '':
        return None
    if isinstance(val, bool):
        raise ValueError(f"Penalidade inválida: {val!r}.")
    num = float(val)
    if not math.isfinite(num) or num < 0.0:
        raise ValueError(f"Penalidade deve ser finita e >= 0 s (recebido: {val!r}).")
    return num


def _coercer_cap_aprox(val):
    """Converte capacidade de aproximação (veíc/h) para float > 0 (ou None se ausente)."""
    if val is None or (isinstance(val, str) and not val.strip()):
        return None
    if isinstance(val, bool):
        raise ValueError(f"Capacidade de aproximação inválida: {val!r}.")
    num = float(val)
    if not math.isfinite(num) or num <= 0.0:
        raise ValueError(
            f"Capacidade de aproximação deve ser finita e > 0 veíc/h (recebido: {val!r})."
        )
    return num


def _coercer_j_aprox(val):
    """Converte parâmetro J de Akçelik da aproximação para float >= 0 (ou None se ausente)."""
    if val is None or (isinstance(val, str) and not val.strip()):
        return None
    if isinstance(val, bool):
        raise ValueError(f"Parâmetro J de aproximação inválido: {val!r}.")
    num = float(val)
    if not math.isfinite(num) or num < 0.0:
        raise ValueError(
            f"Parâmetro J de aproximação deve ser finito e >= 0 (recebido: {val!r})."
        )
    return num


def _vetor_chegada(arc):
    """Vetor tangente de chegada ao nó final ``arc.to_node``."""
    pts = getattr(arc, 'geometry', None) or []
    if len(pts) >= 2:
        p_end = pts[-1]
        for p_prev in reversed(pts[:-1]):
            dx = float(p_end[0]) - float(p_prev[0])
            dy = float(p_end[1]) - float(p_prev[1])
            if math.hypot(dx, dy) > _EPS_VETOR:
                return dx, dy
    u = arc.from_node
    v = arc.to_node
    if (isinstance(u, (tuple, list)) and len(u) >= 2
            and isinstance(v, (tuple, list)) and len(v) >= 2):
        dx = float(v[0]) - float(u[0])
        dy = float(v[1]) - float(u[1])
        if math.hypot(dx, dy) > _EPS_VETOR:
            return dx, dy
    return None


def _vetor_saida(arc):
    """Vetor tangente de saída a partir do nó inicial ``arc.from_node``."""
    pts = getattr(arc, 'geometry', None) or []
    if len(pts) >= 2:
        p_start = pts[0]
        for p_next in pts[1:]:
            dx = float(p_next[0]) - float(p_start[0])
            dy = float(p_next[1]) - float(p_start[1])
            if math.hypot(dx, dy) > _EPS_VETOR:
                return dx, dy
    u = arc.from_node
    v = arc.to_node
    if (isinstance(u, (tuple, list)) and len(u) >= 2
            and isinstance(v, (tuple, list)) and len(v) >= 2):
        dx = float(v[0]) - float(u[0])
        dy = float(v[1]) - float(u[1])
        if math.hypot(dx, dy) > _EPS_VETOR:
            return dx, dy
    return None


def angulo_movimento(arc_in, arc_out):
    """Calcula o ângulo assinado de deflexão (graus) em ``(-180, 180]``.

    Convenção no plano cartesiano (+x leste, +y norte):
    - ``0°``: seguir em frente;
    - positivo (``(0°, 180°)``): conversão à esquerda (anti-horário);
    - negativo (``(-180°, 0°)``): conversão à direita (horário);
    - ``±180°``: retorno (sentido oposto).

    Returns:
        float | None: Ângulo em graus, ou ``None`` se alguma geometria for degenerada.
    """
    v_in = _vetor_chegada(arc_in)
    v_out = _vetor_saida(arc_out)
    if v_in is None or v_out is None:
        return None
    dx1, dy1 = v_in
    dx2, dy2 = v_out
    dot = dx1 * dx2 + dy1 * dy2
    cross = dx1 * dy2 - dy1 * dx2
    return math.degrees(math.atan2(cross, dot))


def _mesmo_link_reverso(arc_in, arc_out):
    """True quando ``arc_in`` e ``arc_out`` são sentidos opostos do mesmo link."""
    if arc_in.arc_id == arc_out.arc_id:
        return False
    return (
        arc_in.link_id == arc_out.link_id
        and arc_in.to_node == arc_out.from_node
        and arc_in.from_node == arc_out.to_node
    )


def classificar_movimento(arc_in, arc_out):
    """Classifica o movimento ``arc_in -> arc_out`` em uma das 4 categorias.

    Retorno (U-turn) é detectado tanto topologicamente (sentidos opostos do
    mesmo link) quanto geometricamente (``|ângulo| >= ANGULO_RETORNO_GRAUS``).

    Args:
        arc_in (Arc): Arco real de chegada à interseção.
        arc_out (Arc): Arco real de saída da interseção.

    Returns:
        str: Um de ``'frente'``, ``'direita'``, ``'esquerda'``, ``'retorno'``.
    """
    if _mesmo_link_reverso(arc_in, arc_out):
        return 'retorno'

    ang = angulo_movimento(arc_in, arc_out)
    if ang is None:
        return 'frente'

    abs_ang = abs(ang)
    if abs_ang >= ANGULO_RETORNO_GRAUS:
        return 'retorno'
    if abs_ang <= ANGULO_FRENTE_GRAUS:
        return 'frente'
    return 'esquerda' if ang > 0.0 else 'direita'


def _resolver_no_malha(raw_no, nos_malha, precision=3):
    """Resolve uma referência de nó contra o conjunto de nós existentes na malha."""
    if raw_no is None:
        return None
    if raw_no in nos_malha:
        return raw_no
    if isinstance(raw_no, (tuple, list)) and len(raw_no) == 2:
        try:
            par = (float(raw_no[0]), float(raw_no[1]))
        except (TypeError, ValueError):
            return None
        if par in nos_malha:
            return par
        snapped = node_key(par, precision=precision)
        if snapped in nos_malha:
            return snapped
    elif hasattr(raw_no, 'x') and hasattr(raw_no, 'y'):
        try:
            snapped = node_key(raw_no, precision=precision)
        except (TypeError, ValueError):
            return None
        if snapped in nos_malha:
            return snapped
    return None


def _no_split(node, tag, idx):
    """Cria um nó virtual comparável com nós ``(float, float)`` no heap do Dijkstra."""
    if isinstance(node, tuple) and len(node) == 2:
        return (node[0], node[1], tag, idx)
    return (node, tag, idx)


def _copiar_arco(arc, from_node, to_node):
    """Cria cópia de ``Arc`` preservando ``arc_id`` e todos os demais atributos."""
    return Arc(
        arc_id=arc.arc_id,
        link_id=arc.link_id,
        from_node=from_node,
        to_node=to_node,
        length=arc.length,
        t0=arc.t0,
        capacity=arc.capacity,
        scope=arc.scope,
        params=dict(arc.params) if arc.params else {},
        sources=dict(arc.sources) if arc.sources else {},
        geometry=list(arc.geometry) if arc.geometry else [],
        forward=arc.forward,
    )


def _arco_movimento(
    arc_id,
    from_node,
    to_node,
    node,
    penalidade_s,
    movimento,
    sources,
    extra_params=None,
):
    """Instancia um arco virtual ``scope='movimento'`` com atraso fixo."""
    params = {
        'funcao_atraso': 'bpr',
        'bpr_alpha': 0.0,
        'bpr_beta': 1.0,
        'movimento': movimento,
        'penalidade_s': float(penalidade_s),
        'no': node,
    }
    if extra_params:
        params.update(extra_params)

    geom = [node, node] if isinstance(node, (tuple, list)) and len(node) == 2 else []
    return Arc(
        arc_id=arc_id,
        link_id=MOVIMENTO_SCOPE,
        from_node=from_node,
        to_node=to_node,
        length=0.0,
        t0=float(penalidade_s) / 60.0,
        capacity=CONNECTOR_CAPACITY_VPH,
        scope=MOVIMENTO_SCOPE,
        params=params,
        sources=dict(sources) if sources else {},
        geometry=geom,
        forward=True,
    )


def _arco_aproximacao(
    arc_id,
    from_node,
    to_node,
    node,
    arc_in,
    controle,
    cap_aprox,
    j_aprox,
    sources,
):
    """Instancia um arco virtual ``scope='movimento'`` de aproximação Akçelik (A10.1)."""
    params = {
        'funcao_atraso': 'akcelik',
        'akcelik_j': float(j_aprox),
        'akcelik_t': float(AKCELIK_T_DEFAULT),
        'movimento': 'aproximacao',
        'no': node,
        'de_arc_id': arc_in.arc_id,
        'de_link_id': arc_in.link_id,
        'controle': controle,
    }
    geom = [node, node] if isinstance(node, (tuple, list)) and len(node) == 2 else []
    return Arc(
        arc_id=arc_id,
        link_id=MOVIMENTO_SCOPE,
        from_node=from_node,
        to_node=to_node,
        length=0.0,
        t0=0.0,
        capacity=float(cap_aprox),
        scope=MOVIMENTO_SCOPE,
        params=params,
        sources=dict(sources) if sources else {},
        geometry=geom,
        forward=True,
    )


def _obter_campo(regra, chaves):
    """Retorna o primeiro valor presente em ``regra`` dentre ``chaves`` (sem confundir 0/False)."""
    for chave in chaves:
        if chave in regra and regra[chave] is not None:
            return regra[chave]
    return None


def _resolver_controles(controles, nos_malha, avisos):
    """Normaliza ``controles`` por nó, incluindo ``cap_aprox`` e ``j_aprox`` (A3, A10.2)."""
    resolvidos = {}
    if not controles:
        return resolvidos

    if isinstance(controles, dict):
        itens = list(controles.items())
    else:
        itens = []
        for entry in controles:
            if isinstance(entry, dict):
                raw_no = _obter_campo(entry, ('no', 'node', 'ponto', 'coords'))
                itens.append((raw_no, entry))
            elif isinstance(entry, (tuple, list)) and len(entry) == 2:
                itens.append((entry[0], entry[1]))
            else:
                avisos.append(f"Controle ignorado: formato inválido ({entry!r}).")

    for raw_no, spec in itens:
        if isinstance(spec, dict):
            raw_tipo = _obter_campo(spec, ('controle', 'tipo', 'control'))
            custom_pen = spec.get('penalidades') or {}
            origem_ctrl = str(_obter_campo(spec, ('origem', 'proveniencia', 'fonte')) or 'padrao')
            raw_cap_aprox = _obter_campo(spec, ('cap_aprox', 'capacidade_aprox'))
            raw_j_aprox = _obter_campo(spec, ('j_aprox', 'akcelik_j'))
        else:
            raw_tipo = spec
            custom_pen = {}
            origem_ctrl = 'padrao'
            raw_cap_aprox = None
            raw_j_aprox = None

        tipo, valido = _normalizar_controle(raw_tipo)
        if not valido:
            avisos.append(
                f"Controle desconhecido {raw_tipo!r} no nó {raw_no!r}; ignorado."
            )
            continue
        if tipo is None and not custom_pen:
            continue

        no = _resolver_no_malha(raw_no, nos_malha)
        if no is None:
            avisos.append(
                f"Controle {raw_tipo!r} no nó {raw_no!r} ignorado: nó não encontrado na malha."
            )
            continue

        penalidades = dict(PENALIDADE_PADRAO_S[tipo]) if tipo is not None else {}
        origens_pen = {m: origem_ctrl for m in penalidades}
        if isinstance(custom_pen, dict):
            for mov_raw, pen_raw in custom_pen.items():
                mov = _normalizar_texto(mov_raw)
                if mov not in MOVIMENTOS:
                    avisos.append(
                        f"Movimento desconhecido {mov_raw!r} nas penalidades do controle no nó {no!r}; ignorado."
                    )
                    continue
                try:
                    pen_val = _coercer_penalidade_s(pen_raw)
                except (TypeError, ValueError) as exc:
                    avisos.append(
                        f"Penalidade inválida no controle do nó {no!r} ({mov}): {exc}"
                    )
                    continue
                if pen_val is not None:
                    penalidades[mov] = pen_val
                    origens_pen[mov] = 'usuario'

        cap_aprox = None
        src_cap_aprox = None
        j_aprox = None
        src_j_aprox = None
        if tipo in CAPACIDADE_APROX_PADRAO_VPH:
            cap_aprox = CAPACIDADE_APROX_PADRAO_VPH[tipo]
            src_cap_aprox = 'padrao'
            try:
                cap_val = _coercer_cap_aprox(raw_cap_aprox)
            except (TypeError, ValueError) as exc:
                avisos.append(
                    f"Capacidade de aproximação inválida no controle do nó {no!r}: "
                    f"{exc} Usando padrão ({cap_aprox:g} veíc/h)."
                )
            else:
                if cap_val is not None:
                    cap_aprox = cap_val
                    src_cap_aprox = 'usuario'

            j_aprox = AKCELIK_J_APROX_PADRAO[tipo]
            src_j_aprox = 'padrao'
            try:
                j_val = _coercer_j_aprox(raw_j_aprox)
            except (TypeError, ValueError) as exc:
                avisos.append(
                    f"Parâmetro J de aproximação inválido no controle do nó {no!r}: "
                    f"{exc} Usando padrão ({j_aprox:g})."
                )
            else:
                if j_val is not None:
                    j_aprox = j_val
                    src_j_aprox = 'usuario'

        resolvidos[no] = {
            'tipo': tipo,
            'penalidades': penalidades,
            'origens': origens_pen,
            'cap_aprox': cap_aprox,
            'src_cap_aprox': src_cap_aprox,
            'j_aprox': j_aprox,
            'src_j_aprox': src_j_aprox,
        }

    return resolvidos


def _casar_arcos(ref, real_arcs_by_arc_id, real_arcs_by_link_id, real_arcs_by_link_str):
    """Casa uma referência ``de``/``para`` contra ``arc_id`` ou ``link_id``.

    Returns:
        tuple: ``(lista_arcos, por_arc_id)``
    """
    if ref in real_arcs_by_arc_id:
        return [real_arcs_by_arc_id[ref]], True
    # Evita que bool (True/False) case com link_id inteiro 1/0
    if not isinstance(ref, bool) and ref in real_arcs_by_link_id:
        return list(real_arcs_by_link_id[ref]), False
    if isinstance(ref, (str, int)) and not isinstance(ref, bool):
        chave_str = str(ref)
        if chave_str in real_arcs_by_link_str:
            return list(real_arcs_by_link_str[chave_str]), False
    return [], False


def _resolver_regras(regras, real_arcs, nos_malha, avisos):
    """Casa ``regras`` de/para aos pares ``(no, arc_in.arc_id, arc_out.arc_id)``.

    Aceita a forma pura da A3 — ``{(de_link, para_link): penalidade_s | None}``,
    em que ``None`` (penalidade vazia) significa **proibido** — ou uma lista de
    dicts ``{'de', 'para', 'proibido', 'penalidade_s', 'origem', 'no'}``.
    """
    regras_resolvidas = {}
    if not regras:
        return regras_resolvidas

    if isinstance(regras, dict):
        regras_norm = []
        for chave, pen in regras.items():
            if isinstance(chave, (tuple, list)) and len(chave) == 2:
                regras_norm.append(
                    {'de': chave[0], 'para': chave[1], 'penalidade_s': pen}
                )
            else:
                avisos.append(
                    f"Regra {chave!r} ignorada: a chave deve ser o par (de, para)."
                )
        regras = regras_norm

    by_arc_id = {arc.arc_id: arc for arc in real_arcs}
    by_link_id = {}
    by_link_str = {}
    for arc in real_arcs:
        if not isinstance(arc.link_id, bool):
            by_link_id.setdefault(arc.link_id, []).append(arc)
        by_link_str.setdefault(str(arc.link_id), []).append(arc)

    for idx_regra, regra in enumerate(regras):
        if not isinstance(regra, dict):
            avisos.append(
                f"Regra #{idx_regra + 1} ignorada: formato inválido (esperado dict)."
            )
            continue

        ref_de = _obter_campo(regra, ('de', 'from_link', 'link_de', 'de_link', 'from_arc'))
        ref_para = _obter_campo(regra, ('para', 'to_link', 'link_para', 'para_link', 'to_arc'))
        if ref_de is None or ref_para is None:
            avisos.append(
                f"Regra #{idx_regra + 1} ignorada: campos 'de' e 'para' são obrigatórios."
            )
            continue

        raw_pen = _obter_campo(regra, ('penalidade_s', 'penalidade', 'atraso_s'))
        try:
            penalidade_s = _coercer_penalidade_s(raw_pen)
        except (TypeError, ValueError) as exc:
            avisos.append(f"Regra ({ref_de!r} -> {ref_para!r}) ignorada: {exc}")
            continue

        raw_proib = _obter_campo(regra, ('proibido', 'proibida', 'proibir'))
        if raw_proib is None:
            # A3: penalidade vazia ⇒ proibido.
            proibido = penalidade_s is None
        else:
            try:
                proibido = _coercer_bool(raw_proib)
            except ValueError as exc:
                avisos.append(f"Regra ({ref_de!r} -> {ref_para!r}) ignorada: {exc}")
                continue

        if not proibido and penalidade_s is None:
            avisos.append(
                f"Regra ({ref_de!r} -> {ref_para!r}) ignorada: sem efeito "
                "(proibido=False e sem penalidade_s)."
            )
            continue

        origem = str(
            _obter_campo(regra, ('origem', 'proveniencia', 'fonte', 'source')) or 'usuario'
        )
        raw_no = _obter_campo(regra, ('no', 'node'))
        no_filtro = None
        if raw_no is not None:
            no_filtro = _resolver_no_malha(raw_no, nos_malha)
            if no_filtro is None:
                avisos.append(
                    f"Regra ({ref_de!r} -> {ref_para!r}) ignorada: nó {raw_no!r} não encontrado na malha."
                )
                continue

        arcos_de, de_por_arc = _casar_arcos(ref_de, by_arc_id, by_link_id, by_link_str)
        arcos_para, para_por_arc = _casar_arcos(ref_para, by_arc_id, by_link_id, by_link_str)
        if not arcos_de or not arcos_para:
            faltando = []
            if not arcos_de:
                faltando.append(f"de={ref_de!r}")
            if not arcos_para:
                faltando.append(f"para={ref_para!r}")
            avisos.append(
                f"Regra ({ref_de!r} -> {ref_para!r}) sem nó comum: arco/link não encontrado ({', '.join(faltando)})."
            )
            continue

        mesmo_link_ref = (
            (not de_por_arc)
            and (not para_por_arc)
            and arcos_de[0].link_id == arcos_para[0].link_id
        )
        pares = []
        for a_in in arcos_de:
            no_comum = a_in.to_node
            if no_filtro is not None and no_comum != no_filtro:
                continue
            for a_out in arcos_para:
                if a_out.from_node != no_comum:
                    continue
                if a_in.arc_id == a_out.arc_id:
                    continue
                # Em regra de retorno por link_id (de == para) sobre link
                # dividido por âncora, não bloquear a continuação reta do link.
                if mesmo_link_ref and not _mesmo_link_reverso(a_in, a_out):
                    continue
                pares.append((no_comum, a_in.arc_id, a_out.arc_id))

        if not pares:
            avisos.append(
                f"Regra ({ref_de!r} -> {ref_para!r}) ignorada: sem nó comum entre os links no sentido indicado."
            )
            continue

        spec_regra = {
            'proibido': proibido,
            'penalidade_s': penalidade_s,
            'origem': origem,
        }
        for chave in pares:
            if chave in regras_resolvidas:
                avisos.append(
                    f"Regra duplicada para ({ref_de!r} -> {ref_para!r}) no nó {chave[0]!r}: prevalece a última definição."
                )
            regras_resolvidas[chave] = spec_regra

    return regras_resolvidas


def expandir(arcs, controles=None, regras=None, atraso_fluxo=False):
    """Expande seletivamente os nós com controles ou regras de movimento (A3, A10.1–A10.2).

    Divide **somente** os nós da malha que possuem controle em ``controles`` ou
    regra válida em ``regras``. Arcos incidentes a nós expandidos são copiados
    preservando ``arc_id`` (a lista e os objetos ``Arc`` de entrada não são
    mutados). Os movimentos permitidos nos nós expandidos viram arcos virtuais
    com ``scope='movimento'`` e ``t0 = penalidade_s / 60.0`` (minutos).
    Quando ``atraso_fluxo=True``, cada arco real que chega a um nó expandido
    com controle de tipo diferente de ``'sem_controle'``/``None`` passa a
    terminar num nó virtual ``'0_aprox'`` ligado ao nó ``'2_in'`` por um arco
    virtual de aproximação (``params['movimento'] = 'aproximacao'``,
    ``t0 = 0.0``, ``funcao_atraso = 'akcelik'``, ``akcelik_t = 1.0``), somando
    o atraso dependente do fluxo à penalidade fixa de conversão.
    Conectores de centróide (``scope='conector'``) permanecem livres (sem
    passar pelos arcos de aproximação nem pelos arcos de movimento).

    Args:
        arcs (iterable[Arc]): Lista de arcos da malha (incluindo conectores de
            centróide, se houver).
        controles (dict | iterable | None): Controles por interseção. Aceita
            ``{no: 'semaforo' | 'pare' | 'rotatoria' | 'preferencial' | 'sem_controle' | dict}``
            ou lista de dicts ``{'no': (x, y), 'controle': ..., 'penalidades': {...},
            'cap_aprox': ..., 'j_aprox': ...}`` (aceita aliases ``'capacidade_aprox'``
            e ``'akcelik_j'``).
        regras (dict | iterable[dict] | None): Regras explícitas ``de -> para``.
            Aceita a forma pura da A3 — ``{(de_link, para_link): penalidade_s | None}``,
            em que ``None`` (penalidade vazia) significa **movimento proibido** —
            ou uma lista de dicts. Cada regra em dict aceita:
            - ``'de'``: ``link_id`` ou ``arc_id`` de chegada;
            - ``'para'``: ``link_id`` ou ``arc_id`` de saída;
            - ``'penalidade_s'`` (float >= 0, opcional): penalidade em segundos
              — ausente/vazia sem ``'proibido'`` explícito ⇒ **proibido** (A3);
            - ``'proibido'`` (bool, opcional): proíbe (``True``) ou permite
              (``False``) o movimento explicitamente;
            - ``'origem'`` (str, padrão ``'usuario'``): proveniência da regra;
            - ``'no'`` (tuple, opcional): restringe a um nó específico.
        atraso_fluxo (bool): Se ``True``, adiciona um arco virtual de
            aproximação com função Akçelik por arco real de chegada nos nós
            expandidos com controle de tipo diferente de ``'sem_controle'``/``None``
            (A10.1–A10.2). Padrão ``False`` (mantém saída idêntica à A3).

    Returns:
        tuple[list[Arc], list[str]]: ``(arcs_expandidos, avisos)``:
            - ``arcs_expandidos``: arcos com os nós aplicáveis expandidos e os
              arcos virtuais ``scope='movimento'`` anexados ao final. Sem
              controles nem regras válidas, devolve uma lista igual a ``arcs``.
            - ``avisos``: mensagens de diagnóstico (regras sem nó comum,
              controles desconhecidos, parâmetros de aproximação inválidos,
              duplicidades, etc.).
    """
    arcs_list = list(arcs or [])
    avisos = []

    if not controles and not regras:
        return list(arcs_list), avisos

    real_arcs = []
    real_in = {}
    real_out = {}
    conn_in = {}
    conn_out = {}
    nos_malha = set()

    for idx, arc in enumerate(arcs_list):
        scope = getattr(arc, 'scope', None)
        if scope == CONNECTOR_LINK_ID:
            conn_in.setdefault(arc.to_node, []).append((idx, arc))
            conn_out.setdefault(arc.from_node, []).append((idx, arc))
        elif scope not in VIRTUAL_SCOPES:
            real_arcs.append(arc)
            nos_malha.add(arc.from_node)
            nos_malha.add(arc.to_node)
            real_in.setdefault(arc.to_node, []).append((idx, arc))
            real_out.setdefault(arc.from_node, []).append((idx, arc))

    controles_res = _resolver_controles(controles, nos_malha, avisos)
    regras_res = _resolver_regras(regras, real_arcs, nos_malha, avisos)

    # A3: divide somente os nós que têm controle efetivo (com ao menos uma
    # chegada e uma saída real) ou regra válida.
    nos_expandidos = set()
    for no in controles_res:
        if real_in.get(no) and real_out.get(no):
            nos_expandidos.add(no)
    for no, _a_in, _a_out in regras_res:
        nos_expandidos.add(no)

    if not nos_expandidos:
        return list(arcs_list), avisos

    nos_com_aprox = set()
    if atraso_fluxo:
        for no in nos_expandidos:
            ctrl = controles_res.get(no)
            if ctrl is not None and ctrl['tipo'] in CAPACIDADE_APROX_PADRAO_VPH:
                nos_com_aprox.add(no)

    # 1. Copia todos os arcos originais preservando ordem e arc_id; reescreve
    #    from_node / to_node apenas nos extremos que pertencem a nos_expandidos.
    arcs_out = []
    for idx, arc in enumerate(arcs_list):
        scope = getattr(arc, 'scope', None)
        from_node = arc.from_node
        to_node = arc.to_node

        if scope == CONNECTOR_LINK_ID:
            if to_node in nos_expandidos:
                to_node = _no_split(to_node, '1_conn_in', 0)
            if from_node in nos_expandidos:
                from_node = _no_split(from_node, '4_conn_out', 0)
        elif scope not in VIRTUAL_SCOPES:
            if from_node in nos_expandidos:
                from_node = _no_split(from_node, '3_out', idx)
            if to_node in nos_expandidos:
                tag_in = '0_aprox' if to_node in nos_com_aprox else '2_in'
                to_node = _no_split(to_node, tag_in, idx)

        arcs_out.append(_copiar_arco(arc, from_node=from_node, to_node=to_node))

    # 2. Cria arcos virtuais de aproximação (A10.1) e de movimento (A3) apenas
    #    nos nós expandidos. Mantém ordem determinística (primeira aparição).
    nos_ordem = []
    vistos = set()
    for arc in real_arcs:
        for cand in (arc.from_node, arc.to_node):
            if cand in nos_expandidos and cand not in vistos:
                vistos.add(cand)
                nos_ordem.append(cand)

    for no in nos_ordem:
        ctrl = controles_res.get(no)
        entradas = real_in.get(no, [])
        saidas = real_out.get(no, [])
        tem_aprox = no in nos_com_aprox

        # Aproximação dependente do fluxo (A10.1–A10.2)
        if tem_aprox:
            sources_aprox = {
                'capacidade': ctrl['src_cap_aprox'],
                'akcelik_j': ctrl['src_j_aprox'],
            }
            for idx_in, a_in in entradas:
                no_aprox = _no_split(no, '0_aprox', idx_in)
                no_in = _no_split(no, '2_in', idx_in)
                arcs_out.append(
                    _arco_aproximacao(
                        arc_id=(MOVIMENTO_SCOPE, no, a_in.arc_id, 'aproximacao'),
                        from_node=no_aprox,
                        to_node=no_in,
                        node=no,
                        arc_in=a_in,
                        controle=ctrl['tipo'],
                        cap_aprox=ctrl['cap_aprox'],
                        j_aprox=ctrl['j_aprox'],
                        sources=sources_aprox,
                    )
                )

        # Movimentos real -> real
        for idx_in, a_in in entradas:
            no_in = _no_split(no, '2_in', idx_in)
            for idx_out, a_out in saidas:
                no_out = _no_split(no, '3_out', idx_out)
                mov = classificar_movimento(a_in, a_out)
                regra = regras_res.get((no, a_in.arc_id, a_out.arc_id))

                if regra is not None and regra['proibido']:
                    continue

                if regra is not None and regra['penalidade_s'] is not None:
                    pen_s = regra['penalidade_s']
                    sources = {'penalidade_s': regra['origem']}
                elif ctrl is not None and mov in ctrl['penalidades']:
                    pen_s = ctrl['penalidades'][mov]
                    sources = {'penalidade_s': ctrl['origens'].get(mov, 'padrao')}
                else:
                    pen_s = 0.0
                    sources = {}

                extra = {
                    'de_arc_id': a_in.arc_id,
                    'para_arc_id': a_out.arc_id,
                    'de_link_id': a_in.link_id,
                    'para_link_id': a_out.link_id,
                }
                if ctrl is not None and ctrl['tipo'] is not None:
                    extra['controle'] = ctrl['tipo']

                arcs_out.append(
                    _arco_movimento(
                        arc_id=(MOVIMENTO_SCOPE, no, a_in.arc_id, a_out.arc_id),
                        from_node=no_in,
                        to_node=no_out,
                        node=no,
                        penalidade_s=pen_s,
                        movimento=mov,
                        sources=sources,
                        extra_params=extra,
                    )
                )

        # Conectores livres no nó expandido (penalidade zero, nunca proibidos)
        c_ins = conn_in.get(no, [])
        c_outs = conn_out.get(no, [])

        if c_ins:
            no_c_in = _no_split(no, '1_conn_in', 0)
            for idx_out, a_out in saidas:
                no_out = _no_split(no, '3_out', idx_out)
                arcs_out.append(
                    _arco_movimento(
                        arc_id=(MOVIMENTO_SCOPE, no, 'conector_in', a_out.arc_id),
                        from_node=no_c_in,
                        to_node=no_out,
                        node=no,
                        penalidade_s=0.0,
                        movimento='conector',
                        sources={},
                        extra_params={
                            'para_arc_id': a_out.arc_id,
                            'para_link_id': a_out.link_id,
                        },
                    )
                )

        if c_outs:
            no_c_out = _no_split(no, '4_conn_out', 0)
            tag_chegada = '0_aprox' if tem_aprox else '2_in'
            for idx_in, a_in in entradas:
                no_chegada = _no_split(no, tag_chegada, idx_in)
                arcs_out.append(
                    _arco_movimento(
                        arc_id=(MOVIMENTO_SCOPE, no, a_in.arc_id, 'conector_out'),
                        from_node=no_chegada,
                        to_node=no_c_out,
                        node=no,
                        penalidade_s=0.0,
                        movimento='conector',
                        sources={},
                        extra_params={
                            'de_arc_id': a_in.arc_id,
                            'de_link_id': a_in.link_id,
                        },
                    )
                )

        if c_ins and c_outs:
            zonas_in = {a.from_node for _i, a in c_ins}
            zonas_out = {a.to_node for _i, a in c_outs}
            if len(zonas_in | zonas_out) > 1:
                arcs_out.append(
                    _arco_movimento(
                        arc_id=(MOVIMENTO_SCOPE, no, 'conector_in', 'conector_out'),
                        from_node=_no_split(no, '1_conn_in', 0),
                        to_node=_no_split(no, '4_conn_out', 0),
                        node=no,
                        penalidade_s=0.0,
                        movimento='conector',
                        sources={},
                    )
                )

    return arcs_out, avisos


__all__ = [
    'MOVIMENTOS',
    'ANGULO_FRENTE_GRAUS',
    'ANGULO_RETORNO_GRAUS',
    'PENALIDADE_PADRAO_S',
    'CAPACIDADE_APROX_PADRAO_VPH',
    'AKCELIK_J_APROX_PADRAO',
    'angulo_movimento',
    'classificar_movimento',
    'expandir',
]
