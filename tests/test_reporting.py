import csv

import pytest
from openpyxl import load_workbook

import reporting
from data_processor import parse_report


def test_export(tmp_path, payload, period):
    s = parse_report(payload, "=Bad()", "profit-loss", *period)
    first = reporting.publish([s], tmp_path, *period, "excel")
    path = first / "Profit_and_Loss_2026-11-01_2026-11-30.xlsx"
    sheet = load_workbook(path).active
    assert sheet.freeze_panes == "A5"
    assert sheet["A1"].data_type == "s"
    assert sheet["A7"].alignment.indent == 3
    assert sheet["B7"].value == 18500.25
    assert sheet["B10"].value == -300
    assert sheet[f"B{sheet.max_row}"].font.bold
    second = reporting.publish([s], tmp_path, *period, "excel")
    assert second != first and path.exists()


@pytest.mark.parametrize("name", ["=TEST", "+CMD", " -99", "@x", "\tfoo", "\rhi"])
def test_csv_safe_strings(tmp_path, payload, period, name):
    s = parse_report(payload, name, "profit-loss", *period)
    folder = reporting.publish([s], tmp_path, *period, "csv")
    with (folder / "Profit_and_Loss_2026-11-01_2026-11-30.csv").open(
        encoding="utf-8-sig", newline=""
    ) as stream:
        rows = list(csv.DictReader(stream))
    assert rows[0]["Company"] == "'" + name
    assert rows[5]["Total"] == "-300.00"
    assert rows[2]["Depth"] == "2"


def test_failed_export(tmp_path, payload, period, monkeypatch, cash_flow):
    statements = [
        parse_report(payload, "Demo", "profit-loss", *period),
        parse_report(cash_flow, "Demo", "cash-flow", *period),
    ]
    original = reporting.write_csv

    def fail_second(s, path):
        if s.title == "Cash Flow":
            raise OSError
        original(s, path)

    monkeypatch.setattr(reporting, "write_csv", fail_second)
    with pytest.raises(OSError):
        reporting.publish(statements, tmp_path, *period, "csv")
    assert list(tmp_path.iterdir()) == []


def test_demo_statements_reconcile():
    from demo import examples

    statements, _ = examples()
    income, balance, cash = [
        {row.label: row.amount for row in statement.rows} for statement in statements
    ]
    assert income["Net Income"] == balance["Net income"] == cash["Net income"]
    assert balance["Total Assets"] == balance["Total Liabilities and Equity"]
    assert cash["Cash at beginning of period"] + cash["Net Change in Cash"] == balance["Checking"]
    assert cash["Cash at End of Period"] == balance["Checking"]
