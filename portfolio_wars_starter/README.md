# Portfolio Wars — India Edition

A beginner-friendly local prototype of a five-strategy investment competition.

## What this version does
- Downloads adjusted historical prices for a starter basket of NSE-listed shares using Yahoo Finance via `yfinance`.
- Runs five transparent, rules-based portfolio strategies with the same starting capital and market data.
- Rebalances monthly and applies an illustrative transaction-cost assumption.
- Compares CAGR, total return, annualised volatility, Sharpe ratio and maximum drawdown.
- Includes an illustrative crash stress toggle.

## Important limitations
- This is an educational simulation, not investment advice.
- Yahoo Finance data availability, quality and terms can change. Do not treat it as an exchange-grade data feed.
- Value and Growth use company fundamentals retrieved from Yahoo Finance when available. Missing fields are treated neutrally and shown in the app.
- The initial universe is a fixed list, not historical point-in-time Nifty 50 membership. Results therefore have survivorship and selection bias.
- The crash toggle is a hypothetical shock applied to the selected period, not a reconstruction of a real crisis.
- The AI strategy in this starter version is an explainable multi-factor rules-based placeholder. No paid AI API is needed yet.
- Taxes, dividends beyond adjusted-price treatment, market impact, liquidity constraints and exact exchange execution mechanics are not fully modelled.

## Run on Windows
1. Install Python 3.11 or newer and VS Code.
2. Extract this ZIP file.
3. In VS Code, choose **File → Open Folder** and open the extracted `portfolio_wars` folder.
4. Open **Terminal → New Terminal**.
5. Run:

   ```powershell
   python -m venv .venv
   .\.venv\Scripts\Activate.ps1
   pip install -r requirements.txt
   streamlit run app.py
   ```

6. A browser tab should open with Portfolio Wars. If it does not, copy the local URL shown in the terminal (usually http://localhost:8501) into your browser.

If PowerShell blocks activation, run this in the terminal instead:
```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m streamlit run app.py
```

## Project structure
- `app.py` — dashboard and controls
- `portfolio_wars/data.py` — market data download and fundamentals
- `portfolio_wars/engine.py` — backtest and portfolio accounting
- `portfolio_wars/strategies.py` — five strategy decision rules
- `portfolio_wars/metrics.py` — performance statistics

## Next development milestones
1. Validate the first backtest and fix any data issues.
2. Add richer stock universe and point-in-time constituents.
3. Add trade log, holdings, scenario builder and saved competitions.
4. Add an actual LLM-powered AI manager with constrained structured outputs.
5. Improve execution assumptions and test coverage.
