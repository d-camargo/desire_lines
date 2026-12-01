# coding=utf-8
"""Leitura robusta de matrizes Origem/Destino em formato largo (quadrado).

Módulo Python puro (sem dependência de ``qgis``) que lê arquivos CSV de
matriz OD em formato largo, detecta encoding e delimitador, valida cabeçalho
e forma da tabela, interpreta separadores de milhar/decimal e devolve um
``pandas.DataFrame`` em formato longo com as colunas
``['Origem', 'Destino', 'Passageiros']``.
"""

import io
import math
import re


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
