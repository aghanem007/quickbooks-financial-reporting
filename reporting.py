"""Render native report rows and publish complete runs in separate folders."""

import csv
from pathlib import Path
from tempfile import TemporaryDirectory

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill

from qb_client import ReportError


def _safe(value):
    if value.lstrip().startswith(("=", "+", "-", "@", "＝", "＋", "－", "＠")) or value.startswith(
        ("\t", "\r", "\n")
    ):
        return "'" + value
    return value


def write_csv(statement, path):
    with path.open("w", encoding="utf-8-sig", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow(
            [
                "Company",
                "Report",
                "Period",
                "Basis",
                "Currency",
                "Type",
                "Depth",
                *map(_safe, statement.columns),
            ]
        )
        meta = list(
            map(
                _safe,
                [
                    statement.company,
                    statement.title,
                    statement.period,
                    statement.basis,
                    statement.currency,
                ],
            )
        )
        for row in statement.rows:
            writer.writerow([*meta, row.kind, row.depth, _safe(row.label), row.amount])


def _text(cell, value):
    cell.value = value
    cell.data_type = "s"


def write_excel(statement, path):
    book = Workbook()
    sheet = book.active
    sheet.title = statement.title
    sheet.sheet_view.showGridLines = False
    sheet.freeze_panes = "A5"
    sheet.column_dimensions["A"].width = min(
        100, max(50, max(len(r.label) + 3 * r.depth + 5 for r in statement.rows))
    )
    sheet.column_dimensions["B"].width = 24
    navy, teal = "14334C", "006E68"
    info = "   |   ".join(filter(None, [statement.period, statement.basis, statement.currency]))
    for index, (value, size, bg) in enumerate(
        [(statement.company, 12, navy), (statement.title, 20, navy), (info, 11, teal)], 1
    ):
        sheet.merge_cells(start_row=index, start_column=1, end_row=index, end_column=2)
        cell = sheet.cell(index, 1)
        _text(cell, value)
        cell.font = Font(name="Calibri", bold=index == 2, size=size, color="FFFFFF")
        cell.fill = PatternFill("solid", fgColor=bg)
        cell.alignment = Alignment(vertical="center", indent=1, shrink_to_fit=True)
        sheet.row_dimensions[index].height = size + 14
    for i, label in enumerate(statement.columns, 1):
        cell = sheet.cell(4, i)
        _text(cell, label)
        cell.font = Font(bold=True, color=navy)
        cell.fill = PatternFill("solid", fgColor="DCE7EE")
        cell.alignment = Alignment(horizontal="left" if i == 1 else "right", indent=1)
    sheet.row_dimensions[4].height = 20
    for index, row in enumerate(statement.rows, 5):
        left, right = sheet.cell(index, 1), sheet.cell(index, 2)
        _text(left, row.label)
        right.value = row.amount
        right.number_format = '#,##0.00;[Red](#,##0.00);"-"'
        left.alignment = Alignment(indent=row.depth + 1, vertical="center", shrink_to_fit=True)
        right.alignment = Alignment(
            horizontal="right", vertical="center", indent=1, shrink_to_fit=True
        )
        total = row.kind == "total"
        for cell in (left, right):
            cell.font = Font(
                name="Calibri", size=11, bold=row.kind != "detail", color=teal if total else navy
            )
            if row.kind in ("section", "total"):
                cell.fill = PatternFill("solid", fgColor="D6F1EB" if total else "ECF2F6")
        sheet.row_dimensions[index].height = 23 if total else 20
    sheet.print_title_rows = "1:4"
    sheet.sheet_properties.pageSetUpPr.fitToPage = True
    sheet.page_setup.fitToWidth = 1
    sheet.page_setup.fitToHeight = 0
    book.save(path)


def publish(statements, root, start, end, fmt):
    root = Path(root)
    root.mkdir(parents=True, exist_ok=True)
    period = f"{start}_{end}"
    writer, ext = (write_excel, "xlsx") if fmt == "excel" else (write_csv, "csv")
    with TemporaryDirectory(dir=root) as tmp:
        for statement in statements:
            dates = end if statement.title == "Balance Sheet" else period
            writer(statement, Path(tmp) / f"{statement.title.replace(' ', '_')}_{dates}.{ext}")
        for n in range(1, 10001):
            target = root / (period if n == 1 else f"{period}_{n}")
            if target.exists():
                continue
            try:
                Path(tmp).rename(target)
            except OSError:
                if target.exists():
                    continue
                raise
            return target
        raise ReportError("Too many exports for this period.")
