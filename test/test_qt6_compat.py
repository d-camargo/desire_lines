# coding=utf-8
"""Gate de regressão de compatibilidade Qt6 / QGIS 4 (Decisões 1 e 2).

Por que este teste existe:
    A suíte local e o CI rodam hoje sobre PyQt5 / QGIS 3.x, onde as formas
    curtas (enums sem escopo como ``Qt.UserRole``, ``Qgis.Warning``,
    ``QgsWkbTypes.LineGeometry``, ``QVariant.String``, ``.exec_()`` ou
    ``from PyQt5``) ainda funcionam sem erro e só quebram em tempo de execução
    no PyQt6 / QGIS 4. Este gate varre estaticamente todos os ``.py`` de
    ``desire_lines/`` para barrar regressões antes do release.

Isenção por pragma:
    Fallbacks legítimos para QGIS 3.x antigo podem isentar a **própria linha**
    com ``# qt6-compat: <justificativa>``. O pragma exige dois-pontos e texto
    de justificativa não vazio; ``# qt6-compat:`` vazio e ``# qt6-compat`` sem
    dois-pontos não isentam, e o pragma nunca vale para linhas vizinhas.
"""

import io
import re
import tokenize
import unittest
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
PLUGIN_DIR = ROOT_DIR / "desire_lines"

# Pragma válido: precisa de ':' seguido de justificativa não vazia.
_PRAGMA_RE = re.compile(r"#\s*qt6-compat\s*:\s*\S")

# Pares (regex, forma recomendada) para APIs legadas Qt5 / QGIS 3.
_LEGACY_PATTERNS = (
    (
        re.compile(r"\b(?:from|import)\s+PyQt[456]\b"),
        "from qgis.PyQt ...",
    ),
    (
        re.compile(r"\.exec_\s*\("),
        ".exec()",
    ),
    (
        re.compile(r"(?<![.\w])Qt\.[A-Z][A-Za-z0-9_]*\b(?!\s*[.(])"),
        "Qt.<Enum>.<Membro>",
    ),
    (
        re.compile(r"(?<![.\w])QVariant\.[A-Z][A-Za-z0-9_]*\b"),
        "QMetaType.Type.<Tipo>",
    ),
    (
        re.compile(
            r"(?<![.\w])Qgis\.(?:[A-Z][A-Za-z0-9_]*[a-z][A-Za-z0-9_]*|ARGB32)\b(?!\s*[.(])"
        ),
        "Qgis.<Enum>.<Membro>",
    ),
    (
        re.compile(r"(?<![.\w])QgsTask\.[A-Z][A-Za-z0-9_]*\b(?!\s*[.(])"),
        "QgsTask.<Enum>.<Membro>",
    ),
    (
        re.compile(r"(?<![.\w])QgsWkbTypes\.(?!(?:Type|GeometryType)\b)[A-Z][A-Za-z0-9_]*\b"),
        "Qgis.GeometryType.<Tipo> ou Qgis.WkbType.<Tipo>",
    ),
    (
        re.compile(r"(?<![.\w])QMessageBox\.[A-Z][A-Za-z0-9_]*\b(?!\s*[.(])"),
        "QMessageBox.<Enum>.<Membro>",
    ),
    (
        re.compile(r"(?<![.\w])QToolButton\.[A-Z][A-Za-z0-9_]*\b(?!\s*[.(])"),
        "QToolButton.ToolButtonPopupMode.<Modo>",
    ),
    (
        re.compile(r"(?<![.\w])QPainter\.[A-Z][A-Za-z0-9_]*\b(?!\s*[.(])"),
        "QPainter.<Enum>.<Membro>",
    ),
    (
        re.compile(r"(?<![.\w])QFrame\.[A-Z][A-Za-z0-9_]*\b(?!\s*[.(])"),
        "QFrame.<Enum>.<Membro>",
    ),
    (
        re.compile(r"(?<![.\w])QNetworkReply\.(?!NetworkError\b)[A-Z][A-Za-z0-9_]*\b(?!\s*[.(])"),
        "QNetworkReply.NetworkError.<Erro>",
    ),
    (
        re.compile(r"(?<![.\w])QgsVectorFileWriter\.[A-Z][A-Za-z0-9_]*\b(?!\s*[.(])"),
        "QgsVectorFileWriter.<Enum>.<Membro>",
    ),
    (
        re.compile(r"(?<![.\w])QgsLayoutExporter\.[A-Z][A-Za-z0-9_]*\b(?!\s*[.(])"),
        "QgsLayoutExporter.ExportResult.<Resultado>",
    ),
    (
        re.compile(r"\bQImage\.Format_\w*"),
        "QImage.Format.Format_<...>",
    ),
    (
        re.compile(r"\bQgsVectorLayerDirector\.(?!Direction\b)Direction\w+\b"),
        "QgsVectorLayerDirector.Direction.Direction<...>",
    ),
)


def _source_files():
    """Retorna todos os arquivos .py de desire_lines/ recursivamente, ordenados."""
    return sorted(
        p for p in PLUGIN_DIR.rglob("*.py") if "__pycache__" not in p.parts
    )


def _mask_non_code(lines):
    """Mascara comentários e literais string preservando linhas e detecta pragmas.

    Returns:
        tuple[list[str], set[int]]: (linhas só com código, linhas 1-indexed isentas).
    """
    code_chars = [list(line) for line in lines]
    exempt_lines = set()
    processed_comments = set()
    text = "\n".join(lines) + ("\n" if lines else "")

    try:
        for tok in tokenize.generate_tokens(io.StringIO(text).readline):
            if tok.type == tokenize.COMMENT:
                lineno = tok.start[0]
                processed_comments.add(lineno)
                if _PRAGMA_RE.search(tok.string):
                    exempt_lines.add(lineno)
                row = code_chars[lineno - 1]
                for col in range(tok.start[1], min(tok.end[1], len(row))):
                    row[col] = " "
            elif tok.type == tokenize.STRING:
                sline, scol = tok.start
                eline, ecol = tok.end
                for ln in range(sline, eline + 1):
                    row = code_chars[ln - 1]
                    c0 = scol if ln == sline else 0
                    c1 = ecol if ln == eline else len(row)
                    for col in range(c0, min(c1, len(row))):
                        row[col] = " "
    except (tokenize.TokenError, IndentationError):
        # Fallback simples para trechos sintaticamente incompletos.
        for lineno, line in enumerate(lines, 1):
            if lineno in processed_comments:
                continue
            hash_pos = line.find("#")
            if hash_pos != -1:
                comment = line[hash_pos:]
                if _PRAGMA_RE.search(comment):
                    exempt_lines.add(lineno)
                row = code_chars[lineno - 1]
                for col in range(hash_pos, len(row)):
                    row[col] = " "

    return ["".join(row) for row in code_chars], exempt_lines


def _scan_lines(lines, filename="<mem>"):
    """Varre um iterável de linhas e retorna violações formatadas.

    Cada entrada tem o formato:
        ``arquivo:linha: achado (use forma) -> trecho``
    """
    line_list = list(lines)
    code_lines, exempt_lines = _mask_non_code(line_list)
    findings = []

    for lineno, (orig_line, code_line) in enumerate(zip(line_list, code_lines), 1):
        if lineno in exempt_lines:
            continue
        snippet = orig_line.strip()
        for pattern, suggestion in _LEGACY_PATTERNS:
            for match in pattern.finditer(code_line):
                findings.append(
                    f"{filename}:{lineno}: {match.group(0)} (use {suggestion}) -> {snippet}"
                )

    return findings


def _scan(files=None):
    """Varre arquivos Python (por padrão ``_source_files()``) contra APIs legadas."""
    if files is None:
        targets = _source_files()
    elif isinstance(files, (str, Path)):
        targets = [Path(files)]
    else:
        targets = [Path(p) for p in files]

    findings = []
    for py_path in targets:
        try:
            rel_name = py_path.relative_to(ROOT_DIR).as_posix()
        except ValueError:
            rel_name = str(py_path)
        content = py_path.read_text(encoding="utf-8")
        findings.extend(_scan_lines(content.splitlines(), filename=rel_name))
    return findings


class TestQt6Compat(unittest.TestCase):
    """Gate estático de compatibilidade Qt6 / QGIS 4 em desire_lines/."""

    def test_no_legacy_qt5_api(self):
        """Varre desire_lines/ e falha listando arquivo:linha: achado (use forma) -> trecho."""
        files = _source_files()
        self.assertTrue(files, f"Nenhum arquivo .py encontrado em {PLUGIN_DIR}")

        violations = _scan(files)
        if violations:
            self.fail(
                f"Encontrada(s) {len(violations)} API(s) legada(s) do Qt5/QGIS 3 em desire_lines/:\n"
                + "\n".join(violations)
                + "\n\nUse a forma qualificada (compatível com Qt5 e Qt6/QGIS 4). "
                "Em fallbacks estritamente necessários para QGIS 3.x antigo, "
                "marque a linha com '# qt6-compat: <justificativa>'."
            )

    def test_gate_flags_legacy_short_forms(self):
        """Cada família de padrão acusa ao menos uma forma curta legada."""
        legacy_cases = [
            "Qt.UserRole",
            "from PyQt5 import QtCore",
            "dlg.exec_()",
            "QVariant.String",
            "Qgis.Warning",
            "QgsTask.CanCancel",
            "QgsWkbTypes.LineGeometry",
            "QMessageBox.Yes",
            "QToolButton.MenuButtonPopup",
            "QPainter.Antialiasing",
            "QFrame.StyledPanel",
            "QNetworkReply.TimeoutError",
            "QgsVectorFileWriter.NoError",
            "QgsLayoutExporter.Success",
            "from PyQt6 import QtCore",
            "import PyQt4",
            "img = QImage.Format_ARGB32",
            "QgsVectorLayerDirector.DirectionBoth",
        ]
        for snippet in legacy_cases:
            with self.subTest(snippet=snippet):
                hits = _scan_lines([snippet], filename="exemplo.py")
                self.assertEqual(
                    len(hits),
                    1,
                    f"Esperava 1 achado para {snippet!r}, obtido: {hits}",
                )
                self.assertRegex(
                    hits[0],
                    r"^exemplo\.py:1: .+ \(use .+\) -> .+$",
                )

    def test_gate_allows_qualified_forms(self):
        """As formas qualificadas e usos legítimos correspondentes passam sem alerta."""
        allowed_cases = [
            "Qt.ItemDataRole.UserRole",
            "from qgis.PyQt import QtCore",
            "dlg.exec()",
            "QMetaType.Type.QString",
            "Qgis.MessageLevel.Warning",
            "QgsTask.Flag.CanCancel",
            "Qgis.GeometryType.Line",
            "QgsWkbTypes.displayString(t)",
            "QMessageBox.StandardButton.Yes",
            "QMessageBox.warning(...)",
            "QToolButton.ToolButtonPopupMode.MenuButtonPopup",
            "QPainter.RenderHint.Antialiasing",
            "QFrame.Shape.StyledPanel",
            "QNetworkReply.NetworkError.TimeoutError",
            "QgsVectorFileWriter.WriterError.NoError",
            "QgsLayoutExporter.ExportResult.Success",
            "from qgis.PyQt.QtCore import Qt",
            "getattr(QVariant, nome)",
            "if Qgis.QGIS_VERSION_INT < 31200: pass",
            "QgsVectorFileWriter.SaveVectorOptions()",
            "QgsWkbTypes.Type.LineString",
            "QgsWkbTypes.GeometryType.Line",
            "err: QNetworkReply.NetworkError",
            "QImage.Format.Format_ARGB32",
            "QgsVectorLayerDirector.Direction.DirectionBoth",
        ]
        for snippet in allowed_cases:
            with self.subTest(snippet=snippet):
                hits = _scan_lines([snippet], filename="exemplo.py")
                self.assertEqual(
                    hits,
                    [],
                    f"Não deveria acusar {snippet!r}, mas retornou: {hits}",
                )

    def test_pragma_requires_justification_and_is_single_line(self):
        """Pragma justificado isenta só a própria linha; vazio ou sem ':' não isenta."""
        # Pragma justificado isenta a linha
        self.assertEqual(
            _scan_lines(
                ["x = Qt.UserRole  # qt6-compat: fallback para PyQt5 antigo"],
                filename="p.py",
            ),
            [],
        )

        # '# qt6-compat:' vazio ou só espaços não isenta
        for bad_pragma in (
            "x = Qt.UserRole  # qt6-compat:",
            "x = Qt.UserRole  # qt6-compat:   ",
            "x = Qt.UserRole  # qt6-compat",
            "x = Qt.UserRole  # qt6-compat sem dois pontos",
        ):
            with self.subTest(line=bad_pragma):
                hits = _scan_lines([bad_pragma], filename="p.py")
                self.assertEqual(len(hits), 1, f"Pragma inválido não deve isentar: {bad_pragma!r}")

        # Isenção vale só para a própria linha, nunca para a linha seguinte
        hits_next = _scan_lines(
            [
                "# qt6-compat: justificativa na linha anterior",
                "x = Qt.UserRole",
            ],
            filename="p.py",
        )
        self.assertEqual(len(hits_next), 1)
        self.assertTrue(hits_next[0].startswith("p.py:2:"))

        hits_adjacent = _scan_lines(
            [
                "x = Qt.UserRole  # qt6-compat: justificativa linha 1",
                "y = Qgis.Warning",
            ],
            filename="p.py",
        )
        self.assertEqual(len(hits_adjacent), 1)
        self.assertTrue(hits_adjacent[0].startswith("p.py:2:"))

    def test_source_files_includes_traffic_paralelo(self):
        """Garante que a varredura recursiva inclui arquivos de traffic/_paralelo/."""
        rel_paths = [p.relative_to(ROOT_DIR).as_posix() for p in _source_files()]
        self.assertTrue(
            any("traffic/_paralelo/" in p for p in rel_paths),
            f"Nenhum arquivo de traffic/_paralelo/ encontrado em _source_files(): {rel_paths}",
        )


if __name__ == "__main__":
    unittest.main()
