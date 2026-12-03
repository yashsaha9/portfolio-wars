
from __future__ import annotations

import streamlit as st
import pandas as pd
import plotly.express as px

from portfolio_wars.data import (
    DEFAULT_TICKERS,
    download_prices,
    download_fundamentals,
)
from portfolio_wars.engine import run_competition, STARTING_CAPITAL
from portfolio_wars.metrics import calculate_metrics
from portfolio_wars.strategies import STRATEGY_NAMES, DEFAULT_SETTINGS

st.set_page_config(
    page_title="Portfolio Wars | India Edition",
    page_icon="⚔️",
    layout="wide",
)

st.markdown("""
<style>
.stApp {background: #0b1020;}
[data-testid="stMetric"] {
    background: #151d31;
    padding: 16px;
    border-radius: 12px;
}
div[data-testid="stDataFrame"] {
    border: 1px solid #26334d;
    border-radius: 10px;
}
</style>
""", unsafe_allow_html=True)

st.title("⚔️ PORTFOLIO WARS")
st.caption("INDIA EDITION · FIVE INVESTMENT PHILOSOPHIES · ONE MARKET")
st.write(
    "Pit five investment strategies against the same Indian stock-market history."
)

# --------------------------------------------------
# SESSION STATE
# --------------------------------------------------

if "results" not in st.session_state:
    st.session_state.results = None

if "prices" not in st.session_state:
    st.session_state.prices = None

if "trades" not in st.session_state:
    st.session_state.trades = None

if "strategy_settings_used" not in st.session_state:
    st.session_state.strategy_settings_used = None


# --------------------------------------------------
# COMPETITION SETTINGS
# --------------------------------------------------

with st.sidebar:
    st.header("Competition settings")

    period = st.selectbox(
        "Historical period",
        ["5y", "3y", "2y"],
        index=0,
    )

    capital_lakh = st.number_input(
        "Starting capital (₹ lakh)",
        min_value=10,
        max_value=1000,
        value=100,
        step=10,
    )

    cost_bps = st.slider(
        "Transaction cost (basis points)",
        0,
        50,
        10,
    )

    st.divider()

    st.subheader("Market shock lab")

    crash_enabled = st.checkbox(
        "Enable one-day market crash"
    )

    crash_date = st.date_input(
        "Crash date",
        value=pd.Timestamp.today().date(),
    )

    crash_pct = st.slider(
        "Crash severity (%)",
        5,
        50,
        25,
    )

    st.caption(
        "The crash is applied only if its date exists "
        "in the downloaded trading history."
    )


# --------------------------------------------------
# STRATEGY WORKSHOP
# --------------------------------------------------

st.header("🛠️ Strategy Workshop")

st.write(
    "Customize how each manager selects stocks. "
    "Your settings will be used when the next competition runs."
)

strategy_settings = {}

tabs = st.tabs([
    "🏦 Value",
    "📈 Momentum",
    "🌱 Growth",
    "⚖️ Risk Parity",
    "🤖 AI-assisted",
])

# VALUE SETTINGS
with tabs[0]:
    st.subheader("Value investor")
    st.write("Find companies trading at relatively attractive valuations.")

    value_positions = st.slider(
        "Maximum stocks held",
        1, 10, 5,
        key="value_positions",
    )

    value_pe = st.slider(
        "Maximum P/E ratio",
        5.0, 60.0, float(DEFAULT_SETTINGS["value_max_pe"]),
        step=1.0,
        key="value_pe",
    )

    value_pb = st.slider(
        "Maximum P/B ratio",
        0.5, 15.0, float(DEFAULT_SETTINGS["value_max_pb"]),
        step=0.5,
        key="value_pb",
    )

    strategy_settings["Value"] = {
        "max_positions": value_positions,
        "value_max_pe": value_pe,
        "value_max_pb": value_pb,
    }

    st.caption(
        "Lower P/E and P/B limits make the valuation filters more selective."
    )


# MOMENTUM SETTINGS
with tabs[1]:
    st.subheader("Momentum investor")
    st.write("Invest in stocks showing stronger recent price performance.")

    momentum_positions = st.slider(
        "Maximum stocks held",
        1, 10, 5,
        key="momentum_positions",
    )

    momentum_days = st.slider(
        "Momentum lookback period (days)",
        21, 252, 126,
        step=21,
        key="momentum_days",
    )

    momentum_min = st.slider(
        "Minimum required return (%)",
        -50, 100, 0,
        step=5,
        key="momentum_min",
    )

    strategy_settings["Momentum"] = {
        "max_positions": momentum_positions,
        "momentum_lookback_days": momentum_days,
        "momentum_min_return": momentum_min / 100,
    }

    st.caption(
        "A longer lookback measures price strength over a longer period. "
        "The minimum return filters out weaker performers."
    )


# GROWTH SETTINGS
with tabs[2]:
    st.subheader("Growth investor")
    st.write("Prioritize companies with stronger business growth.")

    growth_positions = st.slider(
        "Maximum stocks held",
        1, 10, 5,
        key="growth_positions",
    )

    growth_revenue = st.slider(
        "Minimum revenue growth (%)",
        -20, 100, 5,
        step=5,
        key="growth_revenue",
    )

    growth_earnings = st.slider(
        "Minimum earnings growth (%)",
        -20, 100, 5,
        step=5,
        key="growth_earnings",
    )

    strategy_settings["Growth"] = {
        "max_positions": growth_positions,
        "growth_min_revenue": growth_revenue / 100,
        "growth_min_earnings": growth_earnings / 100,
    }

    st.caption(
        "Higher growth requirements make the manager more selective."
    )


# RISK PARITY SETTINGS
with tabs[3]:
    st.subheader("Risk Parity investor")
    st.write("Allocate toward stocks with lower historical volatility.")

    risk_positions = st.slider(
        "Maximum stocks held",
        1, 10, 5,
        key="risk_positions",
    )

    risk_days = st.slider(
        "Volatility measurement period (days)",
        20, 252, 60,
        step=10,
        key="risk_days",
    )

    strategy_settings["Risk Parity"] = {
        "max_positions": risk_positions,
        "risk_lookback_days": risk_days,
    }

    st.caption(
        "Shorter periods react more quickly to recent volatility. "
        "Longer periods use a broader history."
    )


# AI-ASSISTED SETTINGS
with tabs[4]:
    st.subheader("AI-assisted investor")

    st.write(
        "Adjust the importance assigned to four investment signals. "
        "These currently control a rules-based model, not a live AI model."
    )

    ai_positions = st.slider(
        "Maximum stocks held",
        1, 10, 5,
        key="ai_positions",
    )

    ai_momentum = st.slider(
        "Momentum importance (%)",
        0, 100, 35,
        key="ai_momentum",
    )

    ai_growth = st.slider(
        "Growth importance (%)",
        0, 100, 25,
        key="ai_growth",
    )

    ai_value = st.slider(
        "Value importance (%)",
        0, 100, 20,
        key="ai_value",
    )

    ai_risk = st.slider(
        "Low-volatility importance (%)",
        0, 100, 20,
        key="ai_risk",
    )

    strategy_settings["AI-assisted"] = {
        "max_positions": ai_positions,
        "ai_momentum_weight": ai_momentum / 100,
        "ai_growth_weight": ai_growth / 100,
        "ai_value_weight": ai_value / 100,
        "ai_low_volatility_weight": ai_risk / 100,
    }

    st.caption(
        "The four weights are automatically normalized to add up to 100%. "
        "You can assign more importance to any signal."
    )


st.divider()

run_button = st.button(
    "🚀 Run Portfolio Wars",
    type="primary",
    width="stretch",
)


# --------------------------------------------------
# RUN COMPETITION
# --------------------------------------------------

st.info(
    "This is an educational prototype. "
    "Historical simulations are not forecasts or investment advice."
)

if run_button:

    with st.spinner(
        "Downloading market data and running the five portfolio managers..."
    ):

        try:
            prices = download_prices(
                DEFAULT_TICKERS,
                period=period,
            )

            fundamentals = download_fundamentals(
                list(prices.columns)
            )

            curves, trades = run_competition(
                prices=prices,
                fundamentals=fundamentals,
                starting_capital=float(capital_lakh) * 100_000,
                transaction_cost_bps=cost_bps,
                crash_enabled=crash_enabled,
                crash_date=str(crash_date),
                crash_pct=crash_pct,
                strategy_settings=strategy_settings,
            )

            st.session_state.prices = prices
            st.session_state.results = curves
            st.session_state.trades = trades
            st.session_state.fundamentals = fundamentals
            st.session_state.strategy_settings_used = strategy_settings.copy()

            st.success("Competition completed successfully!")

        except Exception as exc:
            st.error(f"Could not run the competition: {exc}")

            st.caption(
                "Check your internet connection and try again. "
                "Market-data providers may temporarily limit requests."
            )


# --------------------------------------------------
# RESULTS
# --------------------------------------------------

curves = st.session_state.results

if curves is None:

    st.markdown("### Your arena is ready")

    st.markdown("""
    **The five challengers**

    - 🏦 Value — seeks lower valuation multiples.
    - 📈 Momentum — follows recent price strength.
    - 🌱 Growth — seeks stronger revenue growth.
    - ⚖️ Risk Parity — allocates toward lower-volatility shares.
    - 🤖 AI-assisted — combines several measurable investment signals.

    Customize your managers above and press **Run Portfolio Wars**.
    """)

    st.stop()


# --------------------------------------------------
# LEADERBOARD
# --------------------------------------------------

metrics = calculate_metrics(curves)
winner = metrics.index[0]

m1, m2, m3, m4 = st.columns(4)

m1.metric(
    "Starting capital",
    f"₹{curves.iloc[0, 0]:,.0f}",
)

m2.metric(
    "Current champion",
    winner,
)

m3.metric(
    "Champion final value",
    f"₹{metrics.loc[winner, 'Final value (₹)']:,.0f}",
)

m4.metric(
    "Champion CAGR",
    f"{metrics.loc[winner, 'CAGR']:.1%}",
)

st.subheader("🏆 Live leaderboard")

display = metrics.copy()

display["Final value (₹)"] = display[
    "Final value (₹)"
].map(lambda x: f"₹{x:,.0f}")

for col in [
    "Total return",
    "CAGR",
    "Annualised volatility",
    "Maximum drawdown",
]:
    display[col] = display[col].map(lambda x: f"{x:.1%}")

display["Sharpe ratio"] = display[
    "Sharpe ratio"
].map(lambda x: f"{x:.2f}")

st.dataframe(display, width="stretch")


# --------------------------------------------------
# PORTFOLIO PERFORMANCE
# --------------------------------------------------

st.subheader("📊 Portfolio performance")

long = (
    curves.reset_index(names="Date")
    .melt(
        id_vars="Date",
        var_name="Strategy",
        value_name="Portfolio value",
    )
)

fig = px.line(
    long,
    x="Date",
    y="Portfolio value",
    color="Strategy",
    template="plotly_dark",
)

fig.update_layout(
    legend_title_text="",
    yaxis_title="Portfolio value (₹)",
    xaxis_title="",
)

st.plotly_chart(fig, width="stretch")


# --------------------------------------------------
# DRAWDOWN AND FINAL VALUE
# --------------------------------------------------

left, right = st.columns(2)

with left:

    st.subheader("Drawdown comparison")

    drawdowns = (
        curves.div(curves.cummax())
        .sub(1)
        .reset_index(names="Date")
    )

    dd_long = drawdowns.melt(
        id_vars="Date",
        var_name="Strategy",
        value_name="Drawdown",
    )

    fig_dd = px.line(
        dd_long,
        x="Date",
        y="Drawdown",
        color="Strategy",
        template="plotly_dark",
    )

    fig_dd.update_layout(
        yaxis_tickformat=".0%",
        legend_title_text="",
    )

    st.plotly_chart(fig_dd, width="stretch")


with right:

    st.subheader("Final portfolio value")

    final_values = (
        curves.iloc[-1]
        .sort_values(ascending=False)
        .rename("Value")
        .reset_index()
    )

    final_values.columns = ["Strategy", "Value"]

    fig_bar = px.bar(
        final_values,
        x="Strategy",
        y="Value",
        color="Strategy",
        template="plotly_dark",
    )

    st.plotly_chart(fig_bar, width="stretch")


# --------------------------------------------------
# STRATEGY DETAILS
# --------------------------------------------------

st.subheader("🔍 Strategy details")

selected = st.selectbox(
    "Choose a strategy",
    list(curves.columns),
)

st.line_chart(
    curves[selected],
    height=220,
)

trade_log = st.session_state.trades[selected]

st.write(
    f"Portfolio weight changes recorded: **{len(trade_log)}**"
)

if not trade_log.empty:

    st.dataframe(
        trade_log.sort_values(
            "Date",
            ascending=False,
        ),
        width="stretch",
        hide_index=True,
    )

else:
    st.write(
        "No rebalance trades were recorded for this strategy."
    )


# --------------------------------------------------
# SETTINGS USED IN THE LAST COMPETITION
# --------------------------------------------------

st.subheader("⚙️ Settings used in the last competition")

used_settings = st.session_state.strategy_settings_used

if used_settings:

    for name, settings in used_settings.items():

        with st.expander(f"{name} settings"):

            st.json(settings)


# --------------------------------------------------
# DOWNLOAD RESULTS
# --------------------------------------------------

st.subheader("📦 Download your competition results")

# Download daily portfolio values
csv = curves.to_csv().encode("utf-8")

st.download_button(
    "Download portfolio history (CSV)",
    csv,
    "portfolio_wars_results.csv",
    "text/csv",
)

# Download individual trades
saved_trades = st.session_state.trades or {}

trade_frames = []

for strategy_name, trade_log in saved_trades.items():
    if trade_log is not None and not trade_log.empty:
        frame = trade_log.copy()

        if "Strategy" not in frame.columns:
            frame["Strategy"] = strategy_name

        trade_frames.append(frame)

if trade_frames:
    all_trades = pd.concat(trade_frames, ignore_index=True)

    trade_csv = all_trades.to_csv(index=False).encode("utf-8")

    st.download_button(
        "Download trade history (CSV)",
        trade_csv,
        "portfolio_wars_trades.csv",
        "text/csv",
    )
else:
    st.info("No trades available yet.")

st.caption(
    "Prototype note: fundamentals are stored financial records "
    "from Yahoo Finance. Original publication dates are unavailable, "
    "so historical backtests are not fully point-in-time accurate."
)