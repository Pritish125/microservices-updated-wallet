"""
Streamlit UI - Interactive frontend for the Wallet microservices application.
"""
import os
import time
import requests
from datetime import datetime
from typing import Optional

import streamlit as st
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go

# ── Config ────────────────────────────────────────────────────────────────────

API_URL = os.getenv("API_GATEWAY_URL", "http://localhost:8000")

st.set_page_config(
    page_title="WalletOS",
    page_icon="💳",
    layout="wide",
    initial_sidebar_state="expanded",
)

# ── Custom CSS ────────────────────────────────────────────────────────────────

st.markdown("""
<style>
    @import url('https://fonts.googleapis.com/css2?family=Space+Mono:wght@400;700&family=DM+Sans:wght@300;400;500;600&display=swap');

    :root {
        --bg: #0a0a0f;
        --surface: #12121a;
        --border: #1e1e2e;
        --accent: #7c6af7;
        --accent2: #f7c66a;
        --success: #4ade80;
        --danger: #f87171;
        --text: #e2e2f0;
        --muted: #6b6b8a;
    }

    html, body, [data-testid="stAppViewContainer"] {
        background-color: var(--bg) !important;
        color: var(--text) !important;
    }

    [data-testid="stSidebar"] {
        background-color: var(--surface) !important;
        border-right: 1px solid var(--border);
    }

    h1, h2, h3 { font-family: 'Space Mono', monospace !important; }
    p, label, div { font-family: 'DM Sans', sans-serif !important; }

    .metric-card {
        background: var(--surface);
        border: 1px solid var(--border);
        border-radius: 12px;
        padding: 20px 24px;
        margin-bottom: 12px;
    }
    .metric-card .label {
        font-family: 'Space Mono', monospace;
        font-size: 11px;
        color: var(--muted);
        letter-spacing: 1.5px;
        text-transform: uppercase;
        margin-bottom: 6px;
    }
    .metric-card .value {
        font-family: 'Space Mono', monospace;
        font-size: 28px;
        font-weight: 700;
        color: var(--accent);
    }
    .metric-card .sub {
        font-size: 12px;
        color: var(--muted);
        margin-top: 4px;
    }

    .wallet-card {
        background: linear-gradient(135deg, #1a1a2e 0%, #16213e 100%);
        border: 1px solid var(--accent);
        border-radius: 16px;
        padding: 24px;
        margin-bottom: 12px;
        position: relative;
        overflow: hidden;
    }
    .wallet-card::before {
        content: '◈';
        position: absolute;
        right: 20px;
        top: 16px;
        font-size: 40px;
        color: var(--accent);
        opacity: 0.3;
    }
    .wallet-name { font-family: 'Space Mono', monospace; font-size: 16px; font-weight: 700; margin-bottom: 4px; }
    .wallet-email { font-size: 13px; color: var(--muted); margin-bottom: 16px; }
    .wallet-balance { font-family: 'Space Mono', monospace; font-size: 32px; font-weight: 700; color: var(--accent2); }
    .wallet-currency { font-size: 14px; color: var(--muted); }
    .wallet-id { font-family: 'Space Mono', monospace; font-size: 10px; color: var(--muted); margin-top: 12px; }

    .txn-badge {
        display: inline-block;
        padding: 2px 10px;
        border-radius: 20px;
        font-size: 11px;
        font-family: 'Space Mono', monospace;
        font-weight: 700;
        letter-spacing: 0.5px;
    }
    .txn-deposit { background: rgba(74,222,128,0.15); color: #4ade80; border: 1px solid rgba(74,222,128,0.3); }
    .txn-withdrawal { background: rgba(248,113,113,0.15); color: #f87171; border: 1px solid rgba(248,113,113,0.3); }
    .txn-transfer_in { background: rgba(124,106,247,0.15); color: #a78bfa; border: 1px solid rgba(124,106,247,0.3); }
    .txn-transfer_out { background: rgba(251,191,36,0.15); color: #fbbf24; border: 1px solid rgba(251,191,36,0.3); }

    .stButton > button {
        font-family: 'Space Mono', monospace !important;
        background: var(--accent) !important;
        color: white !important;
        border: none !important;
        border-radius: 8px !important;
        font-weight: 700 !important;
        letter-spacing: 0.5px !important;
        transition: opacity 0.2s !important;
    }
    .stButton > button:hover { opacity: 0.85 !important; }

    .stTextInput > div > div > input,
    .stNumberInput > div > div > input,
    .stSelectbox > div > div {
        background-color: var(--surface) !important;
        border: 1px solid var(--border) !important;
        border-radius: 8px !important;
        color: var(--text) !important;
        font-family: 'DM Sans', sans-serif !important;
    }

    .status-dot {
        display: inline-block;
        width: 8px; height: 8px;
        border-radius: 50%;
        margin-right: 6px;
    }
    .status-online { background: #4ade80; box-shadow: 0 0 8px #4ade80; }
    .status-offline { background: #f87171; }

    [data-testid="stSuccess"], [data-testid="stError"], [data-testid="stInfo"] {
        border-radius: 10px !important;
        font-family: 'Space Mono', monospace !important;
        font-size: 13px !important;
    }

    .sidebar-header {
        font-family: 'Space Mono', monospace;
        font-size: 20px;
        font-weight: 700;
        color: var(--accent);
        padding: 8px 0 20px 0;
        border-bottom: 1px solid var(--border);
        margin-bottom: 20px;
    }

    div[data-testid="stDataFrame"] { border-radius: 10px; overflow: hidden; }

    .stTabs [data-baseweb="tab"] {
        font-family: 'Space Mono', monospace !important;
        font-size: 13px !important;
    }
</style>
""", unsafe_allow_html=True)

# ── API Helpers ───────────────────────────────────────────────────────────────

def api_get(path: str, params: dict = None):
    try:
        r = requests.get(f"{API_URL}{path}", params=params, timeout=10)
        return r.json(), r.status_code
    except requests.exceptions.ConnectionError:
        return {"detail": "Cannot connect to API Gateway. Is Docker running?"}, 503

def api_post(path: str, body: dict):
    try:
        r = requests.post(f"{API_URL}{path}", json=body, timeout=10)
        return r.json(), r.status_code
    except requests.exceptions.ConnectionError:
        return {"detail": "Cannot connect to API Gateway. Is Docker running?"}, 503

def api_patch(path: str, body: dict):
    try:
        r = requests.patch(f"{API_URL}{path}", json=body, timeout=10)
        return r.json(), r.status_code
    except requests.exceptions.ConnectionError:
        return {"detail": "Cannot connect to API Gateway."}, 503

def fmt_currency(amount: float, currency: str = "USD") -> str:
    symbols = {"USD": "$", "EUR": "€", "GBP": "£", "INR": "₹"}
    sym = symbols.get(currency, currency + " ")
    return f"{sym}{amount:,.2f}"

def fmt_time(ts_str: str) -> str:
    try:
        dt = datetime.fromisoformat(ts_str.replace("Z", "+00:00"))
        return dt.strftime("%b %d, %Y  %H:%M")
    except:
        return ts_str

# ── Sidebar ───────────────────────────────────────────────────────────────────

with st.sidebar:
    st.markdown('<div class="sidebar-header">◈ WalletOS</div>', unsafe_allow_html=True)

    health_data, health_status = api_get("/health")
    if health_status == 200:
        st.markdown('<span class="status-dot status-online"></span>**All services online**', unsafe_allow_html=True)
        with st.expander("Service Status"):
            services = health_data.get("services", {})
            for svc, info in services.items():
                status = info.get("status", "unknown")
                dot = "status-online" if status == "healthy" else "status-offline"
                st.markdown(f'<span class="status-dot {dot}"></span>`{svc}` — {status}', unsafe_allow_html=True)
    else:
        st.markdown('<span class="status-dot status-offline"></span>**Services offline**', unsafe_allow_html=True)
        st.caption("Start with: `docker-compose up`")

    st.markdown("---")
    page = st.radio(
        "Navigation",
        ["🏠 Dashboard", "👤 Create Wallet", "💰 Deposit", "💸 Withdraw", "🔄 Transfer", "📋 Transactions"],
        label_visibility="collapsed"
    )

    st.markdown("---")
    st.caption("Microservices Architecture")
    st.caption("FastAPI · PostgreSQL · Docker")

# ── Pages ─────────────────────────────────────────────────────────────────────

# ── Dashboard ─────────────────────────────────────────────────────────────────
if page == "🏠 Dashboard":
    st.title("Dashboard")

    wallets_data, wstatus = api_get("/wallets")
    txns_data, tstatus = api_get("/transactions", {"limit": 100})

    if wstatus != 200:
        st.error(f"Could not load wallets: {wallets_data.get('detail', 'Unknown error')}")
        st.stop()

    wallets = wallets_data if isinstance(wallets_data, list) else []
    txns = txns_data if isinstance(txns_data, list) else []

    total_balance = sum(w["balance"] for w in wallets)
    total_wallets = len(wallets)
    total_txns = len(txns)

    # KPI row
    c1, c2, c3, c4 = st.columns(4)
    with c1:
        st.markdown(f"""
        <div class="metric-card">
            <div class="label">Total Balance</div>
            <div class="value">${total_balance:,.2f}</div>
            <div class="sub">Across all wallets</div>
        </div>""", unsafe_allow_html=True)
    with c2:
        st.markdown(f"""
        <div class="metric-card">
            <div class="label">Active Wallets</div>
            <div class="value">{total_wallets}</div>
            <div class="sub">Registered accounts</div>
        </div>""", unsafe_allow_html=True)
    with c3:
        total_deposited = sum(t["amount"] for t in txns if t["transaction_type"] == "deposit")
        st.markdown(f"""
        <div class="metric-card">
            <div class="label">Total Deposited</div>
            <div class="value">${total_deposited:,.2f}</div>
            <div class="sub">All-time deposits</div>
        </div>""", unsafe_allow_html=True)
    with c4:
        st.markdown(f"""
        <div class="metric-card">
            <div class="label">Transactions</div>
            <div class="value">{total_txns}</div>
            <div class="sub">Last 100 records</div>
        </div>""", unsafe_allow_html=True)

    # Charts row
    if txns:
        col_left, col_right = st.columns([1.6, 1])

        with col_left:
            st.subheader("Transaction Volume")
            df_txns = pd.DataFrame(txns)
            df_txns["created_at"] = pd.to_datetime(df_txns["created_at"])
            df_txns["date"] = df_txns["created_at"].dt.date
            volume = df_txns.groupby(["date", "transaction_type"])["amount"].sum().reset_index()
            color_map = {
                "deposit": "#4ade80", "withdrawal": "#f87171",
                "transfer_in": "#a78bfa", "transfer_out": "#fbbf24"
            }
            fig = px.bar(
                volume, x="date", y="amount", color="transaction_type",
                color_discrete_map=color_map, barmode="group",
                template="plotly_dark"
            )
            fig.update_layout(
                paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
                legend_title_text="", margin=dict(l=0, r=0, t=20, b=0),
                font_family="Space Mono",
            )
            st.plotly_chart(fig, use_container_width=True)

        with col_right:
            st.subheader("By Type")
            type_counts = df_txns["transaction_type"].value_counts()
            fig2 = go.Figure(go.Pie(
                labels=type_counts.index,
                values=type_counts.values,
                hole=0.6,
                marker_colors=["#4ade80", "#f87171", "#a78bfa", "#fbbf24"],
            ))
            fig2.update_layout(
                paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
                margin=dict(l=0, r=0, t=20, b=0),
                showlegend=True, legend=dict(font=dict(family="Space Mono", size=11)),
                font_family="Space Mono",
            )
            st.plotly_chart(fig2, use_container_width=True)

    # Wallets list
    st.subheader("All Wallets")
    if not wallets:
        st.info("No wallets yet. Create one from the sidebar.")
    else:
        cols = st.columns(min(len(wallets), 3))
        for i, w in enumerate(wallets[:6]):
            with cols[i % 3]:
                st.markdown(f"""
                <div class="wallet-card">
                    <div class="wallet-name">{w['owner_name']}</div>
                    <div class="wallet-email">{w['email']}</div>
                    <div class="wallet-balance">{fmt_currency(w['balance'], w['currency'])}</div>
                    <div class="wallet-currency">{w['currency']} · {w['status'].upper()}</div>
                    <div class="wallet-id">ID: {w['wallet_id'][:18]}…</div>
                </div>
                """, unsafe_allow_html=True)

# ── Create Wallet ─────────────────────────────────────────────────────────────
elif page == "👤 Create Wallet":
    st.title("Create Wallet")
    st.caption("Register a new digital wallet account.")

    with st.form("create_wallet_form"):
        col1, col2 = st.columns(2)
        with col1:
            name = st.text_input("Full Name", placeholder="Alice Johnson")
            email = st.text_input("Email Address", placeholder="alice@example.com")
        with col2:
            currency = st.selectbox("Currency", ["USD", "EUR", "GBP", "INR"])
            initial_balance = st.number_input("Initial Balance", min_value=0.0, value=0.0, step=10.0)

        submitted = st.form_submit_button("Create Wallet →", use_container_width=True)

    if submitted:
        if not name or not email:
            st.error("Name and email are required.")
        else:
            with st.spinner("Creating wallet..."):
                data, status = api_post("/wallets", {
                    "owner_name": name,
                    "email": email,
                    "currency": currency,
                    "initial_balance": initial_balance,
                })
            if status == 201:
                st.success("✓ Wallet created successfully!")
                st.markdown(f"""
                <div class="wallet-card">
                    <div class="wallet-name">{data['owner_name']}</div>
                    <div class="wallet-email">{data['email']}</div>
                    <div class="wallet-balance">{fmt_currency(data['balance'], data['currency'])}</div>
                    <div class="wallet-currency">{data['currency']}</div>
                    <div class="wallet-id">Wallet ID: {data['wallet_id']}</div>
                </div>
                """, unsafe_allow_html=True)
            else:
                st.error(f"Error: {data.get('detail', 'Unknown error')}")

# ── Deposit ───────────────────────────────────────────────────────────────────
elif page == "💰 Deposit":
    st.title("Deposit Funds")

    wallets_data, wstatus = api_get("/wallets")
    wallets = wallets_data if wstatus == 200 and isinstance(wallets_data, list) else []

    if not wallets:
        st.warning("No wallets found. Create a wallet first.")
    else:
        wallet_options = {f"{w['owner_name']} — {w['email']} ({fmt_currency(w['balance'], w['currency'])})": w["wallet_id"] for w in wallets}

        with st.form("deposit_form"):
            selected = st.selectbox("Select Wallet", list(wallet_options.keys()))
            amount = st.number_input("Deposit Amount", min_value=0.01, value=100.0, step=50.0)
            description = st.text_input("Description (optional)", placeholder="Salary, refund, gift...")
            submitted = st.form_submit_button("Deposit →", use_container_width=True)

        if submitted:
            wallet_id = wallet_options[selected]
            with st.spinner("Processing deposit..."):
                data, status = api_post("/transactions/deposit", {
                    "wallet_id": wallet_id,
                    "amount": amount,
                    "description": description or "Deposit",
                })
            if status == 201:
                st.success(f"✓ Deposited {fmt_currency(amount)} successfully!")
                st.json(data)
            else:
                st.error(f"Error: {data.get('detail', 'Unknown error')}")

# ── Withdraw ──────────────────────────────────────────────────────────────────
elif page == "💸 Withdraw":
    st.title("Withdraw Funds")

    wallets_data, wstatus = api_get("/wallets")
    wallets = wallets_data if wstatus == 200 and isinstance(wallets_data, list) else []

    if not wallets:
        st.warning("No wallets found. Create a wallet first.")
    else:
        wallet_options = {f"{w['owner_name']} — {w['email']} ({fmt_currency(w['balance'], w['currency'])})": w for w in wallets}

        with st.form("withdraw_form"):
            selected = st.selectbox("Select Wallet", list(wallet_options.keys()))
            w = wallet_options[selected]
            st.info(f"Available balance: **{fmt_currency(w['balance'], w['currency'])}**")
            amount = st.number_input("Withdrawal Amount", min_value=0.01, max_value=float(w["balance"]) or 0.01, value=min(50.0, float(w["balance"])), step=10.0)
            description = st.text_input("Description (optional)", placeholder="Rent, groceries, bills...")
            submitted = st.form_submit_button("Withdraw →", use_container_width=True)

        if submitted:
            with st.spinner("Processing withdrawal..."):
                data, status = api_post("/transactions/withdraw", {
                    "wallet_id": w["wallet_id"],
                    "amount": amount,
                    "description": description or "Withdrawal",
                })
            if status == 201:
                st.success(f"✓ Withdrew {fmt_currency(amount)} successfully!")
                st.json(data)
            else:
                st.error(f"Error: {data.get('detail', 'Unknown error')}")

# ── Transfer ──────────────────────────────────────────────────────────────────
elif page == "🔄 Transfer":
    st.title("Transfer Funds")

    wallets_data, wstatus = api_get("/wallets")
    wallets = wallets_data if wstatus == 200 and isinstance(wallets_data, list) else []

    if len(wallets) < 2:
        st.warning("You need at least 2 wallets to make a transfer.")
    else:
        wallet_map = {f"{w['owner_name']} ({fmt_currency(w['balance'], w['currency'])})": w for w in wallets}
        names = list(wallet_map.keys())

        with st.form("transfer_form"):
            col1, col2 = st.columns(2)
            with col1:
                from_selected = st.selectbox("From Wallet", names, key="from")
            with col2:
                to_options = [n for n in names if n != from_selected]
                to_selected = st.selectbox("To Wallet", to_options, key="to")

            from_w = wallet_map[from_selected]
            st.info(f"Sending from **{from_w['owner_name']}** — available: {fmt_currency(from_w['balance'], from_w['currency'])}")
            amount = st.number_input("Transfer Amount", min_value=0.01, max_value=float(from_w["balance"]) or 0.01, value=min(100.0, float(from_w["balance"])), step=10.0)
            description = st.text_input("Description (optional)", placeholder="Shared expense, loan repayment...")
            submitted = st.form_submit_button("Transfer →", use_container_width=True)

        if submitted:
            to_w = wallet_map[to_selected]
            with st.spinner("Processing transfer..."):
                data, status = api_post("/transactions/transfer", {
                    "from_wallet_id": from_w["wallet_id"],
                    "to_wallet_id": to_w["wallet_id"],
                    "amount": amount,
                    "description": description or "Transfer",
                })
            if status == 201:
                st.success(f"✓ Transferred {fmt_currency(amount)} from {from_w['owner_name']} to {to_w['owner_name']}!")
            else:
                st.error(f"Error: {data.get('detail', 'Unknown error')}")

# ── Transactions ──────────────────────────────────────────────────────────────
elif page == "📋 Transactions":
    st.title("Transaction History")

    wallets_data, _ = api_get("/wallets")
    wallets = wallets_data if isinstance(wallets_data, list) else []

    col_filter, col_limit = st.columns([3, 1])
    with col_filter:
        filter_options = {"All Wallets": None}
        filter_options.update({f"{w['owner_name']} ({w['email']})": w["wallet_id"] for w in wallets})
        filter_selected = st.selectbox("Filter by Wallet", list(filter_options.keys()))
    with col_limit:
        limit = st.selectbox("Show", [25, 50, 100, 200], index=1)

    params = {"limit": limit}
    wallet_id_filter = filter_options[filter_selected]
    if wallet_id_filter:
        params["wallet_id"] = wallet_id_filter

    txns_data, tstatus = api_get("/transactions", params)
    txns = txns_data if tstatus == 200 and isinstance(txns_data, list) else []

    if wallet_id_filter:
        summary_data, _ = api_get(f"/transactions/summary/{wallet_id_filter}")
        if isinstance(summary_data, dict) and "total_transactions" in summary_data:
            c1, c2, c3, c4 = st.columns(4)
            c1.metric("Total Txns", summary_data["total_transactions"])
            c2.metric("Deposited", f"${summary_data['total_deposits']:,.2f}")
            c3.metric("Withdrawn", f"${summary_data['total_withdrawals']:,.2f}")
            c4.metric("Net Transfers In", f"${summary_data['total_transfers_in'] - summary_data['total_transfers_out']:,.2f}")

    st.markdown("---")

    if not txns:
        st.info("No transactions found.")
    else:
        # Build table
        rows = []
        for t in txns:
            type_label = t["transaction_type"].replace("_", " ").title()
            sign = "+" if t["transaction_type"] in ("deposit", "transfer_in") else "-"
            rows.append({
                "Date": fmt_time(str(t["created_at"])),
                "Type": type_label,
                "Amount": f"{sign}${t['amount']:,.2f}",
                "Balance After": f"${t['balance_after']:,.2f}",
                "Description": t.get("description", ""),
                "Txn ID": t["transaction_id"][:12] + "…",
            })

        df = pd.DataFrame(rows)
        st.dataframe(df, use_container_width=True, hide_index=True)
        st.caption(f"Showing {len(txns)} transactions")
