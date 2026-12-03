
from __future__ import annotations

import numpy as np
import pandas as pd

STRATEGY_NAMES = ["Value", "Momentum", "Growth", "Risk Parity", "AI-assisted"]

# Default settings for all five managers.
DEFAULT_SETTINGS = {
    "max_positions": 5,

    # Value
    "value_max_pe": 30.0,
    "value_max_pb": 5.0,

    # Momentum
    "momentum_lookback_days": 126,
    "momentum_min_return": 0.0,

    # Growth
    "growth_min_revenue": 0.05,
    "growth_min_earnings": 0.05,

    # Risk Parity
    "risk_lookback_days": 60,

    # AI-assisted factor weights
    "ai_momentum_weight": 0.35,
    "ai_growth_weight": 0.25,
    "ai_value_weight": 0.20,
    "ai_low_volatility_weight": 0.20,
}



def _rank(series: pd.Series, ascending: bool = False) -> pd.Series:
    """Rank available values without rewarding missing data."""
    clean = series.replace([np.inf, -np.inf], np.nan)

    if clean.notna().sum() == 0:
        return pd.Series(np.nan, index=series.index)

    return clean.rank(
        ascending=ascending,
        pct=True,
        na_option="keep"
    )



def _normalise_weights(scores: pd.Series, max_positions: int) -> pd.Series:
    """Select the highest-scoring stocks and distribute capital."""
    scores = scores.replace([np.inf, -np.inf], np.nan).dropna()

    if scores.empty:
        return pd.Series(dtype=float)

    selected = scores.nlargest(min(max_positions, len(scores)))
    selected = selected.clip(lower=0.01)

    return selected / selected.sum()


def choose_weights(
    name: str,
    prices_to_date: pd.DataFrame,
    fundamentals: dict[str, dict],
    max_positions: int = 5,
    settings: dict | None = None,
) -> pd.Series:
    """
    Generate portfolio weights using configurable strategy settings.

    All settings are optional. Missing settings use DEFAULT_SETTINGS.
    """
    config = DEFAULT_SETTINGS.copy()
    if settings:
        config.update(settings)

    max_positions = int(config.get("max_positions", max_positions))
    max_positions = max(1, max_positions)

    tickers = list(prices_to_date.columns)

    if not tickers:
        return pd.Series(dtype=float)

    returns = (
    prices_to_date
        .pct_change(fill_method=None)
        .dropna(how="all")
    )

    if len(returns) < 30:
        return pd.Series(dtype=float)

    # Calculate common investment signals.
    momentum_days = int(config["momentum_lookback_days"])
    momentum_days = max(2, momentum_days)

    momentum = (
        prices_to_date.iloc[-1]
        / prices_to_date.iloc[max(0, len(prices_to_date) - momentum_days)]
        - 1
    )

    risk_days = int(config["risk_lookback_days"])
    risk_days = max(10, risk_days)

    volatility = returns.tail(risk_days).std() * np.sqrt(252)

    # VALUE: Prefer lower valuation multiples.
    if name == "Value":
        pe = pd.Series({
            t: fundamentals.get(t, {}).get("trailingPE", np.nan)
            for t in tickers
        }, dtype=float)

        pb = pd.Series({
            t: fundamentals.get(t, {}).get("priceToBook", np.nan)
            for t in tickers
        }, dtype=float)

        eligible = (
            pe.notna()
            & pb.notna()
            & np.isfinite(pe)
            & np.isfinite(pb)
            & (pe > 0)
            & (pb > 0)
            & (pe <= config["value_max_pe"])
            & (pb <= config["value_max_pb"])
        )

        score = (
            0.60 * _rank(pe[eligible], ascending=True)
            + 0.40 * _rank(pb[eligible], ascending=True)
        )

        return _normalise_weights(score, max_positions)

    # MOMENTUM: Prefer stocks with stronger recent performance.
    if name == "Momentum":
        score = _rank(momentum)

        eligible = (
            momentum.notna()
            & np.isfinite(momentum)
            & (momentum >= config["momentum_min_return"])
        )

        score = score[eligible]

        return _normalise_weights(score, max_positions)

    # GROWTH: Combine revenue and earnings growth.
    if name == "Growth":
        revenue = pd.Series({
            t: fundamentals.get(t, {}).get("revenueGrowth", np.nan)
            for t in tickers
        }, dtype=float)

        earnings = pd.Series({
            t: fundamentals.get(t, {}).get("earningsGrowth", np.nan)
            for t in tickers
        }, dtype=float)

        score = (
            0.60 * _rank(revenue)
            + 0.40 * _rank(earnings)
        )

        eligible = (
            revenue.notna()
            & earnings.notna()
            & np.isfinite(revenue)
            & np.isfinite(earnings)
            & (revenue >= config["growth_min_revenue"])
            & (earnings >= config["growth_min_earnings"])
        )

        score = score[eligible]

        return _normalise_weights(score, max_positions)

    # RISK PARITY: Prefer stocks with lower historical volatility.
    if name == "Risk Parity":
        valid_volatility = volatility.replace(
            [np.inf, -np.inf], np.nan
        ).dropna()

        valid_volatility = valid_volatility[
            valid_volatility > 0
        ]

        if valid_volatility.empty:
            return pd.Series(dtype=float)

        selected = valid_volatility.nsmallest(max_positions)

        inverse_volatility = 1 / selected

        weights = inverse_volatility / inverse_volatility.sum()

        return weights

    # AI-ASSISTED: Combine configurable investment signals.
    growth = pd.Series({
        t: fundamentals.get(t, {}).get("revenueGrowth", np.nan)
        for t in tickers
    }, dtype=float)

    pe = pd.Series({
        t: fundamentals.get(t, {}).get("trailingPE", np.nan)
        for t in tickers
    }, dtype=float)

    pe = pe.where((pe > 0) & np.isfinite(pe))

    factor_weights = {
        "momentum": config["ai_momentum_weight"],
        "growth": config["ai_growth_weight"],
        "value": config["ai_value_weight"],
        "low_volatility": config["ai_low_volatility_weight"],
    }

    total = sum(max(0, x) for x in factor_weights.values())

    if total <= 0:
        factor_weights = {
            "momentum": 0.25,
            "growth": 0.25,
            "value": 0.25,
            "low_volatility": 0.25,
        }
    else:
        factor_weights = {
            k: max(0, v) / total
            for k, v in factor_weights.items()
        }

    score = (
        factor_weights["momentum"] * _rank(momentum).fillna(0.5)
        + factor_weights["growth"] * _rank(growth).fillna(0.5)
        + factor_weights["value"] * _rank(pe, ascending=True).fillna(0.5)
        + factor_weights["low_volatility"] * _rank(
            volatility, ascending=True
        ).fillna(0.5)
    )

    return _normalise_weights(score, max_positions)
