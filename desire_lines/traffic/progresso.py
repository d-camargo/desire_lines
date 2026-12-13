# coding=utf-8
"""Infraestrutura de progresso, log por iteração e cancelamento (D1).

Fornece um adaptador em Python puro (sem dependências de Qt/QGIS) para reportar
avanço percentual, etapa, gap relativo, tempo por iteração e cancelamento nos
motores iterativos de ``traffic/``, preservando a compatibilidade com callbacks
legados de 2 argumentos ``progress(atual, total)``.
"""

import math
import time

__all__ = ['Cancelado', 'notificar', 'interno', 'Progresso']


class Cancelado(Exception):
    """Exceção levantada quando o usuário solicita o cancelamento do cálculo."""


def _fracao(atual, total):
    """Converte ``atual/total`` em fração limitada ao intervalo ``[0.0, 1.0]``."""
    if total is None or total <= 0:
        return 0.0
    return max(0.0, min(1.0, float(atual) / float(total)))


def _limitar_pct(pct):
    """Limita um percentual numérico ao intervalo ``[0.0, 100.0]``."""
    return max(0.0, min(100.0, float(pct)))


def _percentual(atual, total):
    """Calcula o percentual ``0.0..100.0`` para uma etapa simples."""
    return _limitar_pct(100.0 * _fracao(atual, total))


def _percentual_combinado(outer, max_outer, atual, total):
    """Combina o passo externo (``outer/max_outer``) com o interno (``atual/total``).

    Para ``outer >= 1``, considera ``outer - 1`` passos externos concluídos e
    soma a fração do passo interno corrente. Para ``outer == 0`` (por exemplo,
    a alocação inicial antes da 1ª iteração externa da ODME), usa base ``0``,
    avançando em ``[0, 100 / max_outer]``.
    """
    frac_in = _fracao(atual, total)
    if max_outer is None or max_outer <= 0:
        return _limitar_pct(100.0 * frac_in)
    base = max(0, outer - 1)
    return _limitar_pct(100.0 * (base + frac_in) / max_outer)


def _gap_valido(gap):
    """Retorna True se ``gap`` for um número finito utilizável para exibição."""
    if gap is None or isinstance(gap, bool):
        return False
    try:
        return math.isfinite(float(gap))
    except (TypeError, ValueError):
        return False


def _rotulo_iteracao(etapa, atual, total):
    """Formata ``'<etapa> <atual>/<total>'`` ou ``'<atual>/<total>'``."""
    contagem = f'{atual}/{total}'
    if etapa:
        return f'{etapa} {contagem}'
    return contagem


def _formatar_texto(etapa, atual, total, gap=None):
    """Formata o texto da iteração com gap relativo opcional."""
    texto = _rotulo_iteracao(etapa, atual, total)
    if _gap_valido(gap):
        return f'{texto} · gap {float(gap):.2e}'
    return texto


def notificar(progress, atual, total, gap=None):
    """Notifica um callback de progresso preservando o contrato de 2 argumentos.

    Se ``progress`` for ``None`` ou não for chamável, não executa nenhuma ação.
    Se ``progress`` declarar ``aceita_gap`` verdadeiro (como :class:`Progresso`),
    encaminha ``progress(atual, total, gap=gap)``; caso contrário, chama apenas
    ``progress(atual, total)`` para manter compatibilidade com callbacks legados.

    Args:
        progress (callable | None): Callback de progresso ou instância de
            :class:`Progresso`.
        atual (int | float): Iteração ou passo concluído.
        total (int | float): Total previsto de iterações ou passos.
        gap (float | None): Gap relativo opcional da iteração.
    """
    if progress is None or not callable(progress):
        return
    if getattr(progress, 'aceita_gap', False):
        progress(atual, total, gap=gap)
    else:
        progress(atual, total)


def interno(progress, etapa, outer, max_outer):
    """Obtém um subprogresso para laços aninhados, ou ``None`` se não suportado.

    Quando ``progress`` possui o método ``interno`` (como :class:`Progresso`),
    retorna ``progress.interno(etapa, outer, max_outer)``. Para ``None`` ou
    callables simples de 2 argumentos, devolve ``None`` para não disparar
    chamadas internas sobre o callback externo.

    Args:
        progress (callable | None): Callback de progresso externo.
        etapa (str): Rótulo da subetapa interna (ex.: ``'alocação'``).
        outer (int): Iteração externa corrente (``0`` na alocação inicial).
        max_outer (int): Total previsto de iterações externas.

    Returns:
        callable | None: Subprogresso chamável ou ``None``.
    """
    metodo = getattr(progress, 'interno', None)
    if callable(metodo):
        return metodo(etapa, outer, max_outer)
    return None


class _ProgressoInterno:
    """Subprogresso filho associado a um :class:`Progresso` pai."""

    aceita_gap = True

    def __init__(self, pai, etapa, outer, max_outer):
        self._pai = pai
        self._etapa = '' if etapa is None else str(etapa)
        self._outer = outer
        self._max_outer = max_outer
        self._ultimo_t = float(pai._relogio())

    def verificar(self):
        """Verifica se o cancelamento foi solicitado no progresso pai.

        Raises:
            Cancelado: Se ``cancelado()`` retornar verdadeiro.
        """
        self._pai.verificar()

    def etapa(self, nome):
        """Atualiza o rótulo da subetapa interna.

        Args:
            nome (str): Novo rótulo para a subetapa interna.

        Raises:
            Cancelado: Se o cancelamento tiver sido solicitado.
        """
        self._pai.verificar()
        self._etapa = '' if nome is None else str(nome)
        self._ultimo_t = float(self._pai._relogio())

    def __call__(self, atual, total, gap=None):
        """Reporta uma iteração do laço interno combinada com o passo externo.

        Args:
            atual (int | float): Iteração interna concluída.
            total (int | float): Total previsto de iterações internas.
            gap (float | None): Gap relativo opcional da iteração interna.

        Raises:
            Cancelado: Se o cancelamento tiver sido solicitado.
        """
        self._pai.verificar()
        pct = _percentual_combinado(self._outer, self._max_outer, atual, total)
        self._pai._pct = pct
        if self._outer and self._outer > 0:
            prefixo_pai = _rotulo_iteracao(
                self._pai._etapa, self._outer, self._max_outer
            )
        else:
            prefixo_pai = self._pai._etapa
        parte_interna = _rotulo_iteracao(self._etapa, atual, total)
        partes = [p for p in (prefixo_pai, parte_interna) if p]
        texto = ' · '.join(partes)
        if _gap_valido(gap):
            texto = f'{texto} · gap {float(gap):.2e}'
        agora = float(self._pai._relogio())
        dt = max(0.0, agora - self._ultimo_t)
        self._ultimo_t = agora
        self._pai._emitir(pct, texto, dt)


class Progresso:
    """Controlador de progresso determinado com etapa, gap, tempo e cancelamento.

    Declara ``aceita_gap = True`` para receber o gap relativo via
    :func:`notificar`, calcula o percentual (0 a 100), formata o texto de status,
    registra uma linha por iteração em ``log`` com o tempo decorrido desde a
    chamada anterior e consulta ``cancelado()`` levantando :class:`Cancelado`.

    Args:
        etapa (str): Rótulo inicial da etapa (ex.: ``'Alocação'``, ``'ODME'``).
        atualizar (callable | None): Callback ``atualizar(pct, texto)`` chamado
            a cada atualização de progresso (ex.: barra de progresso da UI).
        cancelado (callable | None): Predicado ``cancelado() -> bool`` consultado
            para interromper o cálculo via :class:`Cancelado`.
        log (callable | None): Callback ``log(linha)`` que recebe uma linha por
            chamada de iteração (ex.: ``QgsMessageLog``).
        relogio (callable | None): Fonte monotônica de tempo em segundos
            (padrão ``time.monotonic``). Útil para injeção em testes.
    """

    aceita_gap = True

    def __init__(
        self,
        etapa='',
        atualizar=None,
        cancelado=None,
        log=None,
        relogio=None,
    ):
        self._etapa = '' if etapa is None else str(etapa)
        self._atualizar = atualizar
        self._cancelado = cancelado
        self._log = log
        self._relogio = time.monotonic if relogio is None else relogio
        self._ultimo_t = float(self._relogio())
        self._pct = 0.0

    def verificar(self):
        """Verifica se o cancelamento foi solicitado.

        Raises:
            Cancelado: Se ``cancelado()`` retornar verdadeiro.
        """
        if self._cancelado is not None and self._cancelado():
            raise Cancelado('Operação cancelada pelo usuário.')

    def etapa(self, nome, pct=None):
        """Define o rótulo da etapa atual e atualiza a interface.

        Args:
            nome (str): Novo rótulo da etapa.
            pct (float | None): Percentual opcional (0 a 100). Quando ``None``,
                preserva o último percentual reportado.

        Raises:
            Cancelado: Se o cancelamento tiver sido solicitado.
        """
        self.verificar()
        self._etapa = '' if nome is None else str(nome)
        if pct is not None:
            self._pct = _limitar_pct(pct)
        self._ultimo_t = float(self._relogio())
        if self._atualizar is not None:
            self._atualizar(self._pct, self._etapa)
            self.verificar()

    def interno(self, etapa, outer, max_outer):
        """Cria um subprogresso filho para um laço aninhado.

        Args:
            etapa (str): Rótulo da subetapa interna (ex.: ``'alocação'``).
            outer (int): Passo externo atual (``0`` para passo inicial).
            max_outer (int): Total previsto de passos externos.

        Returns:
            _ProgressoInterno: Subprogresso chamável com ``aceita_gap = True``.
        """
        return _ProgressoInterno(self, etapa, outer, max_outer)

    def _emitir(self, pct, texto, dt):
        """Despacha atualização de UI, registra linha no log e recheca cancelamento."""
        if self._atualizar is not None:
            self._atualizar(pct, texto)
        if self._log is not None:
            self._log(f'{texto} · {dt:.2f}s')
        if self._atualizar is not None:
            self.verificar()

    def __call__(self, atual, total, gap=None):
        """Reporta o avanço de uma iteração da etapa atual.

        Args:
            atual (int | float): Iteração ou passo concluído.
            total (int | float): Total previsto de iterações ou passos.
            gap (float | None): Gap relativo opcional da iteração.

        Raises:
            Cancelado: Se o cancelamento tiver sido solicitado.
        """
        self.verificar()
        pct = _percentual(atual, total)
        self._pct = pct
        texto = _formatar_texto(self._etapa, atual, total, gap=gap)
        agora = float(self._relogio())
        dt = max(0.0, agora - self._ultimo_t)
        self._ultimo_t = agora
        self._emitir(pct, texto, dt)
