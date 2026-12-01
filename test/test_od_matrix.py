# coding=utf-8
"""Testes unitários para o módulo od_matrix (leitura robusta de matriz OD larga)."""

from pathlib import Path

import pytest

pd = pytest.importorskip('pandas')

from desire_lines.od_matrix import MatrixFormatError, read_wide_matrix


ROOT_DIR = Path(__file__).resolve().parent.parent
RMSP_CSV = ROOT_DIR / 'examples' / 'RMSP' / 'Tab24_OD2017.csv'


def _pair_value(df, origem, destino):
    rows = df[(df['Origem'] == origem) & (df['Destino'] == destino)]
    assert len(rows) == 1
    return rows.iloc[0]['Passageiros']


def test_rmsp_example_matrix():
    """(a) Exemplo RMSP: 517 destinos, 517x517 linhas e milhar 1.016 -> 1016.0."""
    df = read_wide_matrix(RMSP_CSV)
    assert list(df.columns) == ['Origem', 'Destino', 'Passageiros']
    assert df['Destino'].nunique() == 517
    assert len(df) == 517 * 517
    # No Tab24_OD2017.csv a 24ª coluna (contando OD) é o destino '23', que vale '1.016'.
    assert _pair_value(df, '1', '23') == 1016.0
    assert _pair_value(df, '1', '116') == 2919.0


def test_utf8_with_bom_semicolon(tmp_path):
    """(b) UTF-8 com BOM e ';': origem lida e sem '\\ufeff' em lugar nenhum."""
    path = tmp_path / 'bom.csv'
    content = 'OD;A;B\nA;10;20\nB;30;40\n'.encode('utf-8-sig')
    assert content.startswith(b'\xef\xbb\xbf')
    path.write_bytes(content)

    df = read_wide_matrix(path)
    assert list(df.columns) == ['Origem', 'Destino', 'Passageiros']
    assert set(df['Origem']) == {'A', 'B'}
    assert all('\ufeff' not in col for col in df.columns)
    assert all('\ufeff' not in val for val in df['Origem'])
    assert all('\ufeff' not in val for val in df['Destino'])
    assert _pair_value(df, 'A', 'B') == 20.0


def test_windows_1252_accented_zone(tmp_path):
    """(c) windows-1252 com zona 'São Paulo' (bytes não UTF-8)."""
    path = tmp_path / 'cp1252.csv'
    raw = 'OD;São Paulo;Campinas\nSão Paulo;100;50\nCampinas;40;80\n'.encode('windows-1252')
    with pytest.raises(UnicodeDecodeError):
        raw.decode('utf-8')
    path.write_bytes(raw)

    df = read_wide_matrix(path)
    assert 'São Paulo' in set(df['Origem'])
    assert 'São Paulo' in set(df['Destino'])
    assert _pair_value(df, 'São Paulo', 'Campinas') == 50.0


def test_comma_and_tab_delimiters_match_semicolon(tmp_path):
    """(d) delimitador ',' e (e) TAB produzem o mesmo resultado que ';'."""
    semi_path = tmp_path / 'semi.csv'
    comma_path = tmp_path / 'comma.csv'
    tab_path = tmp_path / 'tab.csv'

    semi_path.write_bytes(b'OD;A;B\nA;10;20\nB;30;40\n')
    comma_path.write_bytes(b'OD,A,B\nA,10,20\nB,30,40\n')
    tab_path.write_bytes(b'OD\tA\tB\nA\t10\t20\nB\t30\t40\n')

    df_semi = read_wide_matrix(semi_path)
    df_comma = read_wide_matrix(comma_path)
    df_tab = read_wide_matrix(tab_path)

    pd.testing.assert_frame_equal(df_comma, df_semi)
    pd.testing.assert_frame_equal(df_tab, df_semi)


@pytest.mark.parametrize(
    'header',
    [
        ' od ;A;B',
        '"OD";A;B',
        'Origem;A;B',
        ';A;B',
        'ï»¿OD;A;B',
    ],
)
def test_accepted_origin_headers(tmp_path, header):
    """(f) Variações válidas de cabeçalho da primeira coluna são aceitas."""
    path = tmp_path / 'header.csv'
    path.write_bytes(f'{header}\nA;1;2\nB;3;4\n'.encode('utf-8'))

    df = read_wide_matrix(path)
    assert list(df.columns) == ['Origem', 'Destino', 'Passageiros']
    assert _pair_value(df, 'A', 'B') == 2.0
    assert _pair_value(df, 'B', 'A') == 3.0


def test_invalid_origin_column_name(tmp_path):
    """(g) Primeira coluna 'Zona' levanta no_origin_column com info['first'] == 'Zona'."""
    path = tmp_path / 'zona.csv'
    path.write_bytes(b'Zona;A;B\nA;1;2\nB;3;4\n')

    with pytest.raises(MatrixFormatError) as excinfo:
        read_wide_matrix(path)

    assert excinfo.value.code == 'no_origin_column'
    assert excinfo.value.info['first'] == 'Zona'


def test_single_column_error(tmp_path):
    """(h) Arquivo de uma coluna só ('OD|A|B') levanta single_column."""
    path = tmp_path / 'pipe.csv'
    path.write_bytes(b'OD|A|B\nA|1|2\nB|3|4\n')

    with pytest.raises(MatrixFormatError) as excinfo:
        read_wide_matrix(path)

    assert excinfo.value.code == 'single_column'
    assert excinfo.value.info['delimiter'] == ','
    assert excinfo.value.info['columns'] == ['OD|A|B']


def test_header_only_is_empty(tmp_path):
    """(i) Arquivo com apenas o cabeçalho levanta empty."""
    path = tmp_path / 'header_only.csv'
    path.write_bytes(b'OD;A;B\n')

    with pytest.raises(MatrixFormatError) as excinfo:
        read_wide_matrix(path)

    assert excinfo.value.code == 'empty'


def test_numeric_formats_decimal_and_thousands(tmp_path):
    """(j) Decimal vírgula, decimal ponto e milhar com ponto (sem vírgula)."""
    br_path = tmp_path / 'br.csv'
    br_path.write_bytes(b'OD;A;B\nA;450,5;1.234,5\nB; ;0\n')
    df_br = read_wide_matrix(br_path)
    assert _pair_value(df_br, 'A', 'A') == 450.5
    assert _pair_value(df_br, 'A', 'B') == 1234.5
    assert pd.isna(_pair_value(df_br, 'B', 'A'))
    assert _pair_value(df_br, 'B', 'B') == 0.0

    dot_dec_path = tmp_path / 'dot_dec.csv'
    dot_dec_path.write_bytes(b'OD;A;B\nA;450.5;10\nB;0;2.5\n')
    df_dot_dec = read_wide_matrix(dot_dec_path)
    assert _pair_value(df_dot_dec, 'A', 'A') == 450.5
    assert _pair_value(df_dot_dec, 'B', 'B') == 2.5

    dot_thou_path = tmp_path / 'dot_thou.csv'
    dot_thou_path.write_bytes(b'OD;A;B\nA;2.919;10\nB;0;1.000\n')
    df_dot_thou = read_wide_matrix(dot_thou_path)
    assert _pair_value(df_dot_thou, 'A', 'A') == 2919.0
    assert _pair_value(df_dot_thou, 'B', 'B') == 1000.0


def test_non_numeric_cell_error(tmp_path):
    """(k) Célula 'abc' levanta not_numeric com linha, coluna e valor."""
    path = tmp_path / 'bad_num.csv'
    path.write_bytes(b'OD;A;B\nA;10;20\nB;abc;40\n')

    with pytest.raises(MatrixFormatError) as excinfo:
        read_wide_matrix(path)

    assert excinfo.value.code == 'not_numeric'
    assert excinfo.value.info['row'] == 3
    assert excinfo.value.info['column'] == 'A'
    assert excinfo.value.info['value'] == 'abc'
