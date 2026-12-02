
from __future__ import annotations

from pathlib import Path
from io import StringIO
from .database import load_fundamentals as load_stored_fundamentals

import pandas as pd
import requests
import yfinance as yf
import streamlit as st


# The local NSE constituent file is the master company database.
COMPANIES_FILE = Path(__file__).with_name("companies.csv")

HEADERS = {
    "User-Agent": "Mozilla/5.0",
    "Referer": "https://www.niftyindices.com/",
}


def download_nifty500_universe() -> pd.DataFrame:
    """
    Read all companies from the local NSE constituent CSV.
    No small-stock fallback is allowed.
    """

    if not COMPANIES_FILE.exists():
        raise FileNotFoundError(
            f"Company database not found: {COMPANIES_FILE}"
        )

    df = pd.read_csv(COMPANIES_FILE)
    df.columns = df.columns.str.strip()

    required = ["Company Name", "Industry", "Symbol"]

    missing_columns = [
        col for col in required if col not in df.columns
    ]

    if missing_columns:
        raise ValueError(
            f"companies.csv is missing columns: {missing_columns}"
        )

    universe = df[required].copy()

    for column in required:
        universe[column] = (
            universe[column].astype("string").str.strip()
        )

    universe = universe.dropna(subset=required)

    universe = universe[
        (universe["Company Name"] != "")
        & (universe["Industry"] != "")
        & (universe["Symbol"] != "")
    ].copy()

    universe["Ticker"] = (
        universe["Symbol"].str.upper() + ".NS"
    )

    duplicates = universe[
        universe["Ticker"].duplicated(keep=False)
    ]

    if not duplicates.empty:
        raise ValueError(
            "Duplicate NSE symbols found:\n"
            + duplicates[["Company Name", "Symbol"]].to_string(index=False)
        )

    if len(universe) < 400:
        raise ValueError(
            f"Only {len(universe)} companies found. "
            "Check companies.csv before starting the game."
        )

    return universe.reset_index(drop=True)


# Keep the old constant name for compatibility with existing app code.
# It now contains the complete local company universe.
DEFAULT_TICKERS = (
    download_nifty500_universe()["Ticker"].tolist()
)


def _extract_close_prices(
    raw: pd.DataFrame,
    tickers: list[str],
) -> pd.DataFrame:
    """Extract closing prices from different yfinance column formats."""

    if raw.empty:
        return pd.DataFrame()

    if isinstance(raw.columns, pd.MultiIndex):

        prices = None

        # yfinance can put "Close" at different column levels.
        for level in range(raw.columns.nlevels):
            if "Close" in raw.columns.get_level_values(level):
                prices = raw.xs(
                    "Close",
                    axis=1,
                    level=level,
                )
                break

        if prices is None:
            return pd.DataFrame()

    else:
        if "Close" not in raw.columns:
            return pd.DataFrame()

        prices = raw[["Close"]].copy()

        if len(tickers) == 1:
            prices.columns = tickers

    if isinstance(prices, pd.Series):
        prices = prices.to_frame(name=tickers[0])

    return prices


@st.cache_data(ttl=86400, show_spinner=False)
def download_prices(
    tickers: list[str],
    period: str = "5y",
    batch_size: int = 25,
) -> pd.DataFrame:
    """
    Download historical prices in small batches.
    Failed tickers are reported instead of stopping all downloads.
    """

    if not tickers:
        raise ValueError("No stock tickers were supplied.")

    unique_tickers = list(dict.fromkeys(tickers))
    all_prices = []
    failed_batches = []

    total_batches = (
        len(unique_tickers) + batch_size - 1
    ) // batch_size

    for start in range(0, len(unique_tickers), batch_size):

        batch = unique_tickers[start:start + batch_size]
        batch_number = start // batch_size + 1

        try:
            raw = yf.download(
                tickers=batch,
                period=period,
                interval="1d",
                auto_adjust=True,
                progress=False,
                group_by="column",
                threads=False,
            )

            prices_batch = _extract_close_prices(raw, batch)

            if not prices_batch.empty:
                all_prices.append(prices_batch)

        except Exception as exc:
            failed_batches.append(
                f"Batch {batch_number}: {str(exc)}"
            )

    if not all_prices:
        raise ValueError(
            "Yahoo Finance returned no usable price data. "
            "Please try again later."
        )

    prices = pd.concat(all_prices, axis=1)

    prices = prices.loc[:, ~prices.columns.duplicated()]
    prices = prices.sort_index()
    prices = prices.dropna(how="all")
    prices = prices.ffill()

    missing = [
        ticker for ticker in unique_tickers
        if ticker not in prices.columns
        or prices[ticker].isna().all()
    ]

    prices = prices.dropna(axis=1, how="all")

    print("Companies requested:", len(unique_tickers))
    print("Companies with price data:", len(prices.columns))
    print("Companies missing price data:", len(missing))
    print("Missing tickers:", missing)

    if failed_batches:
        print("Download batch errors:", failed_batches)

    if prices.empty:
        raise ValueError("No usable price history was downloaded.")

    if len(prices) < 260:
        raise ValueError(
            "Not enough historical data was downloaded."
        )

    return prices


@st.cache_data(ttl=86400, show_spinner=False)
def download_nifty500_benchmark(
    period: str = "5y",
) -> pd.Series:
    """Download the Nifty 500 index benchmark."""

    raw = yf.download(
        tickers="^CRSLDX",
        period=period,
        interval="1d",
        auto_adjust=True,
        progress=False,
        threads=False,
    )

    prices = _extract_close_prices(raw, ["^CRSLDX"])

    if prices.empty:
        raise ValueError(
            "Could not download the Nifty 500 benchmark."
        )

    close = prices.iloc[:, 0].dropna()
    close.name = "Nifty 500"

    return close



@st.cache_data(ttl=86400, show_spinner=False)
def download_fundamentals(
    tickers: list[str],
) -> dict[str, dict]:
    """
    Load stored fundamentals from SQLite.
    No Yahoo Finance requests are made.
    """

    stored = load_stored_fundamentals()

    result = {
        ticker: stored[ticker]
        for ticker in tickers
        if ticker in stored
    }

    print("Fundamentals requested:", len(tickers))
    print("Fundamentals loaded:", len(result))
    print("Fundamentals missing:", len(tickers) - len(result))

    return result

