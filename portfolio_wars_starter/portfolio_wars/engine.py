
from __future__ import annotations

import numpy as np
import pandas as pd

from .database import load_fundamentals as load_historical_fundamentals
from .strategies import STRATEGY_NAMES, choose_weights

STARTING_CAPITAL = 10_000_000  # ₹1 crore


def run_competition(
    prices: pd.DataFrame,
    fundamentals: dict[str, dict],
    starting_capital: float = STARTING_CAPITAL,
    transaction_cost_bps: float = 10,
    crash_enabled: bool = False,
    crash_date: str | None = None,
    crash_pct: float = 25,
    strategy_settings: dict[str, dict] | None = None,
) -> tuple[pd.DataFrame, dict[str, pd.DataFrame]]:

    strategy_settings = strategy_settings or {}

    # Clean and prepare price data.
    prices = (
        prices.sort_index()
        .dropna(how="all")
        .ffill()
        .dropna(axis=1, how="all")
    )

    if prices.empty:
        raise ValueError("No usable price data was provided.")

    daily_returns = prices.pct_change(fill_method=None).fillna(0.0)

    # Apply hypothetical one-day market crash.
    if crash_enabled and crash_date:
        shock_day = pd.Timestamp(crash_date)

        if shock_day in daily_returns.index:
            daily_returns.loc[shock_day] = (
                (1 + daily_returns.loc[shock_day])
                * (1 - crash_pct / 100)
            ) - 1

    # First trading day of each month.
    rebalance_dates = (
        prices.groupby(prices.index.to_period("M"))
        .head(1)
        .index
    )

    # Require at least 126 previous trading days.
    rebalance_dates = [
        date for date in rebalance_dates
        if prices.index.get_loc(date) >= 126
    ]

    equity = {
        name: starting_capital
        for name in STRATEGY_NAMES
    }

    weights = {
        name: pd.Series(dtype=float)
        for name in STRATEGY_NAMES
    }

    histories = {
        name: []
        for name in STRATEGY_NAMES
    }

    trades = {
        name: []
        for name in STRATEGY_NAMES
    }

    cost_rate = transaction_cost_bps / 10_000

    # Process each trading day.
    for date in prices.index:

        if date in rebalance_dates:

            # Only information available before this date.
            history = prices.loc[prices.index < date]

            # Load historical financial data.
            historical_fundamentals = load_historical_fundamentals(
                as_of_date=date.strftime("%Y-%m-%d")
            )

            # Calculate historical P/E and P/B.
            for ticker, data in historical_fundamentals.items():

                if ticker not in history.columns or history.empty:
                    continue

                historical_prices = history[ticker].dropna()

                if historical_prices.empty:
                    continue

                share_price = historical_prices.iloc[-1]

                shares = data.get("sharesOutstanding")
                equity_value = data.get("totalEquity")
                ttm_income = data.get("ttmNetIncome")

                if pd.notna(shares) and shares > 0:

                    market_cap = share_price * shares

                    if pd.notna(ttm_income) and ttm_income > 0:
                        data["trailingPE"] = market_cap / ttm_income
                    else:
                        data["trailingPE"] = np.nan

                    if pd.notna(equity_value) and equity_value > 0:
                        data["priceToBook"] = market_cap / equity_value
                    else:
                        data["priceToBook"] = np.nan

                else:
                    data["trailingPE"] = np.nan
                    data["priceToBook"] = np.nan

            # Build a common eligible universe.
            eligible_tickers = []

            for ticker in history.columns:

                stock_history = history[ticker].dropna()

                if len(stock_history) < 126:
                    continue

                data = historical_fundamentals.get(ticker, {})

                shares = data.get("sharesOutstanding")
                equity_value = data.get("totalEquity")
                ttm_income = data.get("ttmNetIncome")

                valid_financials = (
                    pd.notna(shares)
                    and shares > 0
                    and pd.notna(equity_value)
                    and equity_value > 0
                    and pd.notna(ttm_income)
                    and ttm_income > 0
                )

                if valid_financials:
                    eligible_tickers.append(ticker)

            eligible_history = history[eligible_tickers]

            # Run all five managers on the same eligible universe.
            for name in STRATEGY_NAMES:

                manager_settings = strategy_settings.get(name, {})

                new_weights = choose_weights(
                    name=name,
                    prices_to_date=eligible_history,
                    fundamentals=historical_fundamentals,
                    settings=manager_settings,
                )

                # Remove invalid weights.
                new_weights = (
                    new_weights
                    .replace([np.inf, -np.inf], np.nan)
                    .dropna()
                )

                new_weights = new_weights[
                    new_weights > 0
                ]

                # Normalise weights.
                if not new_weights.empty:
                    new_weights = new_weights / new_weights.sum()

                all_tickers = prices.columns

                old = weights[name].reindex(
                    all_tickers,
                    fill_value=0.0
                )

                new = new_weights.reindex(
                    all_tickers,
                    fill_value=0.0
                )

                # Calculate portfolio turnover.
                turnover = float(
                    (new - old).abs().sum() / 2
                )

                # Apply transaction costs.
                equity[name] *= (1 - turnover * cost_rate)

                # Record trades.
                for ticker in all_tickers:

                    delta = float(new[ticker] - old[ticker])

                    if abs(delta) > 0.005:
                        trades[name].append({
                            "Date": date,
                            "Strategy": name,
                            "Ticker": ticker,
                            "New weight": float(new[ticker]),
                            "Weight change": delta,
                        })

                weights[name] = new

        # Calculate daily portfolio returns.
        day_return = daily_returns.loc[date]

        for name in STRATEGY_NAMES:

            invested_return = float(
                (
                    weights[name]
                    * day_return.reindex(
                        weights[name].index
                    ).fillna(0)
                ).sum()
            )

            equity[name] *= (1 + invested_return)

            histories[name].append(equity[name])

    # Build performance history.
    equity_curve = pd.DataFrame(
        histories,
        index=prices.index
    )

    # Build individual trade logs.
    trade_logs = {
        name: pd.DataFrame(
            rows,
            columns=[
                "Date",
                "Strategy",
                "Ticker",
                "New weight",
                "Weight change",
            ],
        )
        for name, rows in trades.items()
    }

    return equity_curve, trade_logs
