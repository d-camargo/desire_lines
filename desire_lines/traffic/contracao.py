# coding=utf-8
"""Contração de cadeias de nós de grau 2 na malha de roteamento (decisão 8).

Malhas reais (especialmente OSM urbano) contêm muitos nós intermediários de
grau 2 entre interseções. Fundir cada cadeia homogênea de arcos em série num
único arco contraído reduz drasticamente o número de nós e arcos do grafo do
Dijkstra e das iterações de equilíbrio sem alterar os fluxos alocados:

- **BPR** e **Cônica** são proporcionais a ``t0``: para uma cadeia de arcos com
  mesma capacidade ``c`` e mesmos parâmetros da VDF,
  ``sum(t_i(v)) == (sum(t0_i)) * phi(v / c)`` e
  ``sum(dt_i/dv) == (sum(t0_i)) * phi'(v / c)``, preservando exatamente
  caminhos mínimos (AoN), função de Beckmann, gap relativo, busca linear e
  produto interno ponderado pela Hessiana (MSA, FW, CFW e BFW).
- **Akçelik** tem atraso aditivo independente de ``t0``: fundir arcos alteraria
  o atraso total, portanto arcos Akçelik nunca são contraídos.

Um nó ``w`` só é contraído quando **todas** as condições da decisão 8 valem:

1. ``w`` não pertence a ``nos_protegidos``;
2. não há auto-laço nem arcos paralelos incidentes a ``w``;
3. ``w`` possui exatamente 2 vizinhos distintos ``u`` e ``z`` (sem ponta solta,
   bifurcação ou confluência), formando passagem pura em mão única
   (``u -> w -> z``) ou mão dupla (``u <-> w <-> z``);
4. todos os arcos incidentes são reais (``scope`` fora de ``VIRTUAL_SCOPES``) e
   nenhum pertence a ``arcos_protegidos``;
5. nenhum arco incidente usa VDF Akçelik;
6. em cada sentido passante ``(a_in, a_out)`` através de ``w``, ``a_in`` e
   ``a_out`` têm a mesma capacidade, a mesma função VDF e os mesmos parâmetros
   VDF.

Módulo em Python puro: não importa nada do QGIS.
"""

from collections import deque
from collections.abc import Mapping
import math

from .network import Arc, VIRTUAL_SCOPES
from .vdf import CONICA_ALPHA_DEFAULT, FUNCOES

CONTRACAO_TAG = 'contraido'

_REL_TOL = 1e-9
_GEOM_TOL = 1e-9


def _float_igual(a, b):
    """Compara dois floats com tolerância relativa estrita (sem confundir 0 com eps)."""
    if a == b:
        return True
    if a == 0.0 or b == 0.0:
        return False
    return math.isclose(a, b, rel_tol=_REL_TOL, abs_tol=0.0)


def _normalizar_funcao(valor):
    """Espelha ``vdf._normalizar_funcao``: normaliza nome da VDF (desconhecido -> 'bpr')."""
    if valor is None:
        return 'bpr'
    s = str(valor).strip().lower()
    s = s.replace('ô', 'o').replace('ç', 'c')
    if s in FUNCOES:
        return s
    return 'bpr'


def _parse_float(raw, default, minimo=None, minimo_estrito=None):
    """Espelha ``vdf._parse_float`` para extração consistente de parâmetros VDF."""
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


def _chave_vdf(arc):
    """Retorna a assinatura de compatibilidade VDF do arco, ou ``None`` se não-fusível.

    - ``'akcelik'`` -> ``None`` (atraso aditivo, não linear em ``t0``).
    - ``'conica'`` -> ``('conica', conica_alpha)``.
    - ``'bpr'`` -> ``('bpr', bpr_alpha_ou_None, bpr_beta_ou_None)``, distinguindo
      parâmetro explícito no arco de herança do global (``None``) para que a
      contração continue exata sob qualquer ``(alpha, beta)`` passado ao motor.
    """
    params = getattr(arc, 'params', None) or {}
    nome = _normalizar_funcao(params.get('funcao_atraso'))
    if nome == 'akcelik':
        return None
    if nome == 'conica':
        ca = _parse_float(
            params.get('conica_alpha'),
            CONICA_ALPHA_DEFAULT,
            minimo_estrito=1.0,
        )
        return ('conica', ca)
    a_val = _parse_float(params.get('bpr_alpha'), None)
    b_val = _parse_float(params.get('bpr_beta'), None)
    return ('bpr', a_val, b_val)


def _vdf_compativel(k1, k2):
    """True se duas assinaturas VDF de :func:`_chave_vdf` são equivalentes."""
    if k1 is None or k2 is None or k1[0] != k2[0]:
        return False
    for p1, p2 in zip(k1[1:], k2[1:]):
        if (p1 is None) != (p2 is None):
            return False
        if p1 is not None and not _float_igual(p1, p2):
            return False
    return True


def _arcos_compativeis(e1, e2, fusivel, cap_of, vdf_of):
    """True se dois arcos consecutivos ``e1 -> e2`` satisfazem a decisão 8."""
    if not (fusivel[e1] and fusivel[e2]):
        return False
    if not _float_igual(cap_of[e1], cap_of[e2]):
        return False
    return _vdf_compativel(vdf_of[e1], vdf_of[e2])


def _pontos_iguais(p1, p2):
    """True se dois vértices 2D coincidem dentro de ``_GEOM_TOL``."""
    return (
        abs(float(p1[0]) - float(p2[0])) <= _GEOM_TOL
        and abs(float(p1[1]) - float(p2[1])) <= _GEOM_TOL
    )


def _concatenar_geometrias(arcos_cadeia):
    """Concatena as polilinhas dos arcos em série deduplicando vértices de junção."""
    pts = []
    for arc in arcos_cadeia:
        geom = getattr(arc, 'geometry', None) or []
        if not geom:
            continue
        if pts and _pontos_iguais(pts[-1], geom[0]):
            pts.extend(geom[1:])
        else:
            pts.extend(geom)
    return pts


def _pares_contracao(w, in_w, out_w, u_of, v_of, fusivel, cap_of, vdf_of):
    """Verifica se o nó ``w`` pode ser contraído e devolve os pares ``(e_in, e_out)``.

    Returns:
        list[tuple[int, int]] | None: Lista com 1 par (mão única) ou 2 pares
            (mão dupla) a fundir, ou ``None`` se alguma condição da decisão 8
            não valer em ``w``.
    """
    n_in = len(in_w)
    n_out = len(out_w)
    if n_in == 0 or n_in != n_out or n_in > 2:
        return None

    vizinhos = set()
    for eid in in_w:
        if not fusivel[eid]:
            return None
        src = u_of[eid]
        if src == w:
            return None
        vizinhos.add(src)
    for eid in out_w:
        if not fusivel[eid]:
            return None
        dst = v_of[eid]
        if dst == w:
            return None
        vizinhos.add(dst)

    if len(vizinhos) != 2:
        return None

    u, z = tuple(vizinhos)
    in_u = [eid for eid in in_w if u_of[eid] == u]
    in_z = [eid for eid in in_w if u_of[eid] == z]
    out_z = [eid for eid in out_w if v_of[eid] == z]
    out_u = [eid for eid in out_w if v_of[eid] == u]

    if len(in_u) > 1 or len(in_z) > 1 or len(out_z) > 1 or len(out_u) > 1:
        return None
    if len(in_u) != len(out_z) or len(in_z) != len(out_u):
        return None

    pares = []
    if in_u:
        if not _arcos_compativeis(in_u[0], out_z[0], fusivel, cap_of, vdf_of):
            return None
        pares.append((in_u[0], out_z[0]))
    if in_z:
        if not _arcos_compativeis(in_z[0], out_u[0], fusivel, cap_of, vdf_of):
            return None
        pares.append((in_z[0], out_u[0]))

    return pares if pares else None


def contrair(arcs, nos_protegidos=(), arcos_protegidos=()):
    """Contrai cadeias homogêneas de nós de grau 2 da malha (decisão 8).

    Os objetos ``Arc`` de entrada nunca são mutados. Arcos não fundidos saem
    como os próprios objetos originais; cada cadeia fundida vira um novo
    ``Arc`` com ``length`` e ``t0`` somados, ``geometry`` concatenada e a lista
    ordenada dos ``arc_id`` originais registrada em ``arc.arcos_originais``,
    ``arc.params['arcos_originais']`` e ``mapa['por_arc_id'][arc.arc_id]``.

    Args:
        arcs (iterable[Arc]): Arcos direcionados da malha (incluindo arcos
            virtuais como conectores e movimentos, se presentes).
        nos_protegidos (iterable): Nós que nunca podem ser removidos (ex.:
            âncoras, origens/destinos sem conector, interseções com controle).
        arcos_protegidos (iterable): Identificadores ``arc_id`` (ou objetos
            ``Arc``) que não podem ser fundidos (ex.: postos de contagem ou
            arcos monitorados em select-link).

    Returns:
        tuple[list[Arc], dict]: ``(arcos_contraidos, mapa)``, onde ``mapa``
            contém:
            - ``'n_originais'`` (int): número de arcos na entrada;
            - ``'n_contraidos'`` (int): número de arcos na saída;
            - ``'nos_removidos'`` (int): número de nós de grau 2 eliminados;
            - ``'por_indice'`` (list[list[int]]): para cada arco contraído
              ``j``, a lista ordenada dos índices originais em ``arcs``;
            - ``'por_arc_id'`` (dict): ``{arc_id_contraido: [arc_id_orig, ...]}``;
            - ``'original_para_contraido'`` (dict): ``{arc_id_orig: arc_id_contraido}``.

    Raises:
        ValueError: Se dois arcos de entrada compartilharem o mesmo ``arc_id``.
    """
    arcs_list = list(arcs or [])
    n_orig = len(arcs_list)

    if n_orig == 0:
        mapa_vazio = {
            'n_originais': 0,
            'n_contraidos': 0,
            'nos_removidos': 0,
            'por_indice': [],
            'por_arc_id': {},
            'original_para_contraido': {},
        }
        return [], mapa_vazio

    nos_prot = set(nos_protegidos) if nos_protegidos else set()
    arcos_prot = {
        getattr(item, 'arc_id', item) for item in (arcos_protegidos or ())
    }

    existing_ids = set()
    u_of = [None] * n_orig
    v_of = [None] * n_orig
    cap_of = [0.0] * n_orig
    vdf_of = [None] * n_orig
    fusivel = [False] * n_orig

    # Lista encadeada plana para concatenar cadeias em O(1) por fusão.
    alive = [True] * n_orig
    head_of = list(range(n_orig))
    tail_of = list(range(n_orig))
    next_orig = [-1] * n_orig
    count_of = [1] * n_orig

    in_arcs = {}
    out_arcs = {}
    nodes_order = []
    seen_nodes = set()

    for i, arc in enumerate(arcs_list):
        aid = arc.arc_id
        if aid in existing_ids:
            raise ValueError(f"Arco duplicado na contração: arc_id={aid!r}.")
        existing_ids.add(aid)

        u = arc.from_node
        v = arc.to_node
        u_of[i] = u
        v_of[i] = v

        if u not in seen_nodes:
            seen_nodes.add(u)
            nodes_order.append(u)
            in_arcs[u] = {}
            out_arcs[u] = {}
        if v not in seen_nodes:
            seen_nodes.add(v)
            nodes_order.append(v)
            in_arcs[v] = {}
            out_arcs[v] = {}

        out_arcs[u][i] = None
        in_arcs[v][i] = None

        scope = getattr(arc, 'scope', None)
        if scope not in VIRTUAL_SCOPES and aid not in arcos_prot and u != v:
            vdf_key = _chave_vdf(arc)
            if vdf_key is not None:
                fusivel[i] = True
                cap_of[i] = float(arc.capacity)
                vdf_of[i] = vdf_key

    fila = deque()
    na_fila = set()
    for node in nodes_order:
        if node not in nos_prot:
            fila.append(node)
            na_fila.add(node)

    nos_removidos = 0
    while fila:
        w = fila.popleft()
        na_fila.discard(w)
        if w in nos_prot:
            continue

        in_w = in_arcs[w]
        out_w = out_arcs[w]
        pares = _pares_contracao(
            w, in_w, out_w, u_of, v_of, fusivel, cap_of, vdf_of
        )
        if pares is None:
            continue

        afetados = set()
        for e_in, e_out in pares:
            src = u_of[e_in]
            dst = v_of[e_out]
            afetados.add(src)
            afetados.add(dst)

            alive[e_out] = False
            next_orig[tail_of[e_in]] = head_of[e_out]
            tail_of[e_in] = tail_of[e_out]
            count_of[e_in] += count_of[e_out]
            v_of[e_in] = dst

            del in_arcs[dst][e_out]
            in_arcs[dst][e_in] = None

        in_w.clear()
        out_w.clear()
        nos_removidos += 1

        for viz in afetados:
            if viz not in nos_prot and viz not in na_fila:
                fila.append(viz)
                na_fila.add(viz)

    arcos_contraidos = []
    por_indice = []
    por_arc_id = {}
    original_para_contraido = {}
    seq = 0

    for eid in range(n_orig):
        if not alive[eid]:
            continue

        if count_of[eid] == 1:
            idx = head_of[eid]
            arc = arcs_list[idx]
            arcos_contraidos.append(arc)
            por_indice.append([idx])
            por_arc_id[arc.arc_id] = [arc.arc_id]
            original_para_contraido[arc.arc_id] = arc.arc_id
            continue

        indices_orig = []
        cur = head_of[eid]
        while cur != -1:
            indices_orig.append(cur)
            cur = next_orig[cur]

        arcos_cadeia = [arcs_list[idx] for idx in indices_orig]
        orig_ids = [a.arc_id for a in arcos_cadeia]
        length_total = sum(float(a.length) for a in arcos_cadeia)
        t0_total = sum(float(a.t0) for a in arcos_cadeia)
        geom = _concatenar_geometrias(arcos_cadeia)

        while (CONTRACAO_TAG, seq) in existing_ids:
            seq += 1
        novo_id = (CONTRACAO_TAG, seq)
        existing_ids.add(novo_id)
        seq += 1

        primeiro = arcos_cadeia[0]
        ultimo = arcos_cadeia[-1]
        params = dict(primeiro.params) if primeiro.params else {}
        params['arcos_originais'] = list(orig_ids)
        sources = dict(primeiro.sources) if primeiro.sources else {}

        novo_arc = Arc(
            arc_id=novo_id,
            link_id=novo_id,
            from_node=primeiro.from_node,
            to_node=ultimo.to_node,
            length=length_total,
            t0=t0_total,
            capacity=primeiro.capacity,
            scope=primeiro.scope,
            params=params,
            sources=sources,
            geometry=geom,
            forward=primeiro.forward,
        )
        novo_arc.arcos_originais = list(orig_ids)

        arcos_contraidos.append(novo_arc)
        por_indice.append(indices_orig)
        por_arc_id[novo_id] = list(orig_ids)
        for oid in orig_ids:
            original_para_contraido[oid] = novo_id

    mapa = {
        'n_originais': n_orig,
        'n_contraidos': len(arcos_contraidos),
        'nos_removidos': nos_removidos,
        'por_indice': por_indice,
        'por_arc_id': por_arc_id,
        'original_para_contraido': original_para_contraido,
    }
    return arcos_contraidos, mapa


def expandir_fluxos(fluxos_contraidos, mapa):
    """Expande fluxos da malha contraída de volta para cada arco original.

    Como cada arco contraído representa uma cadeia em série sem derivações,
    todos os arcos originais da cadeia recebem exatamente o mesmo fluxo do
    arco contraído.

    Args:
        fluxos_contraidos (Sequence[float] | Mapping): Vetor de fluxos na ordem
            de ``arcos_contraidos`` (contrato de ``assignment.assign``) ou
            dicionário ``{arc_id_contraido: fluxo}``.
        mapa (dict): Mapa devolvido por :func:`contrair`.

    Returns:
        list[float] | dict: Lista de fluxos na ordem dos arcos originais
            (quando ``fluxos_contraidos`` é uma sequência) ou dicionário
            ``{arc_id_original: fluxo}`` (quando é um mapeamento).

    Raises:
        ValueError: Se a sequência de fluxos tiver tamanho diferente de
            ``mapa['n_contraidos']``.
    """
    if isinstance(fluxos_contraidos, Mapping):
        por_arc_id = mapa['por_arc_id']
        saida = {}
        for c_id, orig_ids in por_arc_id.items():
            raw = fluxos_contraidos.get(c_id, 0.0)
            val = raw if type(raw) is float else float(raw)
            for oid in orig_ids:
                saida[oid] = val
        return saida

    if not isinstance(fluxos_contraidos, (list, tuple)):
        fluxos_contraidos = list(fluxos_contraidos)

    por_indice = mapa['por_indice']
    if len(fluxos_contraidos) != len(por_indice):
        raise ValueError(
            f"Esperados {len(por_indice)} fluxos contraídos, "
            f"recebidos {len(fluxos_contraidos)}."
        )

    saida = [0.0] * mapa['n_originais']
    for raw, indices in zip(fluxos_contraidos, por_indice):
        val = raw if type(raw) is float else float(raw)
        for idx in indices:
            saida[idx] = val
    return saida


__all__ = ['CONTRACAO_TAG', 'contrair', 'expandir_fluxos']
