#!/usr/bin/env python3
"""Gera docs/changelog.md, docs/changelog.en.md e CHANGELOG.md a partir do campo multilinha changelog= em desire_lines/metadata.txt."""

import argparse
from pathlib import Path
import re
import sys


def parse_metadata_changelog(metadata_path: Path) -> list[tuple[str, list[str]]]:
    """Lê o arquivo metadata.txt e extrai as seções do changelog por versão.

    Retorna uma lista de tuplas: (versao, linhas_de_texto)
    """
    content = metadata_path.read_text(encoding="utf-8")

    lines = content.splitlines()
    in_changelog = False
    changelog_lines = []

    for line in lines:
        if not in_changelog:
            if line.strip().startswith("changelog="):
                in_changelog = True
                val = line.split("changelog=", 1)[1].strip()
                if val:
                    changelog_lines.append(val)
        else:
            if line and not line.startswith(" ") and not line.startswith("\t") and ("=" in line or line.startswith("#")):
                break
            changelog_lines.append(line)

    version_regex = re.compile(r"^\s*(\d+\.\d+\.\d+(?:-[a-zA-Z0-9.]+)?)\s*$")

    entries: list[tuple[str, list[str]]] = []
    current_version = None
    current_lines = []

    for line in changelog_lines:
        stripped = line.strip()
        if not stripped:
            continue

        m = version_regex.match(line)
        if m:
            if current_version is not None:
                entries.append((current_version, current_lines))
            current_version = m.group(1)
            current_lines = []
        else:
            if current_version is not None:
                current_lines.append(stripped.replace("%%", "%"))

    if current_version is not None:
        entries.append((current_version, current_lines))

    return entries


# Notas de versão em PT-BR para o site. O changelog de desire_lines/metadata.txt
# é em inglês (páginas do plugins.qgis.org); a página do site é em português.
# Versões sem entrada aqui mantêm o texto inglês do metadata.txt, como antes.
PTBR_NOTES: dict[str, list[str]] = {
    "0.6.1": [
        "- Correção: a alocação em rodovias (*Highway Assignment*) não cria mais links inexistentes na rede quando a camada está em CRS geográfico (ex.: GisBR EPSG:4674, EPSG:4326) — a malha agora é reprojetada para um CRS métrico antes do *snapping*, cálculo de comprimentos e conectores.",
        "- Correção: conectores de zona não podem mais ser encadeados como atalho entre dois nós da rede.",
        "- Teste de regressão na rede de referência de Sioux Falls.",
    ],
}


def build_changelog_markdown(
    entries: list[tuple[str, list[str]]], lang: str = "pt"
) -> str:
    """Gera o texto em Markdown a partir dos blocos de versão.

    lang="pt" usa PTBR_NOTES quando existir; lang="en" e lang="root" mantêm o texto inglês do metadata.txt.
    """
    if lang == "root":
        md_lines = [
            "# Changelog",
            "",
            "All notable changes to the Desire Lines QGIS plugin are listed here, newest first.",
            "Versão em português: [site da documentação](https://desirelines.dcamargo.com.br/changelog/).",
            "",
            "<!-- WARNING: This file is generated automatically by scripts/build_changelog_page.py from desire_lines/metadata.txt. DO NOT EDIT DIRECTLY. -->",
            "",
        ]
    elif lang == "en":
        md_lines = [
            "# Changelog",
            "",
            "<!-- WARNING: This page is generated automatically by scripts/build_changelog_page.py from desire_lines/metadata.txt. DO NOT EDIT DIRECTLY. -->",
            "",
        ]
    else:
        md_lines = [
            "# Histórico de versões",
            "",
            "<!-- ATENÇÃO: Esta página é gerada automaticamente por scripts/build_changelog_page.py a partir de desire_lines/metadata.txt. NÃO EDITE DIRETAMENTE. -->",
            "",
        ]

    use_en_body = lang in ("en", "root")
    for version, lines in entries:
        md_lines.append(f"## {version}")
        md_lines.append("")
        for line in (lines if use_en_body else PTBR_NOTES.get(version, lines)):
            md_lines.append(line)
        md_lines.append("")

    return "\n".join(md_lines)


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Gera docs/changelog.md, docs/changelog.en.md e CHANGELOG.md a partir de metadata.txt"
    )
    parser.add_argument(
        "-o", "--origem",
        type=Path,
        default=Path(__file__).resolve().parent.parent / "desire_lines" / "metadata.txt",
        help="Caminho para desire_lines/metadata.txt"
    )
    parser.add_argument(
        "-d", "--destino",
        type=Path,
        default=Path(__file__).resolve().parent.parent / "docs" / "changelog.md",
        help="Caminho de saída do changelog.md"
    )
    parser.add_argument(
        "-r", "--raiz",
        type=Path,
        default=Path(__file__).resolve().parent.parent / "CHANGELOG.md",
        help="Caminho de saída do CHANGELOG.md na raiz"
    )

    args = parser.parse_args()

    if not args.origem.exists():
        print(f"Erro: Arquivo de origem não encontrado: {args.origem}", file=sys.stderr)
        sys.exit(1)

    entries = parse_metadata_changelog(args.origem)
    if not entries:
        print("Aviso: Nenhum bloco de changelog encontrado no metadata.txt", file=sys.stderr)

    md_content = build_changelog_markdown(entries)

    args.destino.parent.mkdir(parents=True, exist_ok=True)
    args.destino.write_text(md_content, encoding="utf-8")
    print(f"Changelog gerado com sucesso em: {args.destino}")

    destino_en = args.destino.with_suffix(".en.md")
    destino_en.write_text(build_changelog_markdown(entries, "en"), encoding="utf-8")
    print(f"Changelog (EN) gerado com sucesso em: {destino_en}")

    args.raiz.parent.mkdir(parents=True, exist_ok=True)
    args.raiz.write_text(build_changelog_markdown(entries, "root"), encoding="utf-8")
    print(f"Changelog (raiz) gerado com sucesso em: {args.raiz}")


if __name__ == "__main__":
    main()
