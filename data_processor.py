"""Normalize the single-total-column QBO report layout without recomputing totals."""

from dataclasses import dataclass
from decimal import Decimal, InvalidOperation

from qb_client import ReportError

REPORTS = {
    "profit-loss": ("ProfitAndLoss", "Profit and Loss"),
    "balance-sheet": ("BalanceSheet", "Balance Sheet"),
    "cash-flow": ("CashFlow", "Cash Flow"),
}


@dataclass(frozen=True)
class Row:
    kind: str
    depth: int
    label: str
    amount: Decimal | None


@dataclass(frozen=True)
class Statement:
    title: str
    company: str
    period: str
    basis: str
    currency: str
    columns: tuple[str, str]
    rows: list[Row]


def _entry(node, kind, depth):
    cells = node["ColData"]
    if len(cells) != 2:
        raise ReportError("Unexpected number of QuickBooks cells.")
    label = cells[0]["value"]
    raw = cells[1]["value"]
    amount = None
    if raw not in ("", None):
        try:
            amount = Decimal(str(raw))
        except InvalidOperation:
            raise ReportError("Invalid monetary value.") from None
        if not amount.is_finite():
            raise ReportError("Nonfinite monetary value.")
    return Row(kind, depth, label, amount)


def _walk(nodes, depth=0):
    for node in nodes:
        if node.get("type") == "Data" or "ColData" in node:
            yield _entry(node, "detail", depth)
        elif node.get("type") == "Section" or any(k in node for k in ("Header", "Rows", "Summary")):
            if node.get("Header"):
                yield _entry(node["Header"], "section", depth)
            yield from _walk(
                node.get("Rows", {}).get("Row", []), depth + int(bool(node.get("Header")))
            )
            if node.get("Summary"):
                yield _entry(node["Summary"], "total", depth)
        else:
            raise ReportError("Unknown QuickBooks row type.")


def parse_report(payload, company, report, start, end, basis=None):
    name, title = REPORTS[report]
    header = payload["Header"]
    expected = {"CashFlow", "StatementOfCashFlows"} if name == "CashFlow" else {name}
    if header["ReportName"] not in expected:
        raise ReportError("QuickBooks returned a different report.")
    snapshot = name == "BalanceSheet"
    if header["EndPeriod"] != end or (not snapshot and header["StartPeriod"] != start):
        raise ReportError("QuickBooks returned a different reporting period.")
    method = header.get("ReportBasis", "")
    if basis and name != "CashFlow" and method.lower() != basis:
        raise ReportError("Requested accounting basis was not confirmed.")
    empty = any(
        o["Name"] == "NoReportData" and str(o["Value"]).lower() == "true"
        for o in header.get("Option", [])
    )
    columns = payload.get("Columns", {}).get("Column", [])
    if empty:
        labels = ("Account", "Total")
        rows = [Row("notice", 0, "No data for this period", None)]
    else:
        if len(columns) != 2 or columns[1]["ColType"] != "Money":
            raise ReportError("Expected one QuickBooks money column.")
        labels = (columns[0].get("ColTitle") or "Account", columns[1].get("ColTitle") or "Total")
        rows = list(_walk(payload["Rows"]["Row"]))
        if not rows:
            raise ReportError("Missing report rows without a no-data flag.")
    period = f"As of {end}" if snapshot else f"{start} to {end}"
    return Statement(title, company, period, method, header.get("Currency", ""), labels, rows)
