"""
Transaction Service - Records and retrieves transaction history.
Communicates with Wallet Service for balance updates.
"""
import uuid
import logging
from datetime import datetime
from decimal import Decimal
from typing import Optional

import asyncpg
import httpx
from fastapi import FastAPI, HTTPException, Depends, Query
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field
import os

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

app = FastAPI(
    title="Transaction Service",
    description="Microservice for transaction management",
    version="1.0.0"
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

DATABASE_URL = os.getenv("DATABASE_URL", "postgresql://walletuser:walletpass@localhost:5432/walletdb")
WALLET_SERVICE_URL = os.getenv("WALLET_SERVICE_URL", "http://localhost:8001")

_pool: Optional[asyncpg.Pool] = None

async def get_pool() -> asyncpg.Pool:
    global _pool
    if _pool is None:
        _pool = await asyncpg.create_pool(DATABASE_URL, min_size=2, max_size=10)
    return _pool

async def get_conn():
    pool = await get_pool()
    async with pool.acquire() as conn:
        yield conn

# ── Models ────────────────────────────────────────────────────────────────────

class DepositRequest(BaseModel):
    wallet_id: str
    amount: float = Field(..., gt=0)
    description: Optional[str] = "Deposit"

class WithdrawRequest(BaseModel):
    wallet_id: str
    amount: float = Field(..., gt=0)
    description: Optional[str] = "Withdrawal"

class TransferRequest(BaseModel):
    from_wallet_id: str
    to_wallet_id: str
    amount: float = Field(..., gt=0)
    description: Optional[str] = "Transfer"

class TransactionResponse(BaseModel):
    transaction_id: str
    wallet_id: str
    transaction_type: str
    amount: float
    balance_before: float
    balance_after: float
    description: Optional[str]
    related_wallet_id: Optional[str]
    status: str
    created_at: datetime

# ── Startup / Shutdown ────────────────────────────────────────────────────────

@app.on_event("startup")
async def startup():
    await get_pool()
    logger.info("Transaction Service started.")

@app.on_event("shutdown")
async def shutdown():
    global _pool
    if _pool:
        await _pool.close()

# ── Health ────────────────────────────────────────────────────────────────────

@app.get("/health")
async def health():
    return {"service": "transaction-service", "status": "healthy", "timestamp": datetime.utcnow()}

# ── Transaction Endpoints ─────────────────────────────────────────────────────

@app.post("/transactions/deposit", response_model=TransactionResponse, status_code=201)
async def deposit(req: DepositRequest, conn=Depends(get_conn)):
    balance_before = await _get_balance(req.wallet_id)
    await _call_wallet_service(f"/wallets/{req.wallet_id}/deposit", {"amount": req.amount})
    balance_after = balance_before + req.amount
    return await _record_transaction(
        conn, req.wallet_id, "deposit", req.amount,
        balance_before, balance_after, req.description
    )


@app.post("/transactions/withdraw", response_model=TransactionResponse, status_code=201)
async def withdraw(req: WithdrawRequest, conn=Depends(get_conn)):
    balance_before = await _get_balance(req.wallet_id)
    await _call_wallet_service(f"/wallets/{req.wallet_id}/withdraw", {"amount": req.amount})
    balance_after = balance_before - req.amount
    return await _record_transaction(
        conn, req.wallet_id, "withdrawal", req.amount,
        balance_before, balance_after, req.description
    )


@app.post("/transactions/transfer", status_code=201)
async def transfer(req: TransferRequest, conn=Depends(get_conn)):
    if req.from_wallet_id == req.to_wallet_id:
        raise HTTPException(status_code=400, detail="Cannot transfer to the same wallet.")

    from_balance_before = await _get_balance(req.from_wallet_id)
    to_balance_before = await _get_balance(req.to_wallet_id)

    # Withdraw from source
    await _call_wallet_service(
        f"/wallets/{req.from_wallet_id}/withdraw", {"amount": req.amount}
    )
    # Deposit to destination
    await _call_wallet_service(
        f"/wallets/{req.to_wallet_id}/deposit", {"amount": req.amount}
    )

    from_balance_after = from_balance_before - req.amount
    to_balance_after = to_balance_before + req.amount

    txn_out = await _record_transaction(
        conn, req.from_wallet_id, "transfer_out", req.amount,
        from_balance_before, from_balance_after,
        req.description or "Transfer out", related_wallet_id=req.to_wallet_id
    )
    txn_in = await _record_transaction(
        conn, req.to_wallet_id, "transfer_in", req.amount,
        to_balance_before, to_balance_after,
        req.description or "Transfer in", related_wallet_id=req.from_wallet_id
    )
    return {"transfer_out": txn_out, "transfer_in": txn_in}


@app.get("/transactions", response_model=list[TransactionResponse])
async def list_transactions(
    wallet_id: Optional[str] = Query(None),
    limit: int = Query(50, ge=1, le=200),
    conn=Depends(get_conn)
):
    if wallet_id:
        rows = await conn.fetch(
            "SELECT * FROM transactions WHERE wallet_id = $1 ORDER BY created_at DESC LIMIT $2",
            wallet_id, limit
        )
    else:
        rows = await conn.fetch(
            "SELECT * FROM transactions ORDER BY created_at DESC LIMIT $1", limit
        )
    return [_row_to_txn(r) for r in rows]


@app.get("/transactions/{transaction_id}", response_model=TransactionResponse)
async def get_transaction(transaction_id: str, conn=Depends(get_conn)):
    row = await conn.fetchrow(
        "SELECT * FROM transactions WHERE transaction_id = $1", transaction_id
    )
    if not row:
        raise HTTPException(status_code=404, detail="Transaction not found.")
    return _row_to_txn(row)


@app.get("/transactions/summary/{wallet_id}")
async def transaction_summary(wallet_id: str, conn=Depends(get_conn)):
    row = await conn.fetchrow(
        """
        SELECT
            COUNT(*) AS total_transactions,
            SUM(CASE WHEN transaction_type = 'deposit' THEN amount ELSE 0 END) AS total_deposits,
            SUM(CASE WHEN transaction_type = 'withdrawal' THEN amount ELSE 0 END) AS total_withdrawals,
            SUM(CASE WHEN transaction_type = 'transfer_in' THEN amount ELSE 0 END) AS total_transfers_in,
            SUM(CASE WHEN transaction_type = 'transfer_out' THEN amount ELSE 0 END) AS total_transfers_out
        FROM transactions WHERE wallet_id = $1
        """,
        wallet_id
    )
    return {
        "wallet_id": wallet_id,
        "total_transactions": row["total_transactions"],
        "total_deposits": float(row["total_deposits"] or 0),
        "total_withdrawals": float(row["total_withdrawals"] or 0),
        "total_transfers_in": float(row["total_transfers_in"] or 0),
        "total_transfers_out": float(row["total_transfers_out"] or 0),
    }

# ── Internal helpers ──────────────────────────────────────────────────────────

async def _get_balance(wallet_id: str) -> float:
    async with httpx.AsyncClient() as client:
        resp = await client.get(f"{WALLET_SERVICE_URL}/wallets/{wallet_id}/balance", timeout=10)
        if resp.status_code == 404:
            raise HTTPException(status_code=404, detail=f"Wallet {wallet_id} not found.")
        resp.raise_for_status()
        return resp.json()["balance"]


async def _call_wallet_service(path: str, data: dict):
    async with httpx.AsyncClient() as client:
        resp = await client.patch(f"{WALLET_SERVICE_URL}{path}", json=data, timeout=10)
        if resp.status_code == 422:
            raise HTTPException(status_code=422, detail=resp.json().get("detail", "Operation failed."))
        resp.raise_for_status()
        return resp.json()


async def _record_transaction(
    conn, wallet_id: str, txn_type: str, amount: float,
    balance_before: float, balance_after: float,
    description: Optional[str], related_wallet_id: Optional[str] = None
) -> dict:
    txn_id = str(uuid.uuid4())
    row = await conn.fetchrow(
        """
        INSERT INTO transactions
            (transaction_id, wallet_id, transaction_type, amount, balance_before, balance_after, description, related_wallet_id)
        VALUES ($1, $2, $3, $4, $5, $6, $7, $8)
        RETURNING *
        """,
        txn_id, wallet_id, txn_type, Decimal(str(amount)),
        Decimal(str(balance_before)), Decimal(str(balance_after)),
        description, related_wallet_id
    )
    return _row_to_txn(row)


def _row_to_txn(row) -> dict:
    return {
        "transaction_id": row["transaction_id"],
        "wallet_id": row["wallet_id"],
        "transaction_type": row["transaction_type"],
        "amount": float(row["amount"]),
        "balance_before": float(row["balance_before"]),
        "balance_after": float(row["balance_after"]),
        "description": row["description"],
        "related_wallet_id": row["related_wallet_id"],
        "status": row["status"],
        "created_at": row["created_at"],
    }
