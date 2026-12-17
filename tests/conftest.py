import json
from copy import deepcopy
from pathlib import Path

import pytest


@pytest.fixture
def payload():
    return json.loads(
        (Path(__file__).parents[1] / "docs/sample.json").read_text(encoding="utf-8-sig")
    )


@pytest.fixture
def period():
    return ("2026-11-01", "2026-11-30")


def statement_fixture(payload, name, lines):
    payload = deepcopy(payload)
    payload["Header"]["ReportName"] = name
    payload["Rows"]["Row"] = [
        {"type": "Section", "Summary": {"ColData": [{"value": label}, {"value": amount}]}}
        for label, amount in lines
    ]
    return payload


@pytest.fixture
def balance(payload):
    return statement_fixture(
        payload,
        "BalanceSheet",
        [
            ("Total Assets", "12000.00"),
            ("Total Liabilities", "1000.00"),
            ("Total Equity", "11000.00"),
            ("Total Liabilities and Equity", "12000.00"),
        ],
    )


@pytest.fixture
def cash_flow(payload):
    payload = deepcopy(payload)
    del payload["Header"]["ReportBasis"]
    return statement_fixture(
        payload,
        "CashFlow",
        [
            ("Cash at beginning", "15000.00"),
            ("Net change in cash", "-3000.00"),
            ("Cash at end", "12000.00"),
        ],
    )
