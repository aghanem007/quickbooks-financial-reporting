"""Generate the three README examples locally without a QuickBooks connection."""

import json
from pathlib import Path

from data_processor import parse_report
from reporting import publish


def line(label, amount=""):
    return {"ColData": [{"value": label}, {"value": amount}]}


def total(label, amount):
    return {"type": "Section", "Summary": line(label, amount)}


def section(title, entries, subtotal):
    return {
        "type": "Section",
        "Header": line(title),
        "Rows": {"Row": [{"type": "Data", **line(*entry)} for entry in entries]},
        "Summary": line(f"Total {title}", subtotal),
    }


def examples():
    sample = json.loads(Path(__file__).with_name("docs").joinpath("sample.json").read_text())
    header = sample["Header"]
    period = header["StartPeriod"], header["EndPeriod"]
    balance = [
        section(
            "Assets",
            [
                ("Checking", "12500.00"),
                ("Accounts receivable", "4500.00"),
                ("Equipment", "8000.00"),
                ("Accumulated depreciation", "-1000.00"),
            ],
            "24000.00",
        ),
        section(
            "Liabilities",
            [
                ("Accounts payable", "2750.00"),
                ("Equipment loan", "5000.00"),
            ],
            "7750.00",
        ),
        section(
            "Equity",
            [
                ("Owner capital", "10000.00"),
                ("Net income", "6250.00"),
            ],
            "16250.00",
        ),
        total("Total Liabilities and Equity", "24000.00"),
    ]
    cash = [
        section(
            "Operating Activities",
            [
                ("Net income", "6250.00"),
                ("Depreciation", "250.00"),
                ("Accounts receivable", "-1500.00"),
                ("Accounts payable", "500.00"),
            ],
            "5500.00",
        ),
        section("Investing Activities", [("Equipment purchases", "-2000.00")], "-2000.00"),
        section("Financing Activities", [("Loan repayment", "-1000.00")], "-1000.00"),
        total("Net Change in Cash", "2500.00"),
        {"type": "Data", **line("Cash at beginning of period", "10000.00")},
        total("Cash at End of Period", "12500.00"),
    ]
    reports = []
    for key, name, rows in [
        ("profit-loss", "ProfitAndLoss", sample["Rows"]["Row"]),
        ("balance-sheet", "BalanceSheet", balance),
        ("cash-flow", "CashFlow", cash),
    ]:
        payload = {**sample, "Header": {**header, "ReportName": name}, "Rows": {"Row": rows}}
        reports.append(parse_report(payload, "Northwind Studio (sample)", key, *period))
    return reports, period


if __name__ == "__main__":
    statements, dates = examples()
    for output in ("excel", "csv"):
        print(publish(statements, Path("reports/demo") / output, *dates, output))
