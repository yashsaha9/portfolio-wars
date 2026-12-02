
from __future__ import annotations

import sqlite3
from pathlib import Path

import pandas as pd


DATABASE_FILE = (
    Path(__file__).resolve().parent.parent
    / "portfolio_wars.db"
)


def get_connection():
    return sqlite3.connect(DATABASE_FILE)


def initialise_database():
    """Create or upgrade the database tables."""

    with get_connection() as connection:

        connection.execute("""
            CREATE TABLE IF NOT EXISTS companies (
                ticker TEXT PRIMARY KEY,
                company_name TEXT,
                symbol TEXT,
                industry TEXT,
                crash_segment TEXT
            )
        """)

        # Upgrade the old fundamentals table if necessary.
        columns = [
            row[1]
            for row in connection.execute(
                "PRAGMA table_info(fundamentals)"
            ).fetchall()
        ]

        if columns and "frequency" not in columns:

            connection.execute("""
                CREATE TABLE fundamentals_new (
                    ticker TEXT NOT NULL,
                    period_end TEXT NOT NULL,
                    frequency TEXT NOT NULL,
                    publication_date TEXT,
                    revenue REAL,
                    net_income REAL,
                    revenue_growth REAL,
                    earnings_growth REAL,
                    trailing_pe REAL,
                    price_to_book REAL,
                    source TEXT,
                    PRIMARY KEY (ticker, period_end, frequency)
                )
            """)

            connection.execute("""
                INSERT OR IGNORE INTO fundamentals_new (
                    ticker, period_end, frequency,
                    publication_date, revenue, net_income,
                    revenue_growth, earnings_growth,
                    trailing_pe, price_to_book, source
                )
                SELECT
                    ticker, period_end, 'Unknown',
                    publication_date, revenue, net_income,
                    revenue_growth, earnings_growth,
                    trailing_pe, price_to_book, source
                FROM fundamentals
            """)

            connection.execute("DROP TABLE fundamentals")
            connection.execute("""
                ALTER TABLE fundamentals_new RENAME TO fundamentals
            """)

        else:
            connection.execute("""
                CREATE TABLE IF NOT EXISTS fundamentals (
                    ticker TEXT NOT NULL,
                    period_end TEXT NOT NULL,
                    frequency TEXT NOT NULL,
                    publication_date TEXT,
                    revenue REAL,
                    net_income REAL,
                    revenue_growth REAL,
                    earnings_growth REAL,
                    trailing_pe REAL,
                    price_to_book REAL,
                    source TEXT,
                    PRIMARY KEY (ticker, period_end, frequency)
                )
            """)

                # Add shareholders' equity to existing databases.
        fundamental_columns = [
            row[1]
            for row in connection.execute(
                "PRAGMA table_info(fundamentals)"
            ).fetchall()
        ]

                # Add balance-sheet and per-share fields if missing.
        new_columns = {
            "total_equity": "REAL",
            "total_assets": "REAL",
            "total_liabilities": "REAL",
            "shares_outstanding": "REAL",
            "basic_eps": "REAL",
            "diluted_eps": "REAL",
        }

        for column_name, column_type in new_columns.items():
            if column_name not in fundamental_columns:
                connection.execute(
                    f"ALTER TABLE fundamentals "
                    f"ADD COLUMN {column_name} {column_type}"
                )

        connection.execute("""
            CREATE TABLE IF NOT EXISTS stock_prices (
                ticker TEXT NOT NULL,
                date TEXT NOT NULL,
                close REAL NOT NULL,
                PRIMARY KEY (ticker, date)
            )
        """)

        connection.execute("""
            CREATE TABLE IF NOT EXISTS benchmark_prices (
                date TEXT PRIMARY KEY,
                close REAL NOT NULL
            )
        """)

        connection.commit()


def save_companies(companies: pd.DataFrame):
    records = [
        (
            row["Ticker"],
            row["Company Name"],
            row["Symbol"],
            row["Industry"],
            row.get("Crash Segment"),
        )
        for _, row in companies.iterrows()
    ]

    with get_connection() as connection:
        connection.executemany("""
            INSERT OR REPLACE INTO companies
            (ticker, company_name, symbol, industry, crash_segment)
            VALUES (?, ?, ?, ?, ?)
        """, records)



def save_fundamentals(records: list[dict]):
    with get_connection() as connection:
        connection.executemany("""
            INSERT OR REPLACE INTO fundamentals (
                ticker, period_end, frequency,
                publication_date, revenue, net_income,
                revenue_growth, earnings_growth,
                trailing_pe, price_to_book, source,
                total_equity, total_assets, total_liabilities,
                shares_outstanding, basic_eps, diluted_eps
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, [
            (
                r.get("ticker"),
                r.get("period_end"),
                r.get("frequency", "Unknown"),
                r.get("publication_date"),
                r.get("revenue"),
                r.get("net_income"),
                r.get("revenue_growth"),
                r.get("earnings_growth"),
                r.get("trailing_pe"),
                r.get("price_to_book"),
                r.get("source"),
                r.get("total_equity"),
                r.get("total_assets"),
                r.get("total_liabilities"),
                r.get("shares_outstanding"),
                r.get("basic_eps"),
                r.get("diluted_eps"),
            )
            for r in records
        ])




def load_fundamentals(
    as_of_date: str | None = None,
) -> dict[str, dict]:

    with get_connection() as connection:
        df = pd.read_sql_query(
            "SELECT * FROM fundamentals",
            connection,
        )

    if df.empty:
        return {}

    df["period_end"] = pd.to_datetime(
        df["period_end"], errors="coerce"
    )

    if as_of_date is not None:
        cutoff_date = (
            pd.Timestamp(as_of_date) - pd.Timedelta(days=120)
        )

        df = df[df["period_end"] <= cutoff_date]

    if df.empty:
        return {}

    result = {}

    for ticker, company_data in df.groupby("ticker"):

        company_data = company_data.sort_values("period_end")

        quarterly = company_data[
            company_data["frequency"] == "Quarterly"
        ].dropna(subset=["net_income"])

        annual = company_data[
            company_data["frequency"] == "Annual"
        ].dropna(subset=["net_income"])

        ttm_net_income = None

        if len(quarterly) >= 4:
            latest_four = quarterly.tail(4)
            ttm_net_income = float(
                latest_four["net_income"].sum()
            )

        elif not annual.empty:
            ttm_net_income = float(
                annual.iloc[-1]["net_income"]
            )

        # Use the latest available balance-sheet record.
        balance_records = company_data[
            company_data["total_equity"].notna()
        ]

        if balance_records.empty:
            latest = company_data.iloc[-1]
        else:
            latest = balance_records.iloc[-1]

        # Use the latest available growth record.
        growth_records = company_data[
            company_data["revenue_growth"].notna()
            | company_data["earnings_growth"].notna()
        ]

        growth = (
            growth_records.iloc[-1]
            if not growth_records.empty
            else latest
        )

        result[ticker] = {
            "trailingPE": None,
            "priceToBook": None,
            "revenueGrowth": growth["revenue_growth"],
            "earningsGrowth": growth["earnings_growth"],
            "revenue": latest["revenue"],
            "netIncome": latest["net_income"],
            "ttmNetIncome": ttm_net_income,
            "totalEquity": latest["total_equity"],
            "totalAssets": latest["total_assets"],
            "totalLiabilities": latest["total_liabilities"],
            "sharesOutstanding": latest["shares_outstanding"],
            "basicEPS": latest["basic_eps"],
            "dilutedEPS": latest["diluted_eps"],
            "periodEnd": latest["period_end"].strftime("%Y-%m-%d"),
            "publicationDate": None,
        }

    return result

