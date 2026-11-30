"""Create an Excel progress workbook using only Python's standard library."""

from __future__ import annotations

import argparse
import csv
import json
import re
import zipfile
from collections import defaultdict
from datetime import date
from pathlib import Path
from xml.sax.saxutils import escape


MAIN_NS = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
REL_NS = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
PACKAGE_REL_NS = "http://schemas.openxmlformats.org/package/2006/relationships"
CONTENT_NS = "http://schemas.openxmlformats.org/package/2006/content-types"


def column_name(number: int) -> str:
    result = ""
    while number:
        number, remainder = divmod(number - 1, 26)
        result = chr(65 + remainder) + result
    return result


def cell_xml(reference: str, value: object, style: int = 2) -> str:
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return f'<c r="{reference}" s="{style}"><v>{value}</v></c>'
    text = str(value if value is not None else "").replace(r"\n", "\n")
    return (
        f'<c r="{reference}" s="{style}" t="inlineStr">'
        f'<is><t xml:space="preserve">{escape(text)}</t></is></c>'
    )


def worksheet_xml(rows: list[list[object]], widths: list[int], auto_filter: bool = False) -> str:
    max_cols = max((len(row) for row in rows), default=1)
    end_cell = f"{column_name(max_cols)}{max(1, len(rows))}"
    cols_xml = "".join(
        f'<col min="{index}" max="{index}" width="{width}" customWidth="1"/>'
        for index, width in enumerate(widths, 1)
    )
    row_xml = []
    for row_index, row in enumerate(rows, 1):
        cells = "".join(
            cell_xml(f"{column_name(col_index)}{row_index}", value, 1 if row_index == 1 else 2)
            for col_index, value in enumerate(row, 1)
        )
        row_xml.append(f'<row r="{row_index}">{cells}</row>')
    filter_xml = f'<autoFilter ref="A1:{end_cell}"/>' if auto_filter and len(rows) > 1 else ""
    return (
        f'<worksheet xmlns="{MAIN_NS}">'
        f'<dimension ref="A1:{end_cell}"/>'
        '<sheetViews><sheetView showGridLines="1" workbookViewId="0">'
        '<pane ySplit="1" topLeftCell="A2" activePane="bottomLeft" state="frozen"/>'
        '<selection pane="bottomLeft" activeCell="A2" sqref="A2"/>'
        '</sheetView></sheetViews>'
        '<sheetFormatPr defaultRowHeight="18"/>'
        f'<cols>{cols_xml}</cols>'
        f'<sheetData>{"".join(row_xml)}</sheetData>'
        f'{filter_xml}'
        '<pageMargins left="0.3" right="0.3" top="0.5" bottom="0.5" header="0.2" footer="0.2"/>'
        '</worksheet>'
    )


def styles_xml() -> str:
    return f'''<styleSheet xmlns="{MAIN_NS}">
<fonts count="2"><font><sz val="11"/><color theme="1"/><name val="Calibri"/><family val="2"/></font><font><b/><sz val="11"/><color rgb="FFFFFFFF"/><name val="Calibri"/><family val="2"/></font></fonts>
<fills count="3"><fill><patternFill patternType="none"/></fill><fill><patternFill patternType="gray125"/></fill><fill><patternFill patternType="solid"><fgColor rgb="FF1F4E78"/><bgColor indexed="64"/></patternFill></fill></fills>
<borders count="1"><border><left/><right/><top/><bottom/><diagonal/></border></borders>
<cellStyleXfs count="1"><xf numFmtId="0" fontId="0" fillId="0" borderId="0"/></cellStyleXfs>
<cellXfs count="3"><xf numFmtId="0" fontId="0" fillId="0" borderId="0" xfId="0" applyAlignment="1"><alignment vertical="top" wrapText="1"/></xf><xf numFmtId="0" fontId="1" fillId="2" borderId="0" xfId="0" applyFont="1" applyFill="1" applyAlignment="1"><alignment vertical="center" wrapText="1"/></xf><xf numFmtId="0" fontId="0" fillId="0" borderId="0" xfId="0" applyAlignment="1"><alignment vertical="top" wrapText="1"/></xf></cellXfs>
<cellStyles count="1"><cellStyle name="Normal" xfId="0" builtinId="0"/></cellStyles>
</styleSheet>'''


def workbook_xml(sheet_names: list[str]) -> str:
    sheets = "".join(
        f'<sheet name="{escape(name)}" sheetId="{index}" r:id="rId{index}"/>'
        for index, name in enumerate(sheet_names, 1)
    )
    return (
        f'<workbook xmlns="{MAIN_NS}" xmlns:r="{REL_NS}">'
        '<bookViews><workbookView xWindow="0" yWindow="0" windowWidth="24000" windowHeight="12000"/></bookViews>'
        f'<sheets>{sheets}</sheets><calcPr calcId="191029"/></workbook>'
    )


def main() -> None:
    root = Path(__file__).resolve().parents[1]
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--csv",
        type=Path,
        default=root / "games" / "splatoon-2" / "pt-BR" / "strings.csv",
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=root / "docs" / "progresso-traducao-splatoon-2.xlsx",
    )
    args = parser.parse_args()
    with args.csv.open(encoding="utf-8-sig", newline="") as stream:
        strings = list(csv.DictReader(stream))

    translated = [row for row in strings if row["translation"]]
    pending = [row for row in strings if not row["translation"]]
    by_file: dict[str, list[dict[str, str]]] = defaultdict(list)
    by_archive: dict[str, list[dict[str, str]]] = defaultdict(list)
    for row in strings:
        archive, file_part = row["id"].split("/", 1)
        file_name = file_part.split("#", 1)[0]
        by_file[f"{archive}/{file_name}"].append(row)
        by_archive[archive].append(row)

    summary = [
        ["Progresso da tradução — Splatoon 2 PT-BR", ""],
        ["Gerada em", date.today().isoformat()],
        ["Versão do jogo", "5.5.2"],
        ["Idioma de origem", "Inglês dos EUA (USen)"],
        ["Idioma-alvo", "Português do Brasil"],
        ["Entradas catalogadas", len(strings)],
        ["Traduzidas", len(translated)],
        ["Pendentes", len(pending)],
        ["Progresso", f"{len(translated) / max(1, len(strings)):.2%}"],
        ["Observação", "O teste atual é parcial; entradas pendentes permanecem em inglês."],
        ["", ""],
        ["Arquivo de origem", "Arquivos MSBT", "Total", "Traduzidas", "Pendentes", "Progresso"],
    ]
    for archive in sorted(by_archive):
        rows = by_archive[archive]
        done = sum(bool(row["translation"]) for row in rows)
        files = len({row["id"].split("/")[1].split("#")[0] for row in rows})
        summary.append(
            [archive + ".szs", files, len(rows), done, len(rows) - done, f"{done / len(rows):.2%}"]
        )

    file_rows: list[list[object]] = [["Arquivo MSBT", "Pacote", "Total", "Traduzidas", "Pendentes", "Progresso"]]
    for file_name in sorted(by_file):
        rows = by_file[file_name]
        done = sum(bool(row["translation"]) for row in rows)
        archive = file_name.split("/", 1)[0]
        file_rows.append(
            [file_name.split("/", 1)[1], archive + ".szs", len(rows), done, len(rows) - done, f"{done / len(rows):.2%}"]
        )

    translated_rows: list[list[object]] = [["ID", "Texto original (EN)", "Tradução PT-BR", "Contexto", "Status", "Notas"]]
    for row in translated:
        translated_rows.append([row["id"], row["source"], row["translation"], row["context"], row["status"], row["notes"]])

    pending_rows: list[list[object]] = [["ID", "Texto original (EN)", "Contexto", "Status", "Notas"]]
    for row in pending:
        pending_rows.append([row["id"], row["source"], row["context"], row["status"], row["notes"]])

    batches_rows: list[list[object]] = [["Lote", "Entradas no arquivo", "Tipo", "Observação"]]
    batch_dir = root / "games" / "splatoon-2" / "pt-BR" / "batches"
    for batch_file in sorted(batch_dir.glob("*.json")):
        batch = json.loads(batch_file.read_text(encoding="utf-8"))
        name = batch_file.stem
        revision = bool(re.search(r"revision|shorter|compact|fit", name, re.IGNORECASE))
        batches_rows.append(
            [
                name,
                len(batch),
                "Revisão de layout" if revision else "Lote de tradução",
                "Pode atualizar IDs já traduzidos; não somar diretamente ao progresso líquido.",
            ]
        )

    sheets = [
        ("Resumo", summary, [34, 34], False),
        ("Por arquivo", file_rows, [38, 28, 12, 14, 12, 12], True),
        ("Traduzido", translated_rows, [68, 58, 58, 45, 16, 30], True),
        ("Pendente", pending_rows, [68, 58, 45, 16, 30], True),
        ("Lotes", batches_rows, [42, 18, 24, 64], True),
    ]

    args.output.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(args.output, "w", compression=zipfile.ZIP_DEFLATED) as workbook:
        workbook.writestr(
            "[Content_Types].xml",
            f'<Types xmlns="{CONTENT_NS}"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Default Extension="xml" ContentType="application/xml"/><Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/><Override PartName="/xl/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.styles+xml"/>'
            + "".join(
                f'<Override PartName="/xl/worksheets/sheet{index}.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>'
                for index in range(1, len(sheets) + 1)
            )
            + "</Types>",
        )
        workbook.writestr(
            "_rels/.rels",
            f'<Relationships xmlns="{PACKAGE_REL_NS}"><Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="xl/workbook.xml"/></Relationships>',
        )
        workbook.writestr("xl/workbook.xml", workbook_xml([sheet[0] for sheet in sheets]))
        workbook.writestr(
            "xl/_rels/workbook.xml.rels",
            f'<Relationships xmlns="{PACKAGE_REL_NS}">'
            + "".join(
                f'<Relationship Id="rId{index}" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="worksheets/sheet{index}.xml"/>'
                for index in range(1, len(sheets) + 1)
            )
            + f'<Relationship Id="rId{len(sheets) + 1}" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/styles" Target="styles.xml"/>'
            + "</Relationships>",
        )
        workbook.writestr("xl/styles.xml", styles_xml())
        for index, (_name, rows, widths, auto_filter) in enumerate(sheets, 1):
            workbook.writestr(
                f"xl/worksheets/sheet{index}.xml",
                worksheet_xml(rows, widths, auto_filter),
            )
    print(f"Created {args.output} ({len(translated)} translated / {len(pending)} pending)")


if __name__ == "__main__":
    main()
