import time
from datetime import datetime, timezone

import pandas as pd
import requests
import streamlit as st

BASE_URL = "https://api.elections.kalshi.com/trade-api/v2"
st.set_page_config(page_title="Kalshi Trading Dashboard", page_icon="📈", layout="wide")

st.title("📈 Kalshi Trading Dashboard")
st.caption("Market scanner + paper trading. Public market data only; no real orders are sent.")

# -------------------- Session state --------------------
if "paper_balance" not in st.session_state:
    st.session_state.paper_balance = 1000.00
if "paper_positions" not in st.session_state:
    st.session_state.paper_positions = []
if "paper_history" not in st.session_state:
    st.session_state.paper_history = []

# -------------------- Helpers --------------------
def as_float(value, default=0.0):
    try:
        return float(value) if value not in (None, "") else default
    except (TypeError, ValueError):
        return default

@st.cache_data(ttl=30, show_spinner=False)
def fetch_open_markets(max_pages: int):
    """Fetch open markets using cursor pagination; returns fetched rows and scan metadata."""
    rows = []
    cursor = None
    pages = 0
    session = requests.Session()

    while pages < max_pages:
        params = {"status": "open", "limit": 1000}
        if cursor:
            params["cursor"] = cursor

        response = session.get(f"{BASE_URL}/markets", params=params, timeout=30)
        response.raise_for_status()
        payload = response.json()
        batch = payload.get("markets", [])
        if not batch:
            break

        rows.extend(batch)
        pages += 1
        cursor = payload.get("cursor")
        if not cursor:
            break
        time.sleep(0.05)

    return rows, pages, bool(cursor)

def normalize_market(m):
    bid = as_float(m.get("yes_bid_dollars"))
    ask = as_float(m.get("yes_ask_dollars"))
    volume = as_float(m.get("volume_24h_fp"))
    oi = as_float(m.get("open_interest_fp"))
    spread = ask - bid if ask > 0 and bid > 0 and ask >= bid else None
    score = 0
    if spread is not None:
        if spread <= 0.01: score += 30
        elif spread <= 0.02: score += 20
        elif spread <= 0.03: score += 10
    if oi >= 1000: score += 20
    elif oi >= 500: score += 12
    if volume >= 5000: score += 30
    elif volume >= 1000: score += 20
    elif volume >= 100: score += 10
    if bid > 0 and ask > 0: score += 20

    return {
        "ticker": m.get("ticker", ""),
        "title": m.get("title", ""),
        "status": m.get("status", ""),
        "yes_bid": bid,
        "yes_ask": ask,
        "spread": spread,
        "volume_24h": volume,
        "open_interest": oi,
        "score": score,
        "close_time": m.get("close_time", ""),
    }

def fetch_orderbook(ticker):
    r = requests.get(f"{BASE_URL}/markets/{ticker}/orderbook", timeout=20)
    r.raise_for_status()
    payload = r.json()
    book = payload.get("orderbook_fp") or payload.get("orderbook") or {}
    yes_levels = book.get("yes_dollars") or []
    no_levels = book.get("no_dollars") or []
    return yes_levels, no_levels

# -------------------- Sidebar --------------------
st.sidebar.header("Controls")
max_pages = st.sidebar.number_input(
    "Maximum API pages per scan", min_value=1, max_value=1000, value=25, step=25,
    help="Each page can contain up to 1,000 markets. Increase gradually if needed."
)
st.sidebar.caption("A full exchange-wide scan may take time and may be subject to API limits.")
if st.sidebar.button("🔄 Scan open markets", use_container_width=True):
    st.cache_data.clear()
    st.rerun()

mode = st.sidebar.radio("Trading mode", ["Paper trading", "Live trading"])
if mode == "Live trading":
    st.sidebar.warning("Live order execution is not enabled in this build. No real orders can be placed.")
else:
    st.sidebar.success("Paper mode: virtual funds only.")

# -------------------- Fetch --------------------
try:
    with st.spinner("Loading Kalshi open markets..."):
        raw_markets, pages_used, more_pages = fetch_open_markets(int(max_pages))
    normalized = [normalize_market(m) for m in raw_markets if m.get("ticker")]
    df = pd.DataFrame(normalized)
    if not df.empty:
        df = df.drop_duplicates(subset=["ticker"]).copy()
        df = df[(df["status"] == "active") & (df["yes_bid"] > 0) & (df["yes_ask"] > 0)]
        df = df[df["yes_ask"] >= df["yes_bid"]]
        df = df.sort_values(["score", "volume_24h"], ascending=False)
except Exception as exc:
    st.error(f"Could not retrieve Kalshi markets: {exc}")
    st.info("Check your internet connection or try again later. The app does not need your API private key for public market data.")
    st.stop()

# -------------------- Summary --------------------
c1, c2, c3, c4 = st.columns(4)
c1.metric("Markets fetched", f"{len(raw_markets):,}")
c2.metric("Eligible active markets", f"{len(df):,}" if not df.empty else "0")
c3.metric("API pages used", f"{pages_used:,}")
c4.metric("More pages available", "Yes" if more_pages else "No")

if more_pages:
    st.warning("Scan reached the page limit. Increase 'Maximum API pages per scan' to fetch more markets. This is a partial scan, not proof that every market was retrieved.")
else:
    st.success("Pagination ended: the API returned no further cursor for this scan.")

st.caption(f"Last refreshed: {datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M:%S UTC')} · Public data refresh cache: 30 seconds")

# -------------------- Scanner table --------------------
st.subheader("🔎 Market scanner")
if df.empty:
    st.warning("No markets currently meet the basic bid/ask filter.")
else:
    search = st.text_input("Search by market title or ticker")
    view = df
    if search:
        mask = view["title"].str.contains(search, case=False, na=False) | view["ticker"].str.contains(search, case=False, na=False)
        view = view[mask]
    st.dataframe(
        view[["score", "title", "ticker", "yes_bid", "yes_ask", "spread", "volume_24h", "open_interest", "close_time"]].head(500),
        use_container_width=True,
        hide_index=True,
        column_config={
            "score": st.column_config.NumberColumn("Liquidity heuristic", help="A simple ranking heuristic, not a prediction or profitability score."),
            "yes_bid": st.column_config.NumberColumn("YES bid", format="%.3f"),
            "yes_ask": st.column_config.NumberColumn("YES ask", format="%.3f"),
            "spread": st.column_config.NumberColumn("Spread", format="%.3f"),
            "volume_24h": st.column_config.NumberColumn("24h volume (API field)", format="%.2f"),
            "open_interest": st.column_config.NumberColumn("Open interest (API field)", format="%.2f"),
        }
    )

# -------------------- Order book inspector --------------------
st.subheader("📚 Order book inspector")
if not df.empty:
    selected_ticker = st.selectbox("Choose a market", df["ticker"].head(200).tolist())
    if st.button("Load order book"):
        try:
            yes_levels, no_levels = fetch_orderbook(selected_ticker)
            left, right = st.columns(2)
            with left:
                st.markdown("**YES bids**")
                st.write(yes_levels[:10] if yes_levels else "No YES levels returned")
            with right:
                st.markdown("**NO bids**")
                st.write(no_levels[:10] if no_levels else "No NO levels returned")
            st.caption("Order book quantities/prices are displayed as returned by the API; verify the current exchange schema before using them for execution.")
        except Exception as exc:
            st.error(f"Order book request failed: {exc}")

# -------------------- Paper trading --------------------
st.divider()
st.subheader("🧪 Paper trading simulator")
a, b, c = st.columns(3)
a.metric("Virtual balance", f"${st.session_state.paper_balance:,.2f}")
b.metric("Open paper positions", len(st.session_state.paper_positions))
c.metric("Paper trades", len(st.session_state.paper_history))

if not df.empty:
    with st.form("paper_trade_form"):
        paper_ticker = st.selectbox("Market ticker", df["ticker"].head(200).tolist(), key="paper_ticker")
        market_row = df[df["ticker"] == paper_ticker].iloc[0]
        paper_side = st.selectbox("Side", ["YES", "NO"])
        suggested_price = float(market_row["yes_ask"] if paper_side == "YES" else max(0.01, 1 - market_row["yes_bid"]))
        paper_price = st.number_input("Assumed entry price per contract ($)", min_value=0.01, max_value=0.99, value=min(0.99, max(0.01, suggested_price)), step=0.01)
        paper_contracts = st.number_input("Contracts", min_value=1, max_value=100000, value=10, step=1)
        submitted = st.form_submit_button("Simulate paper BUY")
    if submitted:
        cost = float(paper_price) * int(paper_contracts)
        if cost > st.session_state.paper_balance:
            st.error("Insufficient virtual balance.")
        else:
            st.session_state.paper_balance -= cost
            trade = {
                "time_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                "ticker": paper_ticker,
                "side": paper_side,
                "contracts": int(paper_contracts),
                "entry_price": float(paper_price),
                "cost": cost,
            }
            st.session_state.paper_positions.append(trade.copy())
            st.session_state.paper_history.append(trade.copy())
            st.success(f"Paper BUY recorded: {paper_contracts} {paper_side} contracts for ${cost:.2f}.")
            st.rerun()

if st.session_state.paper_positions:
    st.markdown("**Open paper positions**")
    positions_df = pd.DataFrame(st.session_state.paper_positions)
    st.dataframe(positions_df, use_container_width=True, hide_index=True)
    if st.button("Close all paper positions at entry cost (reset positions)"):
        # This is an administrative reset, not a simulated market exit or realized P/L.
        refund = sum(p["cost"] for p in st.session_state.paper_positions)
        st.session_state.paper_balance += refund
        st.session_state.paper_positions = []
        st.info("Positions cleared and original virtual cost returned. No profit/loss was calculated.")
        st.rerun()

if st.session_state.paper_history:
    with st.expander("Paper trade history"):
        st.dataframe(pd.DataFrame(st.session_state.paper_history), use_container_width=True, hide_index=True)

st.warning("Important: This first build is a scanner and paper-entry prototype. The score is only a liquidity heuristic; it does not identify profitable trades. Paper entries do not simulate queue position, fees, partial fills, settlement, or real execution. Live trading is intentionally disabled.")
