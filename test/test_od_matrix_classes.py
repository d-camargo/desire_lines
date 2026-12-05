# coding=utf-8
"""Leitores de matrizes largas por classe (XLSX e CSV), sem pandas (issue #4)."""

import os
import shutil
import tempfile
import unittest

from desire_lines.od_matrix import (
    MatrixFormatError,
    ler_matrizes_csv,
    ler_matrizes_xlsx,
)
from test.xlsx_sintetico import escrever_xlsx

GRADE_L = [
    ['O/D', 1, 2, 3],
    [1, 5, 10, None],
    [2, None, 7, 1],
    [3, 4, None, None],
]
GRADE_P = [
    [('inline', 'O/D'), 1, 2, 4],          # zona 3 ausente, zona 4 só aqui
    [1, None, 2, 0],
    [4, 8, None, 3],
]


class TestXlsx(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.caminho = os.path.join(self.tmp, 'm.xlsx')

    def _escrever(self, abas):
        escrever_xlsx(self.caminho, abas)

    def test_duas_abas_diagonal_e_relatorio(self):
        self._escrever([
            ('Centroides', [['Node_ID', 'Centroide'], [1, 'A'], ['-', 'B']]),
            ('Matriz_L', GRADE_L),
            ('Matriz_P', GRADE_P),
        ])
        linhas, classes, rel = ler_matrizes_xlsx(self.caminho)
        self.assertEqual(classes, ['Matriz_L', 'Matriz_P'])   # Centroides ignorada
        d = {(o, dd): v for o, dd, v in linhas}
        self.assertEqual(d[(1, 1)], {'Matriz_L': 5.0, 'Matriz_P': 0.0})
        self.assertEqual(d[(1, 2)], {'Matriz_L': 10.0, 'Matriz_P': 2.0})
        self.assertEqual(d[(4, 1)]['Matriz_P'], 8.0)
        self.assertNotIn((1, 4), d)            # valor 0 explícito não vira par
        self.assertNotIn((1, 3), d)            # célula vazia
        self.assertTrue(all(isinstance(o, int) and isinstance(x, int) for o, x, _v in linhas))
        self.assertEqual(rel['total_por_classe'], {'Matriz_L': 27.0, 'Matriz_P': 13.0})
        self.assertEqual(rel['diagonal_por_classe'], {'Matriz_L': 12.0, 'Matriz_P': 3.0})
        self.assertEqual(rel['zonas'], 4)
        self.assertEqual(rel['zonas_por_classe'], {'Matriz_L': 3, 'Matriz_P': 3})
        self.assertEqual(rel['zonas_faltantes'], {'Matriz_L': [4], 'Matriz_P': [3]})
        self.assertEqual(rel['nao_numericas'], {'Matriz_L': 0, 'Matriz_P': 0})

    def test_abas_explicitas(self):
        self._escrever([('Matriz_L', GRADE_L), ('Matriz_P', GRADE_P)])
        _l, classes, _r = ler_matrizes_xlsx(self.caminho, abas=['Matriz_P'])
        self.assertEqual(classes, ['Matriz_P'])
        with self.assertRaises(MatrixFormatError) as cm:
            ler_matrizes_xlsx(self.caminho, abas=['Nao_existe'])
        self.assertEqual(cm.exception.code, 'sheet_not_found')

    def test_celula_nao_numerica_e_contada(self):
        grade = [['O/D', 1, 2], [1, 'abc', 3], [2, 1, None]]
        self._escrever([('M', grade)])
        linhas, _c, rel = ler_matrizes_xlsx(self.caminho)
        self.assertEqual(rel['nao_numericas'], {'M': 1})
        self.assertEqual(rel['total_por_classe']['M'], 4.0)
        self.assertEqual(len(linhas), 2)

    def test_negativo_levanta(self):
        self._escrever([('M', [['O/D', 1], [1, -2]])])
        with self.assertRaises(MatrixFormatError) as cm:
            ler_matrizes_xlsx(self.caminho)
        self.assertEqual(cm.exception.code, 'negative')

    def test_ids_texto_viram_todos_texto(self):
        self._escrever([('M', [['O/D', 'a', 2], ['a', 1, 1], [2, 1, 1]])])
        linhas, _c, rel = ler_matrizes_xlsx(self.caminho)
        self.assertTrue(all(isinstance(o, str) for o, _d, _v in linhas))

    def test_sem_aba_de_matriz_e_arquivo_invalido(self):
        self._escrever([('Centroides', [['Node_ID'], [1]])])
        with self.assertRaises(MatrixFormatError) as cm:
            ler_matrizes_xlsx(self.caminho)
        self.assertEqual(cm.exception.code, 'no_matrix_sheet')
        ruim = os.path.join(self.tmp, 'x.xlsx')
        with open(ruim, 'wb') as fh:
            fh.write(b'nao e zip')
        with self.assertRaises(MatrixFormatError) as cm:
            ler_matrizes_xlsx(ruim)
        self.assertEqual(cm.exception.code, 'not_xlsx')

    def test_importa_sem_pandas(self):
        """O módulo carrega sem pandas: o import dele é preguiçoso."""
        import subprocess
        import sys
        codigo = ("import sys; sys.modules['pandas'] = None; "
                  "import desire_lines.od_matrix as m; print(m.ler_matrizes_xlsx.__name__)")
        raiz = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        out = subprocess.run([sys.executable, '-c', codigo], cwd=raiz,
                             capture_output=True, text=True)
        self.assertEqual(out.returncode, 0, out.stderr)


class TestCsv(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp, True)

    def _csv(self, nome, texto):
        caminho = os.path.join(self.tmp, nome)
        with open(caminho, 'w', encoding='utf-8') as fh:
            fh.write(texto)
        return caminho

    def test_dois_csv_separadores_diferentes(self):
        a = self._csv('Matriz_L.csv', 'O/D;1;2\n1;5;10\n2;;7\n')
        b = self._csv('Matriz_P.csv', 'O/D,1,2,3\n1,0,2,\n3,1,,\n')
        linhas, classes, rel = ler_matrizes_csv({'Matriz_L': a, 'Matriz_P': b})
        self.assertEqual(classes, ['Matriz_L', 'Matriz_P'])
        d = {(o, dd): v for o, dd, v in linhas}
        self.assertEqual(d[(1, 2)], {'Matriz_L': 10.0, 'Matriz_P': 2.0})
        self.assertEqual(d[(3, 1)], {'Matriz_L': 0.0, 'Matriz_P': 1.0})
        self.assertEqual(rel['total_por_classe'], {'Matriz_L': 22.0, 'Matriz_P': 3.0})
        self.assertEqual(rel['diagonal_por_classe'], {'Matriz_L': 12.0, 'Matriz_P': 0.0})
        self.assertEqual(rel['zonas_faltantes']['Matriz_L'], [3])
        self.assertEqual(rel['zonas_faltantes']['Matriz_P'], [])

    def test_erros(self):
        com_letra = self._csv('x.csv', 'O/D;1\n1;abc\n')
        with self.assertRaises(MatrixFormatError):
            ler_matrizes_csv({'x': com_letra})
        neg = self._csv('n.csv', 'O/D;1\n1;-3\n')
        with self.assertRaises(MatrixFormatError) as cm:
            ler_matrizes_csv({'n': neg})
        self.assertEqual(cm.exception.code, 'negative')
        sem_origem = self._csv('s.csv', 'Foo;1\n1;3\n')
        with self.assertRaises(MatrixFormatError) as cm:
            ler_matrizes_csv({'s': sem_origem})
        self.assertEqual(cm.exception.code, 'no_origin_column')


if __name__ == '__main__':
    unittest.main()
