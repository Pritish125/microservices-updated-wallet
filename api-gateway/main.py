"""
API Gateway - Single entry point that routes requests to
Wallet Service and Transaction Service.
"""
import logging
from datetime import datetime
from typing import Optional

import httpx
from fastapi import FastAPI, HTTPException, Request, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
import os

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

app = FastAPI(
    title="API Gateway",
    description="Unified gateway for the Wallet microservices platform",
    version="1.0.0",
    docs_url="/docs",
    redoc_url="/redoc",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

WALLET_SERVICE_URL = os.getenv("WALLET_SERVICE_URL", "http://localhost:8001")
TRANSACTION_SERVICE_URL = os.getenv("TRANSACTION_SERVICE_URL", "http://localhost:8002")

# ── Health ────────────────────────────────────────────────────────────────────

@app.get("/health")
async def health():
    results = {}
    async with httpx.AsyncClient(timeout=5) as client:
        for name, url in [("wallet-service", WALLET_SERVICE_URL), ("transaction-service", TRANSACTION_SERVICE_URL)]:
            try:
                r = await client.get(f"{url}/health")
                results[name] = r.json()
            except Exception as e:
                results[name] = {"status": "unreachable", "error": str(e)}
    return {"gateway": "healthy", "timestamp": datetime.utcnow(), "services": results}

# ── Wallet Routes ─────────────────────────────────────────────────────────────

@app.post("/wallets", status_code=201)
async def create_wallet(request: Request):
    return await _proxy(request, WALLET_SERVICE_URL, "/wallets", method="POST")

@app.get("/wallets")
async def list_wallets(request: Request):
    return await _proxy(request, WALLET_SERVICE_URL, "/wallets", method="GET")

@app.get("/wallets/{wallet_id}")
async def get_wallet(wallet_id: str, request: Request):
    return await _proxy(request, WALLET_SERVICE_URL, f"/wallets/{wallet_id}", method="GET")

@app.get("/wallets/{wallet_id}/balance")
async def get_balance(wallet_id: str, request: Request):
    return await _proxy(request, WALLET_SERVICE_URL, f"/wallets/{wallet_id}/balance", method="GET")

# ── Transaction Routes ────────────────────────────────────────────────────────

@app.post("/transactions/deposit", status_code=201)
async def deposit(request: Request):
    return await _proxy(request, TRANSACTION_SERVICE_URL, "/transactions/deposit", method="POST")

@app.post("/transactions/withdraw", status_code=201)
async def withdraw(request: Request):
    return await _proxy(request, TRANSACTION_SERVICE_URL, "/transactions/withdraw", method="POST")

@app.post("/transactions/transfer", status_code=201)
async def transfer(request: Request):
    return await _proxy(request, TRANSACTION_SERVICE_URL, "/transactions/transfer", method="POST")

@app.get("/transactions")
async def list_transactions(request: Request, wallet_id: Optional[str] = Query(None), limit: int = Query(50)):
    params = {}
    if wallet_id:
        params["wallet_id"] = wallet_id
    params["limit"] = limit
    return await _proxy(request, TRANSACTION_SERVICE_URL, "/transactions", method="GET", extra_params=params)

@app.get("/transactions/summary/{wallet_id}")
async def transaction_summary(wallet_id: str, request: Request):
    return await _proxy(request, TRANSACTION_SERVICE_URL, f"/transactions/summary/{wallet_id}", method="GET")

@app.get("/transactions/{transaction_id}")
async def get_transaction(transaction_id: str, request: Request):
    return await _proxy(request, TRANSACTION_SERVICE_URL, f"/transactions/{transaction_id}", method="GET")

# ── Proxy Helper ──────────────────────────────────────────────────────────────

async def _proxy(request: Request, base_url: str, path: str, method: str, extra_params: dict = None):
    url = f"{base_url}{path}"
    params = dict(request.query_params)
    if extra_params:
        params.update(extra_params)

    try:
        async with httpx.AsyncClient(timeout=30) as client:
            body = None
            if method in ("POST", "PUT", "PATCH"):
                body = await request.json() if await request.body() else None

            response = await client.request(
                method=method,
                url=url,
                json=body,
                params=params,
                headers={"Content-Type": "application/json"},
            )

        return JSONResponse(content=response.json(), status_code=response.status_code)

    except httpx.ConnectError:
        raise HTTPException(status_code=503, detail=f"Service at {base_url} is unavailable.")
    except httpx.TimeoutException:
        raise HTTPException(status_code=504, detail="Upstream service timed out.")
    except Exception as e:
        logger.error(f"Gateway error proxying to {url}: {e}")
        raise HTTPException(status_code=500, detail="Internal gateway error.")
