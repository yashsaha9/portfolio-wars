
from __future__ import annotations

import time

import pandas as pd
import yfinance as yf

from .database import get_connection, save_fundamentals


def get_stored_periods(ticker: str) -> set[tuple[str, str]]:
    with get_connection() as connection:
        rows = connection.execute(
            """
            SELECT period_end, frequency
            FROM fundamentals
            WHERE ticker = ?
            """,
            (ticker,),
        ).fetchall()

    return {(row[0], row[1]) for row in rows}


def get_statement_value(
    statement: pd.DataFrame,
    row_names: list[str],
    period,
):
    for row in row_names:
        if row in statement.index:
            value = statement.loc[row, period]

            if isinstance(value, pd.Series):
                value = value.iloc[0]

            if pd.notna(value):
                return float(value)

    return None


def extract_statement_records(
    ticker: str,
    statement: pd.DataFrame,
    frequency: str,
) -> list[dict]:

    records = []

    revenue_rows = [
        "Total Revenue",
        "Operating Revenue",
        "Revenue",
    ]

    income_rows = [
        "Net Income",
        "Net Income Common Stockholders",
        "Net Income Continuous Operations",
    ]

    basic_eps_rows = [
        "Basic EPS",
        "Basic Earnings Per Share",
    ]

    diluted_eps_rows = [
        "Diluted EPS",
        "Diluted Earnings Per Share",
    ]

    for period in statement.columns:
        period_end = pd.Timestamp(period).strftime("%Y-%m-%d")

        records.append({
            "ticker": ticker,
            "period_end": period_end,
            "frequency": frequency,
            "publication_date": None,
            "revenue": get_statement_value(
                statement, revenue_rows, period
            ),
            "net_income": get_statement_value(
                statement, income_rows, period
            ),
            "basic_eps": get_statement_value(
                statement, basic_eps_rows, period
            ),
            "diluted_eps": get_statement_value(
                statement, diluted_eps_rows, period
            ),
            "revenue_growth": None,
            "earnings_growth": None,
            "trailing_pe": None,
            "price_to_book": None,
            "total_equity": None,
            "total_assets": None,
            "total_liabilities": None,
            "shares_outstanding": None,
            "source": "Yahoo Finance",
        })

    return records


def extract_balance_sheet_records(
    statement: pd.DataFrame,
) -> dict[str, dict]:
    """Extract balance-sheet values indexed by reporting period."""

    equity_rows = [
        "Stockholders Equity",
        "Total Stockholder Equity",
        "Total Equity Gross Minority Interest",
        "Common Stock Equity",
    ]

    asset_rows = [
        "Total Assets",
    ]

    liability_rows = [
        "Total Liabilities Net Minority Interest",
        "Total Liabilities",
        "Current Liabilities",
    ]

    shares_rows = [
        "Ordinary Shares Number",
        "Share Issued",
        "Common Shares Outstanding",
    ]

    result = {}

    for period in statement.columns:
        period_end = pd.Timestamp(period).strftime("%Y-%m-%d")

        result[period_end] = {
            "total_equity": get_statement_value(
                statement, equity_rows, period
            ),
            "total_assets": get_statement_value(
                statement, asset_rows, period
            ),
            "total_liabilities": get_statement_value(
                statement, liability_rows, period
            ),
            "shares_outstanding": get_statement_value(
                statement, shares_rows, period
            ),
        }

    return result


def download_company_fundamentals(ticker: str) -> list[dict]:
    """Download income statements and balance sheets."""

    company = yf.Ticker(ticker)
    records = []

    statement_types = [
        (
            "quarterly_income_stmt",
            "quarterly_balance_sheet",
            "Quarterly",
        ),
        (
            "income_stmt",
            "balance_sheet",
            "Annual",
        ),
    ]

    for income_name, balance_name, frequency in statement_types:

        try:
            income_statement = getattr(company, income_name)

            if income_statement is None or income_statement.empty:
                continue

            frequency_records = extract_statement_records(
                ticker,
                income_statement,
                frequency,
            )

            try:
                balance_sheet = getattr(company, balance_name)

                if balance_sheet is not None and not balance_sheet.empty:
                    balance_data = extract_balance_sheet_records(
                        balance_sheet
                    )

                    for record in frequency_records:
                        values = balance_data.get(record["period_end"], {})

                        for field, value in values.items():
                            record[field] = value

            except Exception as exc:
                print(
                    f"{ticker} {frequency} balance sheet failed: {exc}"
                )

            records.extend(frequency_records)

        except Exception as exc:
            print(f"{ticker} {frequency} download failed: {exc}")

    # Calculate year-on-year growth.
    for frequency in ["Quarterly", "Annual"]:

        matching = sorted(
            [
                r for r in records
                if r["frequency"] == frequency
            ],
            key=lambda r: r["period_end"],
        )

        for index, current in enumerate(matching):

            comparison_index = index - (
                4 if frequency == "Quarterly" else 1
            )

            if comparison_index < 0:
                continue

            previous = matching[comparison_index]

            if previous["revenue"] not in (None, 0):
                if current["revenue"] is not None:
                    current["revenue_growth"] = (
                        current["revenue"] / previous["revenue"]
                    ) - 1

            if previous["net_income"] not in (None, 0):
                if current["net_income"] is not None:
                    current["earnings_growth"] = (
                        current["net_income"] / previous["net_income"]
                    ) - 1

    return records


def update_fundamentals(
    tickers: list[str],
    delay_seconds: float = 0.5,
) -> dict:

    downloaded = 0
    updated = 0
    skipped = 0
    failed = []

    for number, ticker in enumerate(tickers, start=1):

        try:
            stored = get_stored_periods(ticker)

            records = download_company_fundamentals(ticker)

            new_records = [
                record for record in records
                if (
                    record["period_end"],
                    record["frequency"],
                ) not in stored
            ]

            if records:
                save_fundamentals(records)

            downloaded += len(new_records)
            updated += len(records) - len(new_records)

            if not records:
                skipped += 1

        except Exception as exc:
            failed.append(ticker)
            print(f"Could not update {ticker}: {exc}")

        if number % 25 == 0:
            print(
                f"Processed {number}/{len(tickers)} | "
                f"New records: {downloaded} | "
                f"Existing records refreshed: {updated} | "
                f"No records: {skipped}"
            )

        time.sleep(delay_seconds)

    return {
        "companies_processed": len(tickers),
        "new_records": downloaded,
        "existing_records_refreshed": updated,
        "companies_without_records": skipped,
        "failed_companies": failed,
    }
