# coding=utf-8
"""Gera XLSX sintético mínimo com `zipfile` (sem openpyxl), para os testes."""

import zipfile
from xml.sax.saxutils import escape

_NS = 'http://schemas.openxmlformats.org/spreadsheetml/2006/main'
_NS_R = 'http://schemas.openxmlformats.org/officeDocument/2006/relationships'


def _ref(col, row):
    letras = ''
    n = col + 1
    while n:
        n, r = divmod(n - 1, 26)
        letras = chr(65 + r) + letras
    return '%s%d' % (letras, row + 1)


def escrever_xlsx(caminho, abas):
    """Escreve um XLSX.

    Args:
        caminho (str): Arquivo de saída.
        abas (list): [(nome, grade)], com grade = lista de linhas e cada célula
            sendo None (vazia), número, texto (vai para sharedStrings) ou
            ``('inline', texto)`` (vai como inlineStr).
    """
    compartilhadas = []

    def indice(texto):
        if texto not in compartilhadas:
            compartilhadas.append(texto)
        return compartilhadas.index(texto)

    partes = {}
    for n, (_nome, grade) in enumerate(abas, start=1):
        linhas = []
        for r, linha in enumerate(grade):
            celulas = []
            for c, val in enumerate(linha):
                if val is None:
                    continue
                ref = _ref(c, r)
                if isinstance(val, tuple) and val[0] == 'inline':
                    celulas.append('<c r="%s" t="inlineStr"><is><t>%s</t></is></c>'
                                   % (ref, escape(val[1])))
                elif isinstance(val, str):
                    celulas.append('<c r="%s" t="s"><v>%d</v></c>' % (ref, indice(val)))
                else:
                    celulas.append('<c r="%s"><v>%s</v></c>' % (ref, repr(val)))
            linhas.append('<row r="%d">%s</row>' % (r + 1, ''.join(celulas)))
        partes['xl/worksheets/sheet%d.xml' % n] = (
            '<?xml version="1.0" encoding="UTF-8"?><worksheet xmlns="%s">'
            '<sheetData>%s</sheetData></worksheet>' % (_NS, ''.join(linhas)))

    sheets = ''.join(
        '<sheet name="%s" sheetId="%d" r:id="rId%d"/>' % (escape(nome), n, n)
        for n, (nome, _g) in enumerate(abas, start=1))
    rels = ''.join(
        '<Relationship Id="rId%d" Type="worksheet" Target="worksheets/sheet%d.xml"/>' % (n, n)
        for n in range(1, len(abas) + 1))
    with zipfile.ZipFile(caminho, 'w') as zf:
        zf.writestr('xl/workbook.xml',
                    '<?xml version="1.0"?><workbook xmlns="%s" xmlns:r="%s"><sheets>%s</sheets>'
                    '</workbook>' % (_NS, _NS_R, sheets))
        zf.writestr('xl/_rels/workbook.xml.rels',
                    '<?xml version="1.0"?><Relationships xmlns="http://schemas.openxmlformats.org/'
                    'package/2006/relationships">%s</Relationships>' % rels)
        zf.writestr('xl/sharedStrings.xml',
                    '<?xml version="1.0"?><sst xmlns="%s">%s</sst>' % (_NS, ''.join(
                        '<si><t>%s</t></si>' % escape(t) for t in compartilhadas)))
        for nome, xml in partes.items():
            zf.writestr(nome, xml)
