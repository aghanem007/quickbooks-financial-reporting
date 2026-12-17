# QuickBooks Financial Reporting

[![Tests](https://github.com/aghanem007/quickbooks-financial-reporting/actions/workflows/test.yml/badge.svg?branch=feature%2Freporting-v2)](https://github.com/aghanem007/quickbooks-financial-reporting/actions/workflows/test.yml)
![Python 3.10 through 3.14](https://img.shields.io/badge/Python-3.10%E2%80%933.14-14334C)
![Excel and CSV](https://img.shields.io/badge/Export-Excel%20%7C%20CSV-006E68)
[![MIT license](https://img.shields.io/badge/License-MIT-526678)](LICENSE)

Export **Profit and Loss**, **Balance Sheet**, and **Cash Flow** from QuickBooks Online to Excel or CSV. Run one command for the previous month, schedule a quarterly export, or pick a custom date range from the menu.

[Try the demo](#try-the-demo) · [Connect QuickBooks](#connect-quickbooks) · [CLI examples](#cli-examples) · [Upgrading from 1.x](#upgrading-from-1x)

## Sample reports

These Excel previews show a fictional company in November 2026. Select any image to see the full-size report.

<table>
<tr>
<td width="50%" valign="top">

**Profit and Loss**

[![Profit and loss with revenue, expenses and net income](docs/profit.png)](docs/profit.png)

</td>
<td width="50%" valign="top">

**Balance Sheet**

[![Balance sheet showing assets, liabilities and equity on November 30](docs/balance.png)](docs/balance.png)

</td>
</tr>
<tr>
<td valign="top">

**Cash Flow**

[![Cash flow with operating, investing and financing activities](docs/cash.png)](docs/cash.png)

</td>
<td valign="top">

**How the statements fit together**

The company earned **$6,250** in November. After working capital changes, equipment purchases and a loan repayment, cash grew by **$2,500**.

| November | USD |
| --- | ---: |
| Opening cash | 10,000 |
| Operating activities | 5,500 |
| Investing activities | (2,000) |
| Financing activities | (1,000) |
| **Closing cash** | **12,500** |

The closing cash matches the checking balance on the November 30 balance sheet.

</td>
</tr>
</table>

## Try the demo

Use Python 3.10–3.14. From the repository root in PowerShell, run

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python demo.py
```

Open `reports/demo/excel/` or `reports/demo/csv/` to inspect all three statements. The [demo](demo.py) runs offline with [synthetic data](docs/sample.json). It needs no Intuit credentials.

## Connect QuickBooks

The CLI reads company details and statements from [Intuit's Reports API](https://static.developer.intuit.com/output_html/qbo/docs/workflows/run-reports.html). It preserves the account hierarchy and totals returned by QuickBooks and never posts accounting entries.

> [!IMPORTANT]
> Version 2.0 is a release candidate. A live [sandbox comparison](#sandbox-release-check) is still pending. Verify results against your QuickBooks reports before using them for financial decisions.

Use a desktop account with an unlocked OS credential store. After installing the dependencies above, create a local configuration file.

```powershell
Copy-Item .env.example .env -NoClobber
```

Connect a sandbox company through [Intuit Developer](https://developer.intuit.com/) with the QuickBooks accounting scope. Supply the matching client ID, client secret, numeric company ID (`REALM_ID`) and refresh token in the local `.env`. An initial access token is optional. Authorization takes place outside this CLI. Existing environment variables take precedence. Keep the file and financial exports private.

## CLI examples

```powershell
python main.py
python main.py --period monthly
python main.py --period quarterly --basis accrual --format csv
python main.py --start-date 2026-11-01 --end-date 2026-11-30 --report balance-sheet
python main.py --period yearly --output-dir "$HOME\Documents\FinancialReports"
```

| Option | Behavior |
| --- | --- |
| No dates | Interactive menu with custom dates and exit |
| `--period` | `monthly` and `quarterly` select the last completed calendar period. `yearly` selects January 1 through today in local time. |
| `--start-date` and `--end-date` | Inclusive YYYY-MM-DD dates. Use both without a preset. The balance sheet uses the end date. |
| `--report` | `all` (default), `profit-loss`, `balance-sheet`, or `cash-flow` |
| `--basis` | Omit to use QuickBooks defaults. `cash` or `accrual` applies to P&L and balance sheet. Cash flow retains its native basis. |
| `--format` | `excel` (default) or `csv` |
| `--output-dir` | Defaults to `reports`. Choose a private location outside the repository if the path contains square brackets that interfere with Excel. |

## Reading exports

Each successful run publishes a complete folder such as `reports/2026-11-01_2026-11-30/`. Repeat runs add a numeric suffix. The balance sheet filename contains its as-of date. The other filenames include both dates.

Excel sheets preserve the source row order and display section levels using indentation. Amounts remain numeric. Currency and basis come from the response when present. CSV repeats metadata per row and includes row type, nesting depth, and the two source columns. Text that could be interpreted as a spreadsheet formula receives a protective apostrophe in CSV. Totals come directly from QuickBooks. Summing every row would double-count subtotals.

## Upgrading from 1.x

- Reinstall dependencies in a fresh environment. The client now uses HTTPS directly. The old SDK, pandas and `REDIRECT_URI` are no longer required.
- Replace scripts that read run-date filenames or fixed metric labels. Use the output folder logged on success and expect QuickBooks account labels and ordering. Older transaction-derived totals can differ.
- Provide either a preset or both dates in unattended scripts. Incomplete or conflicting flags fail. Check the process exit code before consuming a run.
- This version supports one total amount column. It rejects unexpected layouts, different report periods and unconfirmed explicit accounting methods. A report marked empty by QuickBooks gets a no-data row.

## Credentials and troubleshooting

- `QB_ENV` defaults to `sandbox`. Use `production` only with matching production credentials. Use the same OS account for scheduled runs.
- After refresh, the latest token pair takes precedence over the initial tokens. The OS keyring service is `quickbooks-financial-reporting`, keyed by a hash of environment, realm and client ID. Once refresh succeeds, remove the initial token values from `.env`. Keep the client credentials and realm.
- If access is revoked, reauthorize and replace the bootstrap tokens. To clear only this connection's cached pair, run the following from the project directory with the matching configuration loaded.

```powershell
python -c "from dotenv import load_dotenv; load_dotenv('.env', encoding='utf-8-sig', interpolate=False); import keyring, qb_client as q; keyring.delete_password(q.SERVICE, q.QBClient().key)"
```

- Reads retry transient failures up to three times. An unauthorized read triggers one refresh and replay. A failed token exchange requires checking authorization. On Linux, configure an unlocked keyring backend before running.
- Console messages omit response bodies and credentials. Check directory permissions and available disk space if publishing fails. Custom output directories may fall outside Git ignore rules.

## Development

```powershell
python -m pip install -r requirements-dev.txt
ruff check .
ruff format --check .
python -m pytest --cov --cov-report=term-missing --cov-fail-under=85
```

The test suite uses mocked requests and credential storage.

### Sandbox release check

1. Choose a closed month with activity and a later transaction that changes a balance. Run the CLI twice, once per format. Match the company, dates, basis and unfiltered total column in QuickBooks.
2. Compare account detail, gross profit and net income. Compare assets, liabilities and equity at the historical end date. Check operating, investing, financing and opening and closing cash against the native cash flow report.
3. Repeat with a second month, an empty period and both supported accounting methods. Verify amounts to the currency's displayed precision and investigate any mismatch before releasing.
4. Start with only a refresh token, then launch a second process without bootstrap tokens to verify persistence. Record pass or fail without committing company data, tokens or live exports.
