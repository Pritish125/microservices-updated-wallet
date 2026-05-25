# WalletOS — Microservices Wallet Application

A production-style digital wallet platform built with a microservices architecture.

## Architecture

```
┌─────────────────────────────────────────────────────────┐
│                     Streamlit UI                         │
│                    (Port 8501)                           │
└────────────────────────┬────────────────────────────────┘
                         │ HTTP
┌────────────────────────▼────────────────────────────────┐
│                    API Gateway                           │
│                    (Port 8000)                           │
└──────────┬──────────────────────────┬───────────────────┘
           │ HTTP                     │ HTTP
┌──────────▼──────────┐   ┌──────────▼──────────────────┐
│   Wallet Service    │   │    Transaction Service       │
│    (Port 8001)      │◄──│        (Port 8002)           │
└──────────┬──────────┘   └──────────┬───────────────────┘
           │ asyncpg                  │ asyncpg
┌──────────▼──────────────────────────▼───────────────────┐
│              PostgreSQL Database (Port 5432)             │
│           Persistent Volume: postgres_data               │
└─────────────────────────────────────────────────────────┘
```

## Services

| Service             | Port | Responsibility                              |
|---------------------|------|---------------------------------------------|
| `streamlit-ui`      | 8501 | Interactive frontend dashboard               |
| `api-gateway`       | 8000 | Single entry point, request routing         |
| `wallet-service`    | 8001 | Wallet CRUD, balance management             |
| `transaction-service`| 8002| Transaction recording, history, summaries   |
| `postgres`          | 5432 | Persistent data storage (Docker volume)     |

## Quick Start

### Prerequisites
- Docker Desktop (or Docker Engine + Docker Compose)

### Run

```bash
# Clone / navigate to project root
cd wallet-app

# Start all services
docker-compose up --build

# In the background
docker-compose up --build -d
```

### Access

| Interface         | URL                              |
|-------------------|----------------------------------|
| Streamlit UI      | http://localhost:8501            |
| API Gateway       | http://localhost:8000            |
| Wallet Service    | http://localhost:8001/docs       |
| Transaction Svc   | http://localhost:8002/docs       |

## API Reference

### Wallets
```
POST   /wallets                    Create a new wallet
GET    /wallets                    List all wallets
GET    /wallets/{id}               Get wallet by ID
GET    /wallets/{id}/balance       Get current balance
```

### Transactions
```
POST   /transactions/deposit       Deposit funds
POST   /transactions/withdraw      Withdraw funds
POST   /transactions/transfer      Transfer between wallets
GET    /transactions               List transactions (filter by wallet_id)
GET    /transactions/summary/{id}  Aggregated summary for a wallet
GET    /transactions/{id}          Get transaction by ID
```

### Health
```
GET    /health                     Gateway + service health check
```

## Example API Usage

```bash
# Create a wallet
curl -X POST http://localhost:8000/wallets \
  -H "Content-Type: application/json" \
  -d '{"owner_name": "Alice", "email": "alice@example.com", "initial_balance": 500}'

# Deposit
curl -X POST http://localhost:8000/transactions/deposit \
  -H "Content-Type: application/json" \
  -d '{"wallet_id": "<wallet-id>", "amount": 200, "description": "Paycheck"}'

# Withdraw
curl -X POST http://localhost:8000/transactions/withdraw \
  -H "Content-Type: application/json" \
  -d '{"wallet_id": "<wallet-id>", "amount": 50}'

# Transfer
curl -X POST http://localhost:8000/transactions/transfer \
  -H "Content-Type: application/json" \
  -d '{"from_wallet_id": "<id-1>", "to_wallet_id": "<id-2>", "amount": 100}'
```

## Teardown

```bash
# Stop containers
docker-compose down

# Stop and remove data volume (resets database)
docker-compose down -v
```

## Tech Stack

- **FastAPI** — High-performance async REST APIs
- **Streamlit** — Interactive Python-native UI
- **PostgreSQL 15** — Relational database with ACID guarantees
- **asyncpg** — Async PostgreSQL driver (fastest available)
- **httpx** — Async HTTP client for inter-service communication
- **Docker Compose** — Multi-container orchestration
- **Plotly** — Interactive charts in the dashboard
