# NSE Pulse — Automated Indian Stock Market Pre-Market Brief

A zero-backend, auto-updating Indian stock market dashboard hosted for free on **GitHub Pages** and refreshed automatically every weekday at **08:45 AM IST** via **GitHub Actions**.

## What's Inside
- `index.html` — The complete responsive web app (Pre-Market Brief, News Catalysts, Intraday Stocks, Risk/Position Calculator). Automatically fetches `data.json` on load.
- `data.json` — Live data feed updated every morning by GitHub Actions.
- `scripts/fetch_market_data.py` — Free Python script (uses Yahoo Finance + Indian market RSS feeds; no API keys required) to refresh Nifty 50, Sensex, Bank Nifty, India VIX, USD/INR, Brent Crude, classic Nifty pivots, top 10 intraday momentum movers, and news catalysts.
- `.github/workflows/update-market-brief.yml` — Scheduled workflow (`15 3 * * 1-5` = 08:45 AM IST, Mon–Fri) + manual 1-click trigger.

## Deploy in 4 Steps (Free)
1. **Create a GitHub Repository:** Go to [github.com/new](https://github.com/new), name it `nse-pulse` (Public), and upload all files from this folder (including the hidden `.github/workflows/update-market-brief.yml` file).
2. **Enable GitHub Pages:** Open **Settings → Pages**, set **Source** to `Deploy from a branch`, choose `main` and `/ (root)`, then click **Save**. Your live URL will appear at `https://<your-username>.github.io/nse-pulse/`.
3. **Allow Actions to Commit Updates:** Open **Settings → Actions → General → Workflow permissions**, select **Read and write permissions**, and click **Save**.
4. **Run Your First Auto-Update:** Go to the **Actions** tab → click **Update NSE Pre-Market Brief** → click **Run workflow**. Within ~30 seconds, `data.json` will refresh with the latest market data and your live site will update automatically.
