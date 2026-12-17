from decimal import Decimal

import pytest

from data_processor import ReportError, parse_report


def test_native_order_and_amounts(payload, period):
    result = parse_report(payload, "Demo", "profit-loss", *period, "accrual")
    assert [(r.label, r.depth) for r in result.rows[:5]] == [
        ("Income", 0),
        ("Services", 1),
        ("Consulting", 2),
        ("Support", 2),
        ("Total Services", 1),
    ]
    assert result.rows[5].amount == Decimal("-300.00")
    assert result.rows[-1].amount == Decimal("6250.00")
    assert result.rows[-1].kind == "total"
    assert result.rows[0].amount is None


@pytest.mark.parametrize("raw", ["NaN", "Infinity", "unknown"])
def test_bad_money(payload, period, raw):
    payload["Rows"]["Row"][-1]["Summary"]["ColData"][1]["value"] = raw
    with pytest.raises(ReportError):
        parse_report(payload, "Test", "profit-loss", *period)


def test_empty(payload, period):
    payload["Header"]["Option"][0]["Value"] = "true"
    del payload["Rows"]
    assert parse_report(payload, "Demo", "profit-loss", *period).rows[0].kind == "notice"


@pytest.mark.parametrize(
    "change", ["period", "method", "extra column", "missing cell", "empty", "unknown"]
)
def test_invalid_response(payload, period, change):
    if change == "period":
        payload["Header"]["EndPeriod"] = "2020-01-01"
    if change == "method":
        payload["Header"]["ReportBasis"] = "Cash"
    if change == "extra column":
        payload["Columns"]["Column"].append({})
    if change == "missing cell":
        payload["Rows"]["Row"][0]["Header"]["ColData"].pop()
    if change == "empty":
        payload["Rows"]["Row"] = []
    if change == "unknown":
        payload["Rows"]["Row"] = [{"type": "Other"}]
    with pytest.raises(ReportError):
        parse_report(payload, "Demo", "profit-loss", *period, "accrual")


def test_snapshot(balance, period):
    payload = balance
    payload["Header"]["StartPeriod"] = "2020-01-01"
    assert parse_report(payload, "Demo", "balance-sheet", *period).period == "As of 2026-11-30"


def test_cash_flow(cash_flow, period):
    s = parse_report(cash_flow, "Demo", "cash-flow", *period)
    opening, change, closing = (r.amount for r in s.rows)
    assert opening + change == closing == Decimal(12000)


def test_wrong_report(payload, period):
    with pytest.raises(ReportError):
        parse_report(payload, "Demo", "balance-sheet", *period)


def test_balanced(balance, period):
    s = parse_report(balance, "Demo", "balance-sheet", *period)
    assets, liabilities, equity, total = (r.amount for r in s.rows)
    assert assets == liabilities + equity == total == Decimal(12000)
