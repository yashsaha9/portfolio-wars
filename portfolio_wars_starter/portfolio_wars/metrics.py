from __future__ import annotations
import numpy as np
import pandas as pd

def calculate_metrics(curves: pd.DataFrame) -> pd.DataFrame:
    rows = []
    for name in curves.columns:
        s = curves[name].dropna()
        daily = s.pct_change().dropna()
        years = max((s.index[-1] - s.index[0]).days / 365.25, 1 / 365.25)
        total_return = s.iloc[-1] / s.iloc[0] - 1
        cagr = (s.iloc[-1] / s.iloc[0]) ** (1 / years) - 1
        volatility = daily.std(ddof=1) * np.sqrt(252) if len(daily) > 1 else 0
        sharpe = (daily.mean() * 252) / volatility if volatility > 0 else 0
        drawdown = s / s.cummax() - 1
        max_dd = drawdown.min()
        rows.append({
            "Strategy": name,
            "Final value (₹)": s.iloc[-1],
            "Total return": total_return,
            "CAGR": cagr,
            "Annualised volatility": volatility,
            "Sharpe ratio": sharpe,
            "Maximum drawdown": max_dd,
        })
    return pd.DataFrame(rows).set_index("Strategy").sort_values("CAGR", ascending=False)
