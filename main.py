import argparse
import logging
from datetime import date, datetime, timedelta
from pathlib import Path

from dotenv import load_dotenv
from keyring.errors import KeyringError
from requests import RequestException

from data_processor import REPORTS, parse_report
from qb_client import QBClient, ReportError
from reporting import publish

LOG = logging.getLogger(__name__)
PERIODS = ("monthly", "quarterly", "yearly")


def resolve_period(period):
    today = datetime.now().date()
    if period == "yearly":
        return today.replace(month=1, day=1).isoformat(), today.isoformat()
    months = 3 if period == "quarterly" else 1
    end = today.replace(day=1, month=today.month - (today.month - 1) % months) - timedelta(days=1)
    return end.replace(day=1, month=end.month - months + 1).isoformat(), end.isoformat()


def dates(start, end):
    try:
        if (
            date.fromisoformat(start).isoformat() != start
            or date.fromisoformat(end).isoformat() != end
            or start > end
        ):
            raise ValueError
    except ValueError:
        raise ReportError("Use YYYY-MM-DD with start date on or before end date.") from None
    return start, end


def interactive():
    while True:
        choice = input(
            "1 Previous month | 2 Previous quarter | 3 Year to date | 4 Custom | 5 Exit\nChoice: "
        ).strip()
        if choice in ("1", "2", "3"):
            return resolve_period(PERIODS[int(choice) - 1])
        if choice == "4":
            try:
                return dates(
                    input("Start (YYYY-MM-DD): ").strip(), input("End (YYYY-MM-DD): ").strip()
                )
            except ReportError as exc:
                LOG.error("%s", exc)
        if choice == "5":
            return None


def parse_args(argv):
    parser = argparse.ArgumentParser(
        description="Export native QuickBooks Online financial statements"
    )
    parser.add_argument("--period", choices=PERIODS)
    parser.add_argument("--start-date")
    parser.add_argument("--end-date")
    parser.add_argument("--report", choices=["all", *REPORTS], default="all")
    parser.add_argument("--basis", choices=["cash", "accrual"], help="P&L and balance sheet only")
    parser.add_argument("--format", choices=["excel", "csv"], default="excel")
    parser.add_argument("--output-dir", type=Path, default=Path("reports"))
    args = parser.parse_args(argv)
    if args.basis and args.report == "cash-flow":
        parser.error("Cash flow uses the QuickBooks reporting basis.")
    if (args.start_date is not None or args.end_date is not None) and (
        args.period or not (args.start_date and args.end_date)
    ):
        parser.error("Supply both dates together without --period.")
    return args


def main(argv=None):
    args = parse_args(argv)
    try:
        if args.period:
            period = resolve_period(args.period)
        elif args.start_date:
            period = dates(args.start_date, args.end_date)
        else:
            period = interactive()
        if not period:
            return 0
        load_dotenv(Path.cwd() / ".env", encoding="utf-8-sig", interpolate=False)
        client = QBClient()
        company = client.company()
        reports = REPORTS if args.report == "all" else [args.report]
        statements = []
        for report in reports:
            LOG.info("Fetching %s", report)
            payload = client.report(REPORTS[report][0], *period, args.basis)
            statements.append(parse_report(payload, company, report, *period, args.basis))
        target = publish(statements, args.output_dir, *period, args.format)
        LOG.info("Exported %d statement(s) to %s", len(statements), target)
        return 0
    except ReportError as exc:
        LOG.error("%s", exc)
    except KeyringError:
        LOG.error("Check access to your OS credential store.")
    except RequestException:
        LOG.error("QuickBooks connection or response failed.")
    except (OSError, EOFError):
        LOG.error("Check input, credential lock and output directory access.")
    except (ValueError, KeyError, TypeError, AttributeError):
        LOG.error("Invalid response or stored credentials.")
    return 1


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s %(message)s")
    raise SystemExit(main())
