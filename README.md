# Kalshi Trading Dashboard (starter build)

This is a Streamlit website starter for public Kalshi market scanning and paper-trade entry simulation.

## Run locally
1. Install Python 3.10+.
2. In a terminal, run:
   ```bash
   pip install -r requirements.txt
   streamlit run app.py
   ```
3. Open the local URL shown by Streamlit.

## Deploy
You can deploy this repository using Streamlit Community Cloud:
1. Create a GitHub repository.
2. Upload `app.py` and `requirements.txt`.
3. In Streamlit Community Cloud, create an app from that repository and select `app.py`.

## Current limitations
- Uses public market-data endpoints; no Kalshi API key is required for the scanner.
- Scans with cursor pagination up to the configured page limit. If the limit is reached, the result is explicitly marked as partial.
- Refreshes cached market data every 30 seconds.
- Ranking is a simple liquidity heuristic, not an AI prediction or profitability guarantee.
- Paper trading is a basic virtual entry log. It does not simulate fees, order queue, partial fills, exits, or settlement P/L.
- Live trading is deliberately disabled. Before enabling it, implement secure server-side credential storage, signed authenticated requests, order validation, position reconciliation, risk limits, explicit confirmation, and testing.
- Do not put private keys or bot tokens in source code or a public GitHub repository.
