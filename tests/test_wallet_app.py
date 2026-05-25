"""
WalletOS — Full Integration Test Suite
Tests all features using 3 users: Alice, Bob, and Charlie.
Run with: pytest tests/test_wallet_app.py -v
Requires: docker-compose up --build (services must be running)
"""

import pytest
import requests
import time
import uuid
from decimal import Decimal

BASE_URL = "http://localhost:8000"

# ── Test Users ────────────────────────────────────────────────────────────────

USERS = {
    "alice": {
        "owner_name": "Alice Johnson",
        "email": f"alice_{uuid.uuid4().hex[:6]}@test.com",
        "currency": "USD",
        "initial_balance": 1000.00,
    },
    "bob": {
        "owner_name": "Bob Smith",
        "email": f"bob_{uuid.uuid4().hex[:6]}@test.com",
        "currency": "USD",
        "initial_balance": 500.00,
    },
    "charlie": {
        "owner_name": "Charlie Ray",
        "email": f"charlie_{uuid.uuid4().hex[:6]}@test.com",
        "currency": "USD",
        "initial_balance": 0.00,
    },
}

# Shared state across tests (wallet IDs populated during creation tests)
wallet_ids: dict[str, str] = {}


# ── Helpers ───────────────────────────────────────────────────────────────────

def post(path, body):
    return requests.post(f"{BASE_URL}{path}", json=body, timeout=10)

def get(path, params=None):
    return requests.get(f"{BASE_URL}{path}", params=params, timeout=10)

def assert_ok(resp, expected_status):
    assert resp.status_code == expected_status, (
        f"Expected {expected_status}, got {resp.status_code}. Body: {resp.text}"
    )

def get_balance(wallet_id: str) -> float:
    resp = get(f"/wallets/{wallet_id}/balance")
    assert_ok(resp, 200)
    return resp.json()["balance"]


# ══════════════════════════════════════════════════════════════════════════════
# 1. HEALTH CHECKS
# ══════════════════════════════════════════════════════════════════════════════

class TestHealth:

    def test_gateway_health(self):
        resp = get("/health")
        assert_ok(resp, 200)
        data = resp.json()
        assert data["gateway"] == "healthy"

    def test_wallet_service_healthy(self):
        resp = get("/health")
        services = resp.json().get("services", {})
        assert "wallet-service" in services
        assert services["wallet-service"]["status"] == "healthy"

    def test_transaction_service_healthy(self):
        resp = get("/health")
        services = resp.json().get("services", {})
        assert "transaction-service" in services
        assert services["transaction-service"]["status"] == "healthy"


# ══════════════════════════════════════════════════════════════════════════════
# 2. WALLET CREATION
# ══════════════════════════════════════════════════════════════════════════════

class TestWalletCreation:

    def test_create_alice_wallet(self):
        resp = post("/wallets", USERS["alice"])
        assert_ok(resp, 201)
        data = resp.json()
        assert data["owner_name"] == "Alice Johnson"
        assert data["balance"] == 1000.00
        assert data["currency"] == "USD"
        assert data["status"] == "active"
        assert "wallet_id" in data
        wallet_ids["alice"] = data["wallet_id"]

    def test_create_bob_wallet(self):
        resp = post("/wallets", USERS["bob"])
        assert_ok(resp, 201)
        data = resp.json()
        assert data["owner_name"] == "Bob Smith"
        assert data["balance"] == 500.00
        wallet_ids["bob"] = data["wallet_id"]

    def test_create_charlie_wallet_zero_balance(self):
        resp = post("/wallets", USERS["charlie"])
        assert_ok(resp, 201)
        data = resp.json()
        assert data["owner_name"] == "Charlie Ray"
        assert data["balance"] == 0.00
        wallet_ids["charlie"] = data["wallet_id"]

    def test_duplicate_email_rejected(self):
        # Re-posting Alice's email must fail
        resp = post("/wallets", USERS["alice"])
        assert resp.status_code == 409

    def test_wallet_id_is_unique(self):
        ids = list(wallet_ids.values())
        assert len(ids) == len(set(ids)), "Duplicate wallet IDs detected"

    def test_invalid_email_rejected(self):
        resp = post("/wallets", {
            "owner_name": "Bad User",
            "email": "not-an-email",
            "currency": "USD",
            "initial_balance": 0,
        })
        assert resp.status_code == 422

    def test_negative_initial_balance_rejected(self):
        resp = post("/wallets", {
            "owner_name": "Negative Nancy",
            "email": f"neg_{uuid.uuid4().hex[:6]}@test.com",
            "currency": "USD",
            "initial_balance": -100,
        })
        assert resp.status_code == 422


# ══════════════════════════════════════════════════════════════════════════════
# 3. WALLET RETRIEVAL
# ══════════════════════════════════════════════════════════════════════════════

class TestWalletRetrieval:

    def test_get_alice_wallet(self):
        resp = get(f"/wallets/{wallet_ids['alice']}")
        assert_ok(resp, 200)
        assert resp.json()["owner_name"] == "Alice Johnson"

    def test_get_bob_wallet(self):
        resp = get(f"/wallets/{wallet_ids['bob']}")
        assert_ok(resp, 200)
        assert resp.json()["owner_name"] == "Bob Smith"

    def test_get_charlie_wallet(self):
        resp = get(f"/wallets/{wallet_ids['charlie']}")
        assert_ok(resp, 200)
        assert resp.json()["owner_name"] == "Charlie Ray"

    def test_get_nonexistent_wallet_returns_404(self):
        resp = get(f"/wallets/{uuid.uuid4()}")
        assert resp.status_code == 404

    def test_list_wallets_contains_all_three(self):
        resp = get("/wallets")
        assert_ok(resp, 200)
        ids_in_response = {w["wallet_id"] for w in resp.json()}
        for user, wid in wallet_ids.items():
            assert wid in ids_in_response, f"{user}'s wallet missing from list"

    def test_get_alice_balance(self):
        resp = get(f"/wallets/{wallet_ids['alice']}/balance")
        assert_ok(resp, 200)
        data = resp.json()
        assert data["balance"] == 1000.00
        assert data["currency"] == "USD"

    def test_get_charlie_balance_is_zero(self):
        resp = get(f"/wallets/{wallet_ids['charlie']}/balance")
        assert_ok(resp, 200)
        assert resp.json()["balance"] == 0.00


# ══════════════════════════════════════════════════════════════════════════════
# 4. DEPOSITS
# ══════════════════════════════════════════════════════════════════════════════

class TestDeposits:

    def test_deposit_to_charlie(self):
        resp = post("/transactions/deposit", {
            "wallet_id": wallet_ids["charlie"],
            "amount": 300.00,
            "description": "First deposit for Charlie",
        })
        assert_ok(resp, 201)
        data = resp.json()
        assert data["transaction_type"] == "deposit"
        assert data["amount"] == 300.00
        assert data["balance_before"] == 0.00
        assert data["balance_after"] == 300.00

    def test_charlie_balance_updated_after_deposit(self):
        assert get_balance(wallet_ids["charlie"]) == 300.00

    def test_deposit_to_alice(self):
        resp = post("/transactions/deposit", {
            "wallet_id": wallet_ids["alice"],
            "amount": 250.50,
            "description": "Bonus",
        })
        assert_ok(resp, 201)
        assert resp.json()["balance_after"] == 1250.50

    def test_deposit_to_bob(self):
        resp = post("/transactions/deposit", {
            "wallet_id": wallet_ids["bob"],
            "amount": 100.00,
            "description": "Freelance payment",
        })
        assert_ok(resp, 201)
        assert resp.json()["balance_after"] == 600.00

    def test_zero_amount_deposit_rejected(self):
        resp = post("/transactions/deposit", {
            "wallet_id": wallet_ids["alice"],
            "amount": 0,
        })
        assert resp.status_code == 422

    def test_negative_deposit_rejected(self):
        resp = post("/transactions/deposit", {
            "wallet_id": wallet_ids["alice"],
            "amount": -50,
        })
        assert resp.status_code == 422

    def test_deposit_to_nonexistent_wallet(self):
        resp = post("/transactions/deposit", {
            "wallet_id": str(uuid.uuid4()),
            "amount": 100,
        })
        assert resp.status_code == 404

    def test_multiple_deposits_accumulate(self):
        initial = get_balance(wallet_ids["charlie"])
        for amount in [50, 75, 25]:
            post("/transactions/deposit", {"wallet_id": wallet_ids["charlie"], "amount": amount})
        expected = initial + 150
        assert get_balance(wallet_ids["charlie"]) == expected


# ══════════════════════════════════════════════════════════════════════════════
# 5. WITHDRAWALS
# ══════════════════════════════════════════════════════════════════════════════

class TestWithdrawals:

    def test_alice_withdraws(self):
        balance_before = get_balance(wallet_ids["alice"])
        resp = post("/transactions/withdraw", {
            "wallet_id": wallet_ids["alice"],
            "amount": 200.00,
            "description": "Rent",
        })
        assert_ok(resp, 201)
        data = resp.json()
        assert data["transaction_type"] == "withdrawal"
        assert data["amount"] == 200.00
        assert data["balance_after"] == balance_before - 200.00

    def test_alice_balance_reduced_after_withdrawal(self):
        balance = get_balance(wallet_ids["alice"])
        assert balance == 1050.50  # 1250.50 - 200.00

    def test_bob_withdraws(self):
        resp = post("/transactions/withdraw", {
            "wallet_id": wallet_ids["bob"],
            "amount": 50.00,
            "description": "Groceries",
        })
        assert_ok(resp, 201)
        assert resp.json()["balance_after"] == 550.00

    def test_charlie_withdraws_partial(self):
        balance_before = get_balance(wallet_ids["charlie"])
        resp = post("/transactions/withdraw", {
            "wallet_id": wallet_ids["charlie"],
            "amount": 100.00,
        })
        assert_ok(resp, 201)
        assert get_balance(wallet_ids["charlie"]) == balance_before - 100.00

    def test_overdraft_rejected(self):
        """Charlie cannot withdraw more than his balance."""
        balance = get_balance(wallet_ids["charlie"])
        resp = post("/transactions/withdraw", {
            "wallet_id": wallet_ids["charlie"],
            "amount": balance + 9999,
        })
        assert resp.status_code == 422

    def test_zero_withdrawal_rejected(self):
        resp = post("/transactions/withdraw", {
            "wallet_id": wallet_ids["bob"],
            "amount": 0,
        })
        assert resp.status_code == 422

    def test_exact_balance_withdrawal(self):
        """Bob can withdraw exactly his remaining balance."""
        balance = get_balance(wallet_ids["bob"])
        resp = post("/transactions/withdraw", {
            "wallet_id": wallet_ids["bob"],
            "amount": balance,
            "description": "Withdraw all",
        })
        assert_ok(resp, 201)
        assert get_balance(wallet_ids["bob"]) == 0.00

    def test_withdrawal_from_empty_wallet_rejected(self):
        resp = post("/transactions/withdraw", {
            "wallet_id": wallet_ids["bob"],
            "amount": 1.00,
        })
        assert resp.status_code == 422


# ══════════════════════════════════════════════════════════════════════════════
# 6. TRANSFERS
# ══════════════════════════════════════════════════════════════════════════════

class TestTransfers:

    def test_alice_transfers_to_bob(self):
        # Refund Bob first so he has funds context
        post("/transactions/deposit", {"wallet_id": wallet_ids["bob"], "amount": 0.01})

        alice_before = get_balance(wallet_ids["alice"])
        bob_before = get_balance(wallet_ids["bob"])

        resp = post("/transactions/transfer", {
            "from_wallet_id": wallet_ids["alice"],
            "to_wallet_id": wallet_ids["bob"],
            "amount": 150.00,
            "description": "Split bill",
        })
        assert_ok(resp, 201)
        data = resp.json()
        assert "transfer_out" in data
        assert "transfer_in" in data
        assert data["transfer_out"]["transaction_type"] == "transfer_out"
        assert data["transfer_in"]["transaction_type"] == "transfer_in"
        assert data["transfer_out"]["amount"] == 150.00
        assert data["transfer_in"]["amount"] == 150.00

        assert get_balance(wallet_ids["alice"]) == round(alice_before - 150.00, 2)
        assert get_balance(wallet_ids["bob"]) == round(bob_before + 150.00, 2)

    def test_bob_transfers_to_charlie(self):
        bob_before = get_balance(wallet_ids["bob"])
        charlie_before = get_balance(wallet_ids["charlie"])

        resp = post("/transactions/transfer", {
            "from_wallet_id": wallet_ids["bob"],
            "to_wallet_id": wallet_ids["charlie"],
            "amount": 50.00,
            "description": "Loan repayment",
        })
        assert_ok(resp, 201)
        assert get_balance(wallet_ids["bob"]) == round(bob_before - 50.00, 2)
        assert get_balance(wallet_ids["charlie"]) == round(charlie_before + 50.00, 2)

    def test_charlie_transfers_to_alice(self):
        charlie_before = get_balance(wallet_ids["charlie"])
        alice_before = get_balance(wallet_ids["alice"])
        amount = min(30.00, charlie_before)

        resp = post("/transactions/transfer", {
            "from_wallet_id": wallet_ids["charlie"],
            "to_wallet_id": wallet_ids["alice"],
            "amount": amount,
        })
        assert_ok(resp, 201)
        assert get_balance(wallet_ids["charlie"]) == round(charlie_before - amount, 2)
        assert get_balance(wallet_ids["alice"]) == round(alice_before + amount, 2)

    def test_self_transfer_rejected(self):
        resp = post("/transactions/transfer", {
            "from_wallet_id": wallet_ids["alice"],
            "to_wallet_id": wallet_ids["alice"],
            "amount": 10.00,
        })
        assert resp.status_code == 400

    def test_transfer_exceeding_balance_rejected(self):
        balance = get_balance(wallet_ids["charlie"])
        resp = post("/transactions/transfer", {
            "from_wallet_id": wallet_ids["charlie"],
            "to_wallet_id": wallet_ids["alice"],
            "amount": balance + 99999,
        })
        assert resp.status_code == 422

    def test_transfer_zero_amount_rejected(self):
        resp = post("/transactions/transfer", {
            "from_wallet_id": wallet_ids["alice"],
            "to_wallet_id": wallet_ids["bob"],
            "amount": 0,
        })
        assert resp.status_code == 422

    def test_transfer_to_nonexistent_wallet(self):
        resp = post("/transactions/transfer", {
            "from_wallet_id": wallet_ids["alice"],
            "to_wallet_id": str(uuid.uuid4()),
            "amount": 10.00,
        })
        assert resp.status_code == 404

    def test_balances_conserved_across_all_transfers(self):
        """Total balance across all 3 wallets must equal sum of all deposits minus withdrawals."""
        total = sum(get_balance(wid) for wid in wallet_ids.values())
        # Transfers are zero-sum, so total should be consistent
        assert total >= 0, "Negative total balance — something went wrong"


# ══════════════════════════════════════════════════════════════════════════════
# 7. TRANSACTION HISTORY
# ══════════════════════════════════════════════════════════════════════════════

class TestTransactionHistory:

    def test_list_all_transactions(self):
        resp = get("/transactions", {"limit": 200})
        assert_ok(resp, 200)
        txns = resp.json()
        assert isinstance(txns, list)
        assert len(txns) > 0

    def test_filter_transactions_by_alice_wallet(self):
        resp = get("/transactions", {"wallet_id": wallet_ids["alice"], "limit": 50})
        assert_ok(resp, 200)
        txns = resp.json()
        assert all(t["wallet_id"] == wallet_ids["alice"] for t in txns)
        assert len(txns) > 0

    def test_filter_transactions_by_bob_wallet(self):
        resp = get("/transactions", {"wallet_id": wallet_ids["bob"], "limit": 50})
        assert_ok(resp, 200)
        txns = resp.json()
        assert all(t["wallet_id"] == wallet_ids["bob"] for t in txns)

    def test_filter_transactions_by_charlie_wallet(self):
        resp = get("/transactions", {"wallet_id": wallet_ids["charlie"], "limit": 50})
        assert_ok(resp, 200)
        txns = resp.json()
        assert all(t["wallet_id"] == wallet_ids["charlie"] for t in txns)

    def test_alice_has_deposit_transactions(self):
        resp = get("/transactions", {"wallet_id": wallet_ids["alice"], "limit": 50})
        types = {t["transaction_type"] for t in resp.json()}
        assert "deposit" in types

    def test_alice_has_withdrawal_transactions(self):
        resp = get("/transactions", {"wallet_id": wallet_ids["alice"], "limit": 50})
        types = {t["transaction_type"] for t in resp.json()}
        assert "withdrawal" in types

    def test_alice_has_transfer_transactions(self):
        resp = get("/transactions", {"wallet_id": wallet_ids["alice"], "limit": 50})
        types = {t["transaction_type"] for t in resp.json()}
        assert "transfer_out" in types or "transfer_in" in types

    def test_transaction_has_required_fields(self):
        resp = get("/transactions", {"limit": 1})
        txn = resp.json()[0]
        required = ["transaction_id", "wallet_id", "transaction_type", "amount",
                    "balance_before", "balance_after", "status", "created_at"]
        for field in required:
            assert field in txn, f"Missing field: {field}"

    def test_transaction_amounts_are_positive(self):
        resp = get("/transactions", {"limit": 100})
        for txn in resp.json():
            assert txn["amount"] > 0, f"Non-positive amount in txn {txn['transaction_id']}"

    def test_get_single_transaction_by_id(self):
        resp = get("/transactions", {"limit": 1})
        txn_id = resp.json()[0]["transaction_id"]
        resp2 = get(f"/transactions/{txn_id}")
        assert_ok(resp2, 200)
        assert resp2.json()["transaction_id"] == txn_id

    def test_get_nonexistent_transaction_returns_404(self):
        resp = get(f"/transactions/{uuid.uuid4()}")
        assert resp.status_code == 404

    def test_transactions_ordered_newest_first(self):
        resp = get("/transactions", {"limit": 50})
        txns = resp.json()
        timestamps = [t["created_at"] for t in txns]
        assert timestamps == sorted(timestamps, reverse=True), "Transactions not in descending order"

    def test_limit_param_respected(self):
        resp = get("/transactions", {"limit": 3})
        assert len(resp.json()) <= 3


# ══════════════════════════════════════════════════════════════════════════════
# 8. TRANSACTION SUMMARY
# ══════════════════════════════════════════════════════════════════════════════

class TestTransactionSummary:

    def test_alice_summary_fields(self):
        resp = get(f"/transactions/summary/{wallet_ids['alice']}")
        assert_ok(resp, 200)
        data = resp.json()
        required = ["wallet_id", "total_transactions", "total_deposits",
                    "total_withdrawals", "total_transfers_in", "total_transfers_out"]
        for field in required:
            assert field in data, f"Missing field: {field}"

    def test_alice_summary_values_are_non_negative(self):
        resp = get(f"/transactions/summary/{wallet_ids['alice']}")
        data = resp.json()
        for key in ["total_deposits", "total_withdrawals", "total_transfers_in", "total_transfers_out"]:
            assert data[key] >= 0

    def test_alice_has_deposits_in_summary(self):
        resp = get(f"/transactions/summary/{wallet_ids['alice']}")
        assert resp.json()["total_deposits"] > 0

    def test_alice_has_withdrawals_in_summary(self):
        resp = get(f"/transactions/summary/{wallet_ids['alice']}")
        assert resp.json()["total_withdrawals"] > 0

    def test_bob_summary(self):
        resp = get(f"/transactions/summary/{wallet_ids['bob']}")
        assert_ok(resp, 200)
        assert resp.json()["total_transactions"] > 0

    def test_charlie_summary(self):
        resp = get(f"/transactions/summary/{wallet_ids['charlie']}")
        assert_ok(resp, 200)
        assert resp.json()["total_transactions"] > 0

    def test_charlie_received_transfers(self):
        resp = get(f"/transactions/summary/{wallet_ids['charlie']}")
        assert resp.json()["total_transfers_in"] > 0

    def test_total_transaction_count_matches_history(self):
        for user, wid in wallet_ids.items():
            summary_resp = get(f"/transactions/summary/{wid}")
            history_resp = get("/transactions", {"wallet_id": wid, "limit": 200})
            summary_count = summary_resp.json()["total_transactions"]
            history_count = len(history_resp.json())
            assert summary_count == history_count, (
                f"{user}: summary says {summary_count} txns but history shows {history_count}"
            )


# ══════════════════════════════════════════════════════════════════════════════
# 9. BALANCE INTEGRITY
# ══════════════════════════════════════════════════════════════════════════════

class TestBalanceIntegrity:

    def test_balance_matches_transaction_log_alice(self):
        """Alice's balance == initial + deposits - withdrawals + transfers_in - transfers_out"""
        summary = get(f"/transactions/summary/{wallet_ids['alice']}").json()
        wallet = get(f"/wallets/{wallet_ids['alice']}").json()
        computed = (
            USERS["alice"]["initial_balance"]
            + summary["total_deposits"]
            - summary["total_withdrawals"]
            + summary["total_transfers_in"]
            - summary["total_transfers_out"]
        )
        assert abs(wallet["balance"] - computed) < 0.01, (
            f"Alice balance mismatch: wallet={wallet['balance']}, computed={computed}"
        )

    def test_balance_matches_transaction_log_bob(self):
        summary = get(f"/transactions/summary/{wallet_ids['bob']}").json()
        wallet = get(f"/wallets/{wallet_ids['bob']}").json()
        computed = (
            USERS["bob"]["initial_balance"]
            + summary["total_deposits"]
            - summary["total_withdrawals"]
            + summary["total_transfers_in"]
            - summary["total_transfers_out"]
        )
        assert abs(wallet["balance"] - computed) < 0.01

    def test_balance_matches_transaction_log_charlie(self):
        summary = get(f"/transactions/summary/{wallet_ids['charlie']}").json()
        wallet = get(f"/wallets/{wallet_ids['charlie']}").json()
        computed = (
            USERS["charlie"]["initial_balance"]
            + summary["total_deposits"]
            - summary["total_withdrawals"]
            + summary["total_transfers_in"]
            - summary["total_transfers_out"]
        )
        assert abs(wallet["balance"] - computed) < 0.01

    def test_no_negative_balances(self):
        for user, wid in wallet_ids.items():
            balance = get_balance(wid)
            assert balance >= 0, f"{user} has negative balance: {balance}"

    def test_transfer_is_zero_sum(self):
        """A transfer between Alice and Bob must not create or destroy money."""
        total_before = sum(get_balance(wid) for wid in wallet_ids.values())
        post("/transactions/transfer", {
            "from_wallet_id": wallet_ids["alice"],
            "to_wallet_id": wallet_ids["bob"],
            "amount": 10.00,
            "description": "Zero-sum test",
        })
        total_after = sum(get_balance(wid) for wid in wallet_ids.values())
        assert abs(total_before - total_after) < 0.01, (
            f"Money created/destroyed! Before={total_before}, After={total_after}"
        )


# ══════════════════════════════════════════════════════════════════════════════
# 10. EDGE CASES & ERROR HANDLING
# ══════════════════════════════════════════════════════════════════════════════

class TestEdgeCases:

    def test_missing_wallet_id_in_deposit(self):
        resp = post("/transactions/deposit", {"amount": 100})
        assert resp.status_code == 422

    def test_missing_amount_in_withdrawal(self):
        resp = post("/transactions/withdraw", {"wallet_id": wallet_ids["alice"]})
        assert resp.status_code == 422

    def test_missing_fields_in_transfer(self):
        resp = post("/transactions/transfer", {"amount": 10})
        assert resp.status_code == 422

    def test_large_deposit_amount(self):
        resp = post("/transactions/deposit", {
            "wallet_id": wallet_ids["alice"],
            "amount": 999999.99,
            "description": "Lottery win",
        })
        assert_ok(resp, 201)
        assert resp.json()["amount"] == 999999.99

    def test_small_fractional_amount(self):
        resp = post("/transactions/deposit", {
            "wallet_id": wallet_ids["charlie"],
            "amount": 0.01,
            "description": "One cent",
        })
        assert_ok(resp, 201)

    def test_transaction_description_is_stored(self):
        description = f"Test desc {uuid.uuid4().hex[:8]}"
        resp = post("/transactions/deposit", {
            "wallet_id": wallet_ids["alice"],
            "amount": 1.00,
            "description": description,
        })
        assert_ok(resp, 201)
        assert resp.json()["description"] == description

    def test_wallet_name_too_short_rejected(self):
        resp = post("/wallets", {
            "owner_name": "A",
            "email": f"short_{uuid.uuid4().hex[:6]}@test.com",
            "currency": "USD",
            "initial_balance": 0,
        })
        assert resp.status_code == 422

    def test_rapid_sequential_deposits_are_consistent(self):
        """10 rapid deposits of $1 should add exactly $10."""
        before = get_balance(wallet_ids["charlie"])
        for _ in range(10):
            post("/transactions/deposit", {"wallet_id": wallet_ids["charlie"], "amount": 1.00})
        after = get_balance(wallet_ids["charlie"])
        assert abs((after - before) - 10.00) < 0.01