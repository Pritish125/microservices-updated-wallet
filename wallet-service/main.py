"""
Wallet Service - Manages wallet creation, balance, and wallet operations.
"""
import uuid
import logging
from datetime import datetime
from decimal import Decimal
from typing import Optional

import asyncpg
from fastapi import FastAPI, HTTPException, Depends
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, EmailStr, Field
import os

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

app = FastAPI(
    title="Wallet Service",
    description="Microservice for wallet management",
    version="1.0.0"
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

DATABASE_URL = os.getenv("DATABASE_URL", "postgresql://walletuser:walletpass@localhost:5432/walletdb")

# ── Database pool ─────────────────────────────────────────────────────────────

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

class WalletCreate(BaseModel):
    owner_name: str = Field(..., min_length=2, max_length=255)
    email: EmailStr
    currency: str = Field(default="USD", max_length=10)
    initial_balance: float = Field(default=0.0, ge=0)

class WalletResponse(BaseModel):
    wallet_id: str
    owner_name: str
    email: str
    balance: float
    currency: str
    status: str
    created_at: datetime
    updated_at: datetime

class BalanceUpdate(BaseModel):
    amount: float
    description: Optional[str] = None

# ── Startup / Shutdown ────────────────────────────────────────────────────────

@app.on_event("startup")
async def startup():
    await get_pool()
    logger.info("Wallet Service started, DB pool ready.")

@app.on_event("shutdown")
async def shutdown():
    global _pool
    if _pool:
        await _pool.close()

# ── Health ────────────────────────────────────────────────────────────────────

@app.get("/health")
async def health():
    return {"service": "wallet-service", "status": "healthy", "timestamp": datetime.utcnow()}

# ── Wallet CRUD ───────────────────────────────────────────────────────────────

@app.post("/wallets", response_model=WalletResponse, status_code=201)
async def create_wallet(payload: WalletCreate, conn=Depends(get_conn)):
    wallet_id = str(uuid.uuid4())
    try:
        row = await conn.fetchrow(
            """
            INSERT INTO wallets (wallet_id, owner_name, email, balance, currency)
            VALUES ($1, $2, $3, $4, $5)
            RETURNING *
            """,
            wallet_id, payload.owner_name, payload.email,
            Decimal(str(payload.initial_balance)), payload.currency
        )
    except asyncpg.UniqueViolationError:
        raise HTTPException(status_code=409, detail="Email already registered to a wallet.")
    
    return _row_to_wallet(row)


@app.get("/wallets/{wallet_id}", response_model=WalletResponse)
async def get_wallet(wallet_id: str, conn=Depends(get_conn)):
    row = await conn.fetchrow("SELECT * FROM wallets WHERE wallet_id = $1", wallet_id)
    if not row:
        raise HTTPException(status_code=404, detail="Wallet not found.")
    return _row_to_wallet(row)


@app.get("/wallets", response_model=list[WalletResponse])
async def list_wallets(conn=Depends(get_conn)):
    rows = await conn.fetch("SELECT * FROM wallets ORDER BY created_at DESC")
    return [_row_to_wallet(r) for r in rows]


@app.patch("/wallets/{wallet_id}/deposit", response_model=WalletResponse)
async def deposit(wallet_id: str, payload: BalanceUpdate, conn=Depends(get_conn)):
    if payload.amount <= 0:
        raise HTTPException(status_code=400, detail="Deposit amount must be positive.")
    row = await _update_balance(conn, wallet_id, Decimal(str(payload.amount)))
    return _row_to_wallet(row)


@app.patch("/wallets/{wallet_id}/withdraw", response_model=WalletResponse)
async def withdraw(wallet_id: str, payload: BalanceUpdate, conn=Depends(get_conn)):
    if payload.amount <= 0:
        raise HTTPException(status_code=400, detail="Withdrawal amount must be positive.")
    wallet = await conn.fetchrow("SELECT balance FROM wallets WHERE wallet_id = $1", wallet_id)
    if not wallet:
        raise HTTPException(status_code=404, detail="Wallet not found.")
    if wallet["balance"] < Decimal(str(payload.amount)):
        raise HTTPException(status_code=422, detail="Insufficient funds.")
    row = await _update_balance(conn, wallet_id, -Decimal(str(payload.amount)))
    return _row_to_wallet(row)


@app.get("/wallets/{wallet_id}/balance")
async def get_balance(wallet_id: str, conn=Depends(get_conn)):
    row = await conn.fetchrow(
        "SELECT wallet_id, balance, currency FROM wallets WHERE wallet_id = $1", wallet_id
    )
    if not row:
        raise HTTPException(status_code=404, detail="Wallet not found.")
    return {"wallet_id": row["wallet_id"], "balance": float(row["balance"]), "currency": row["currency"]}


# ── Internal helpers ──────────────────────────────────────────────────────────

async def _update_balance(conn, wallet_id: str, delta: Decimal):
    row = await conn.fetchrow(
        """
        UPDATE wallets
        SET balance = balance + $1
        WHERE wallet_id = $2 AND status = 'active'
        RETURNING *
        """,
        delta, wallet_id
    )
    if not row:
        raise HTTPException(status_code=404, detail="Wallet not found or inactive.")
    return row


def _row_to_wallet(row) -> dict:
    return {
        "wallet_id": row["wallet_id"],
        "owner_name": row["owner_name"],
        "email": row["email"],
        "balance": float(row["balance"]),
        "currency": row["currency"],
        "status": row["status"],
        "created_at": row["created_at"],
        "updated_at": row["updated_at"],
    }
