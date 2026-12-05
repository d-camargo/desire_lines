# coding=utf-8
"""Indicadores de sistema e comparação de cenários de alocação (Python puro).

Um "registro" é um dict com as chaves `arc_id, link_id, sentido, comp_m,
volume, vc, los, tempo_h, atraso_h, escopo` — os mesmos nomes de campo da
camada de `outputs.flows_to_layer`. Valor numérico `None` conta como 0.0.
Nada aqui importa `qgis`.
"""

import unicodedata

LOS_ORDEM = ('A', 'B', 'C', 'D', 'E', 'F')

# (chave, rótulo em inglês — traduzido pela GUI, unidade)
INDICADORES = [
    ('extensao_km', 'Network length', 'km'),
    ('veic_km', 'Vehicle-kilometres', 'veh·km'),
    ('veic_h', 'Vehicle-hours', 'veh·h'),
    ('atraso_veic_h', 'Vehicle-hours of delay', 'veh·h'),
    ('vel_media_kmh', 'Average speed', 'km/h'),
    ('km_vc_acima_1', 'Length with v/c > 1', 'km'),
    ('vc_max', 'Maximum v/c', ''),
]

MUDANCAS_LOS = ('piorou', 'melhorou', 'igual', 'novo', 'removido')


def _num(valor):
    """Converte para float; None vira 0.0."""
    return 0.0 if valor is None else float(valor)


def indicadores(registros):
    """Calcula os indicadores de sistema de um conjunto de registros.

    Args:
        registros (list[dict]): Registros de arcos publicados.

    Returns:
        dict: n_arcos, extensao_km, veic_km, veic_h, atraso_veic_h,
            vel_media_kmh (None se veic_h == 0), km_vc_acima_1, vc_max,
            extensao_por_los ({A..F: km}, mais '?' só se houver LOS fora da
            lista) e arcos_urbanos.
    """
    registros = list(registros or [])
    extensao_km = 0.0
    veic_km = 0.0
    veic_h = 0.0
    atraso = 0.0
    km_vc1 = 0.0
    vc_max = 0.0
    por_los = {k: 0.0 for k in LOS_ORDEM}
    urbanos = 0
    for r in registros:
        comp_km = _num(r.get('comp_m')) / 1000.0
        vol = _num(r.get('volume'))
        vc = _num(r.get('vc'))
        extensao_km += comp_km
        veic_km += vol * comp_km
        veic_h += vol * _num(r.get('tempo_h'))
        atraso += vol * _num(r.get('atraso_h'))
        if vc > 1.0:
            km_vc1 += comp_km
        if vc > vc_max:
            vc_max = vc
        los = r.get('los')
        if los in por_los:
            por_los[los] += comp_km
        else:
            por_los['?'] = por_los.get('?', 0.0) + comp_km
        if r.get('escopo') == 'urbano':
            urbanos += 1
    return {
        'n_arcos': len(registros),
        'extensao_km': extensao_km,
        'veic_km': veic_km,
        'veic_h': veic_h,
        'atraso_veic_h': atraso,
        'vel_media_kmh': (veic_km / veic_h) if veic_h > 0.0 else None,
        'km_vc_acima_1': km_vc1,
        'vc_max': vc_max,
        'extensao_por_los': por_los,
        'arcos_urbanos': urbanos,
    }


def diferenca_indicadores(ind_base, ind_prop):
    """Diferença proposto − base para cada indicador escalar de INDICADORES.

    `delta_pct` é em porcentagem (ex.: 12.5 = +12,5 %) e fica None se a base
    for 0 ou None. `delta` fica None se algum dos lados for None.

    Returns:
        list[dict]: {chave, rotulo, unidade, base, proposto, delta, delta_pct}.
    """
    linhas = []
    for chave, rotulo, unidade in INDICADORES:
        base = ind_base.get(chave)
        prop = ind_prop.get(chave)
        if base is None or prop is None:
            delta = None
        else:
            delta = prop - base
        if delta is None or not base:
            delta_pct = None
        else:
            delta_pct = delta / base * 100.0
        linhas.append({
            'chave': chave, 'rotulo': rotulo, 'unidade': unidade,
            'base': base, 'proposto': prop, 'delta': delta,
            'delta_pct': delta_pct,
        })
    return linhas


def _indexar(registros, lado):
    """Indexa registros por arc_id (str); duplicado levanta ValueError."""
    indice = {}
    for r in registros or []:
        chave = str(r.get('arc_id'))
        if chave in indice:
            raise ValueError(
                f"arc_id duplicado no lado '{lado}': {chave}")
        indice[chave] = r
    return indice


def _mudanca_los(los_base, los_prop):
    """'piorou' | 'melhorou' | 'igual' pela posição em LOS_ORDEM."""
    if los_base not in LOS_ORDEM or los_prop not in LOS_ORDEM:
        return 'igual'
    ib = LOS_ORDEM.index(los_base)
    ip = LOS_ORDEM.index(los_prop)
    if ip > ib:
        return 'piorou'
    if ip < ib:
        return 'melhorou'
    return 'igual'


def comparar(base, proposto):
    """Casa os registros dos dois cenários por arc_id.

    Args:
        base (list[dict]): Registros do cenário base.
        proposto (list[dict]): Registros do cenário proposto.

    Returns:
        list[dict]: Uma linha por arc_id da união, ordenada por arc_id (str),
            com arc_id, link_id, sentido, comp_m, status ('ambos' | 'so_base'
            | 'so_proposto'), vol_base, vol_prop, dvol, dvol_pct (em %; None
            se vol_base == 0 ou status != 'ambos'), vc_base, vc_prop, dvc,
            los_base, los_prop e mudanca_los.

    Raises:
        ValueError: se um lado tiver arc_id duplicado.
    """
    ib = _indexar(base, 'base')
    ip = _indexar(proposto, 'proposto')
    linhas = []
    for arc_id in sorted(set(ib) | set(ip)):
        rb = ib.get(arc_id)
        rp = ip.get(arc_id)
        if rb is not None and rp is not None:
            status = 'ambos'
        elif rb is not None:
            status = 'so_base'
        else:
            status = 'so_proposto'
        ref = rp if rp is not None else rb
        vol_b = _num(rb.get('volume')) if rb is not None else 0.0
        vol_p = _num(rp.get('volume')) if rp is not None else 0.0
        dvol = vol_p - vol_b
        dvol_pct = (dvol / vol_b * 100.0) if (status == 'ambos' and vol_b != 0.0) else None
        vc_b = _num(rb.get('vc')) if rb is not None else None
        vc_p = _num(rp.get('vc')) if rp is not None else None
        dvc = (vc_p - vc_b) if status == 'ambos' else None
        los_b = (rb.get('los') or '') if rb is not None else ''
        los_p = (rp.get('los') or '') if rp is not None else ''
        if status == 'ambos':
            mudanca = _mudanca_los(los_b, los_p)
        elif status == 'so_proposto':
            mudanca = 'novo'
        else:
            mudanca = 'removido'
        comp_m = ref.get('comp_m')
        linhas.append({
            'arc_id': arc_id,
            'link_id': ref.get('link_id'),
            'sentido': ref.get('sentido'),
            'comp_m': _num(comp_m),
            'status': status,
            'vol_base': vol_b,
            'vol_prop': vol_p,
            'dvol': dvol,
            'dvol_pct': dvol_pct,
            'vc_base': vc_b,
            'vc_prop': vc_p,
            'dvc': dvc,
            'los_base': los_b,
            'los_prop': los_p,
            'mudanca_los': mudanca,
        })
    return linhas


def resumo_mudancas(linhas):
    """Conta arcos e extensão (km) por `mudanca_los`.

    Returns:
        dict: {mudanca: {'n': arcos, 'km': extensão}} com as cinco mudanças
            (piorou, melhorou, igual, novo, removido), zeradas se ausentes.
    """
    resumo = {m: {'n': 0, 'km': 0.0} for m in MUDANCAS_LOS}
    for linha in linhas or []:
        item = resumo.setdefault(linha['mudanca_los'], {'n': 0, 'km': 0.0})
        item['n'] += 1
        item['km'] += _num(linha.get('comp_m')) / 1000.0
    return resumo


def maiores_variacoes(linhas, n):
    """As `n` linhas de maior |dvol|; empate decidido por arc_id."""
    ordenadas = sorted(
        linhas or [], key=lambda l: (-abs(_num(l.get('dvol'))), str(l.get('arc_id'))))
    return ordenadas[:max(0, int(n))]


def slug(nome, max_len=30):
    """Normaliza um nome para uso em nome de tabela.

    Minúsculas, sem acentos, tudo fora de [a-z0-9] vira '_', sem '_' repetido
    nem nas pontas, cortado em `max_len`. Vazio → ''.
    """
    texto = unicodedata.normalize('NFKD', str(nome or ''))
    texto = ''.join(c for c in texto if not unicodedata.combining(c)).lower()
    saida = []
    for c in texto:
        ok = ('a' <= c <= 'z') or ('0' <= c <= '9')
        if ok:
            saida.append(c)
        elif not saida or saida[-1] != '_':
            saida.append('_')
    return ''.join(saida).strip('_')[:max_len].strip('_')


__all__ = [
    'LOS_ORDEM', 'INDICADORES', 'MUDANCAS_LOS', 'indicadores',
    'diferenca_indicadores', 'comparar', 'resumo_mudancas',
    'maiores_variacoes', 'slug',
]
