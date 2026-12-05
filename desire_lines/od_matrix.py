# coding=utf-8
"""Leitura robusta de matrizes Origem/Destino em formato largo (quadrado).

Módulo Python puro (sem dependência de ``qgis``) que lê arquivos CSV de
matriz OD em formato largo, detecta encoding e delimitador, valida cabeçalho
e forma da tabela, interpreta separadores de milhar/decimal e devolve um
``pandas.DataFrame`` em formato longo com as colunas
``['Origem', 'Destino', 'Passageiros']``.
"""

import csv
import io
import math
import os
import re
import zipfile
import xml.etree.ElementTree as ET


ORIGIN_COLUMN_NAMES = frozenset({'od', 'o/d', 'o-d', 'origem', 'origin', ''})
_UTF8_BOM_MOJIBAKE = 'ï»¿'
_THOUSANDS_DOT_RE = re.compile(r'^-?[1-9]\d{0,2}(\.\d{3})+$')


class MatrixFormatError(ValueError):
    """Erro estrutural ou numérico ao interpretar uma matriz OD larga."""

    def __init__(self, code, **info):
        self.code = code
        self.info = info
        super().__init__(f'{code}: {info}' if info else code)


def _decode_bytes(raw):
    """Decodifica bytes em UTF-8 (com/sem BOM) com fallback para windows-1252."""
    try:
        return raw.decode('utf-8-sig')
    except UnicodeDecodeError:
        return raw.decode('windows-1252')


def _detect_delimiter(text):
    """Decide o delimitador pela primeira linha não vazia: ';' > TAB > ','."""
    first_line = ''
    for line in text.splitlines():
        if line.strip():
            first_line = line
            break
    if not first_line:
        raise MatrixFormatError('empty')
    if ';' in first_line:
        return ';'
    if '\t' in first_line:
        return '\t'
    return ','


def _normalize_column_name(name):
    """Remove espaços, BOM (\\ufeff), mojibake 'ï»¿' e aspas nas bordas."""
    s = str(name)
    while True:
        prev = s
        s = s.strip()
        if s.startswith('\ufeff') or s.endswith('\ufeff'):
            s = s.strip('\ufeff')
        if s.startswith(_UTF8_BOM_MOJIBAKE):
            s = s[len(_UTF8_BOM_MOJIBAKE):]
        s = s.strip('"\'')
        if s == prev:
            break
    return s


def _is_valid_origin_column(name):
    """Retorna True se o nome normalizado é aceito como coluna de origem."""
    lowered = name.lower()
    return lowered in ORIGIN_COLUMN_NAMES or lowered.startswith('unnamed:')


def _parse_numeric_grid(rows, dest_cols):
    """Converte a grade de strings em floats segundo as regras de D3."""
    has_comma = False
    has_dot = False
    all_dots_are_thousands = True

    for row in rows:
        for cell in row:
            if not cell:
                continue
            if ',' in cell:
                has_comma = True
                break
            if '.' in cell:
                has_dot = True
                if all_dots_are_thousands and not _THOUSANDS_DOT_RE.match(cell):
                    all_dots_are_thousands = False
        if has_comma:
            break

    parsed_rows = []
    for row_idx, row in enumerate(rows):
        parsed_row = []
        for col_idx, cell in enumerate(row):
            if not cell:
                parsed_row.append(math.nan)
                continue
            if has_comma:
                normalized = cell.replace('.', '').replace(',', '.')
            elif has_dot and all_dots_are_thousands:
                normalized = cell.replace('.', '')
            else:
                normalized = cell
            try:
                val = float(normalized)
            except ValueError:
                raise MatrixFormatError(
                    'not_numeric',
                    row=row_idx + 2,
                    column=dest_cols[col_idx],
                    value=cell,
                ) from None
            if not math.isfinite(val):
                raise MatrixFormatError(
                    'not_numeric',
                    row=row_idx + 2,
                    column=dest_cols[col_idx],
                    value=cell,
                )
            parsed_row.append(val)
        parsed_rows.append(parsed_row)
    return parsed_rows


def read_wide_matrix(path):
    """Lê um CSV de matriz OD em formato largo e devolve DataFrame longo.

    Retorna um ``pandas.DataFrame`` com as colunas
    ``['Origem', 'Destino', 'Passageiros']``. Levanta ``MatrixFormatError``
    quando o arquivo está vazio, tem menos de duas colunas, não traz uma
    coluna de origem válida na primeira posição ou contém célula não numérica.
    """
    import pandas as pd  # import local: o plugin carrega sem pandas

    with open(path, 'rb') as fh:
        raw = fh.read()

    text = _decode_bytes(raw)
    delimiter = _detect_delimiter(text)

    try:
        df = pd.read_csv(
            io.StringIO(text),
            sep=delimiter,
            dtype=str,
            skipinitialspace=True,
            keep_default_na=False,
        )
    except pd.errors.EmptyDataError:
        raise MatrixFormatError('empty') from None

    columns = [_normalize_column_name(col) for col in df.columns]
    df.columns = columns

    if len(df) == 0:
        raise MatrixFormatError('empty')

    if len(columns) < 2:
        raise MatrixFormatError(
            'single_column',
            delimiter=delimiter,
            columns=columns,
        )

    first_col = columns[0]
    if not _is_valid_origin_column(first_col):
        raise MatrixFormatError('no_origin_column', first=first_col)

    origins = [str(v).strip() for v in df.iloc[:, 0].tolist()]
    dest_cols = columns[1:]
    raw_rows = [
        [str(cell).strip() for cell in row]
        for row in df.iloc[:, 1:].to_numpy().tolist()
    ]
    parsed_rows = _parse_numeric_grid(raw_rows, dest_cols)

    n_rows = len(origins)
    n_dests = len(dest_cols)
    long_origins = origins * n_dests
    long_dests = []
    long_values = []
    for col_idx, dest in enumerate(dest_cols):
        long_dests.extend([dest] * n_rows)
        long_values.extend(
            parsed_rows[row_idx][col_idx] for row_idx in range(n_rows)
        )

    return pd.DataFrame({
        'Origem': long_origins,
        'Destino': long_dests,
        'Passageiros': long_values,
    })


# --- Matrizes largas por classe (issue #4) ----------------------------------
#
# Sem pandas e sem openpyxl: o XLSX é lido com `zipfile` + `iterparse` da
# stdlib, em streaming (matrizes de milhares de zonas, esparsas).

_OD_CORNER_NAMES = frozenset({'o/d', 'od', 'o-d'})
_NS_REL_ID = '{http://schemas.openxmlformats.org/officeDocument/2006/relationships}id'


def _local(tag):
    """Nome do elemento XML sem o namespace."""
    return tag.rsplit('}', 1)[-1]


def _col_index(ref):
    """Índice (0 = A) da coluna de uma referência de célula como 'AB12'."""
    letters = re.match(r'[A-Za-z]+', ref or '')
    if not letters:
        return None
    n = 0
    for ch in letters.group(0).upper():
        n = n * 26 + (ord(ch) - 64)
    return n - 1


def _xlsx_shared_strings(zf):
    """Lista de sharedStrings do arquivo (vazia se não houver a parte)."""
    try:
        fh = zf.open('xl/sharedStrings.xml')
    except KeyError:
        return []
    out = []
    with fh:
        pieces = None
        for event, el in ET.iterparse(fh, events=('start', 'end')):
            name = _local(el.tag)
            if event == 'start':
                if name == 'si':
                    pieces = []
            elif name == 't' and pieces is not None:
                pieces.append(el.text or '')
            elif name == 'si':
                out.append(''.join(pieces or []))
                pieces = None
                el.clear()
    return out


def _xlsx_sheets(zf):
    """Abas do arquivo, na ordem: lista de (nome, caminho da parte no zip)."""
    with zf.open('xl/workbook.xml') as fh:
        wb = ET.parse(fh).getroot()
    with zf.open('xl/_rels/workbook.xml.rels') as fh:
        rels = ET.parse(fh).getroot()
    alvo = {}
    for rel in rels:
        target = rel.get('Target') or ''
        if target.startswith('/'):
            target = target.lstrip('/')
        else:
            target = 'xl/' + target
        alvo[rel.get('Id')] = target
    sheets = []
    for el in wb.iter():
        if _local(el.tag) == 'sheet':
            sheets.append((el.get('name'), alvo.get(el.get(_NS_REL_ID))))
    return sheets


def _xlsx_cells(zf, part, shared):
    """Gera (linha, coluna, tipo, valor) de cada célula não vazia de uma aba.

    `tipo` é 'n' (valor numérico, como float) ou 's' (texto). Linha e coluna
    começam em 0.
    """
    row_no = -1
    with zf.open(part) as fh:
        for _event, el in ET.iterparse(fh, events=('end',)):
            name = _local(el.tag)
            if name == 'row':
                el.clear()
                continue
            if name != 'c':
                continue
            ref = el.get('r')
            col = _col_index(ref)
            m = re.search(r'\d+', ref or '')
            row_no = int(m.group(0)) - 1 if m else row_no + 1
            kind = el.get('t')
            value = None
            for child in el:
                cname = _local(child.tag)
                if cname == 'v':
                    value = child.text
                elif cname == 'is':
                    value = ''.join(t.text or '' for t in child.iter() if _local(t.tag) == 't')
            el.clear()
            if value is None or value == '':
                continue
            if kind == 's':
                try:
                    yield row_no, col, 's', shared[int(value)]
                except (ValueError, IndexError):
                    yield row_no, col, 's', value
            elif kind in ('inlineStr', 'str'):
                yield row_no, col, 's', value
            elif kind in (None, 'n'):
                try:
                    yield row_no, col, 'n', float(value)
                except ValueError:
                    yield row_no, col, 's', value
            else:  # booleano ('b') ou erro ('e'): não numérico
                yield row_no, col, 's', value


def _norm_id(raw):
    """Id de zona normalizado: int quando inteiro, senão texto sem espaços."""
    if isinstance(raw, float):
        return int(raw) if raw.is_integer() else str(raw)
    text = str(raw).strip()
    try:
        return int(text)
    except ValueError:
        try:
            val = float(text)
        except ValueError:
            return text
        return int(val) if val.is_integer() else text


def _ordenar_ids(ids):
    """Ordena ids (int antes de texto, cada grupo em ordem natural)."""
    return sorted(ids, key=lambda i: (isinstance(i, str), i))


def _montar_resultado(dados, classes, nao_numericas):
    """Consolida as matrizes por classe em `(linhas, classes, relatorio)`.

    Args:
        dados (dict): {classe: ({(origem, destino): valor > 0}, {zonas})}, ids
            já normalizados por `_norm_id`.
        classes (list): nomes das classes, na ordem.
        nao_numericas (dict): {classe: células não numéricas ignoradas}.
    """
    todos = set()
    for _cel, zonas in dados.values():
        todos |= zonas
    for cel, _z in dados.values():
        for o, d in cel:
            todos.add(o)
            todos.add(d)
    # Ids viram int só quando todos são inteiros; senão todos viram texto.
    if any(isinstance(i, str) for i in todos):
        conv = str
    else:
        conv = int

    pares = {}
    total = {c: 0.0 for c in classes}
    diag = {c: 0.0 for c in classes}
    zonas_aba = {}
    for classe in classes:
        cel, zonas = dados[classe]
        zonas_aba[classe] = {conv(z) for z in zonas}
        for (o, d), val in cel.items():
            o, d = conv(o), conv(d)
            pares.setdefault((o, d), {c: 0.0 for c in classes})[classe] = val
            total[classe] += val
            if o == d:
                diag[classe] += val
    uniao = {conv(z) for z in todos}
    linhas = [(o, d, pares[(o, d)]) for o, d in sorted(
        pares, key=lambda k: (isinstance(k[0], str), k[0], isinstance(k[1], str), k[1]))]
    relatorio = {
        'zonas': len(uniao),
        'zonas_por_classe': {c: len(zonas_aba[c]) for c in classes},
        'zonas_faltantes': {c: _ordenar_ids(uniao - zonas_aba[c]) for c in classes},
        'total_por_classe': total,
        'diagonal_por_classe': diag,
        'nao_numericas': dict(nao_numericas),
    }
    return linhas, list(classes), relatorio


def ler_matrizes_xlsx(caminho, abas=None):
    """Lê matrizes OD largas (uma por aba) de um XLSX, em streaming.

    Por padrão lê todas as abas cuja célula A1 é ``O/D`` (as demais, como uma
    aba de cadastro de centroides, são ignoradas). A linha 1 e a coluna A
    trazem os ids das zonas; célula vazia vale 0; só entram pares com valor
    maior que 0. Células não numéricas na grade são ignoradas e contadas no
    relatório, nunca em silêncio.

    Args:
        caminho (str): Arquivo ``.xlsx``.
        abas (list | None): Nomes das abas a ler (nesta ordem); None = detecção
            automática pela célula A1.

    Returns:
        tuple: ``(linhas, classes, relatorio)``. `linhas` é uma lista de
        ``(origem, destino, {classe: valor})``; `classes` são os nomes das abas
        lidas, na ordem do arquivo; `relatorio` traz `zonas`,
        `zonas_por_classe`, `zonas_faltantes` (por classe, em relação à união),
        `total_por_classe`, `diagonal_por_classe` e `nao_numericas`.

    Raises:
        MatrixFormatError: arquivo que não é XLSX, aba pedida inexistente,
            nenhuma aba de matriz, ou valor negativo.
    """
    try:
        zf = zipfile.ZipFile(caminho)
    except (zipfile.BadZipFile, OSError) as err:
        raise MatrixFormatError('not_xlsx', path=str(caminho), error=str(err)) from None
    with zf:
        try:
            shared = _xlsx_shared_strings(zf)
            sheets = _xlsx_sheets(zf)
        except (KeyError, ET.ParseError) as err:
            raise MatrixFormatError('not_xlsx', path=str(caminho), error=str(err)) from None
        por_nome = dict(sheets)
        if abas is not None:
            faltam = [a for a in abas if a not in por_nome]
            if faltam:
                raise MatrixFormatError('sheet_not_found', sheets=faltam)
            escolhidas = [(a, por_nome[a]) for a in abas]
        else:
            escolhidas = sheets

        dados, classes, nao_num = {}, [], {}
        for nome, parte in escolhidas:
            if not parte:
                continue
            col_ids, cel, zonas, ignoradas = {}, {}, set(), 0
            canto = None
            linhas_ids = {}
            for r, c, tipo, val in _xlsx_cells(zf, parte, shared):
                if r == 0 and c == 0:
                    canto = str(val).strip().lower() if tipo == 's' else ''
                    if abas is None and canto not in _OD_CORNER_NAMES:
                        break
                    continue
                if r == 0:
                    col_ids[c] = _norm_id(val)
                    zonas.add(col_ids[c])
                elif c == 0:
                    linhas_ids[r] = _norm_id(val)
                    zonas.add(linhas_ids[r])
                else:
                    if tipo != 'n':
                        ignoradas += 1
                        continue
                    if val < 0:
                        raise MatrixFormatError(
                            'negative', sheet=nome, row=r + 1, column=c + 1, value=val)
                    if val == 0:
                        continue
                    # a linha da célula já foi vista (coluna A vem antes na linha)
                    o = linhas_ids.get(r)
                    d = col_ids.get(c)
                    if o is None or d is None:
                        ignoradas += 1
                        continue
                    cel[(o, d)] = cel.get((o, d), 0.0) + val
            if abas is None and canto not in _OD_CORNER_NAMES:
                continue
            dados[nome] = (cel, zonas)
            classes.append(nome)
            nao_num[nome] = ignoradas
    if not classes:
        raise MatrixFormatError('no_matrix_sheet', path=str(caminho))
    return _montar_resultado(dados, classes, nao_num)


def ler_matrizes_csv(caminhos):
    """Lê matrizes OD largas, uma por CSV, sem pandas.

    Args:
        caminhos (dict): {nome da classe: caminho do CSV}. O separador é
            detectado entre ``;``, tab e ``,``; o formato da célula segue as
            regras de `read_wide_matrix` (milhar e decimal).

    Returns:
        tuple: o mesmo `(linhas, classes, relatorio)` de `ler_matrizes_xlsx`.

    Raises:
        MatrixFormatError: arquivo vazio, sem coluna de origem, célula não
            numérica (neste formato ela é erro, não é ignorada) ou valor negativo.
    """
    dados, classes, nao_num = {}, [], {}
    for nome, caminho in caminhos.items():
        with open(caminho, 'rb') as fh:
            text = _decode_bytes(fh.read())
        delim = _detect_delimiter(text)
        rows = [r for r in csv.reader(io.StringIO(text), delimiter=delim)
                if any(c.strip() for c in r)]
        if len(rows) < 2:
            raise MatrixFormatError('empty', sheet=nome)
        header = [_normalize_column_name(c) for c in rows[0]]
        if len(header) < 2:
            raise MatrixFormatError('single_column', delimiter=delim, columns=header)
        if not _is_valid_origin_column(header[0]):
            raise MatrixFormatError('no_origin_column', first=header[0])
        dest_ids = [_norm_id(c) for c in header[1:]]
        body = [[c.strip() for c in r[1:1 + len(dest_ids)]
                 + [''] * (len(dest_ids) - len(r[1:1 + len(dest_ids)]))] for r in rows[1:]]
        origem_ids = [_norm_id(r[0]) for r in rows[1:]]
        valores = _parse_numeric_grid(body, header[1:])
        cel, zonas = {}, set(dest_ids) | set(origem_ids)
        for o, linha in zip(origem_ids, valores):
            for d, val in zip(dest_ids, linha):
                if math.isnan(val) or val == 0:
                    continue
                if val < 0:
                    raise MatrixFormatError(
                        'negative', sheet=nome, origin=o, destination=d, value=val)
                cel[(o, d)] = cel.get((o, d), 0.0) + val
        dados[nome] = (cel, zonas)
        classes.append(nome)
        nao_num[nome] = 0
    if not classes:
        raise MatrixFormatError('empty')
    return _montar_resultado(dados, classes, nao_num)
