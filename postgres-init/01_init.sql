-- Wallet Application Database Schema

CREATE TABLE IF NOT EXISTS wallets (
    id SERIAL PRIMARY KEY,
    wallet_id VARCHAR(36) UNIQUE NOT NULL,
    owner_name VARCHAR(255) NOT NULL,
    email VARCHAR(255) UNIQUE NOT NULL,
    balance DECIMAL(15, 2) NOT NULL DEFAULT 0.00,
    currency VARCHAR(10) NOT NULL DEFAULT 'USD',
    status VARCHAR(20) NOT NULL DEFAULT 'active',
    created_at TIMESTAMP WITH TIME ZONE DEFAULT NOW(),
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS transactions (
    id SERIAL PRIMARY KEY,
    transaction_id VARCHAR(36) UNIQUE NOT NULL,
    wallet_id VARCHAR(36) NOT NULL REFERENCES wallets(wallet_id),
    transaction_type VARCHAR(20) NOT NULL,  -- 'deposit', 'withdrawal', 'transfer_in', 'transfer_out'
    amount DECIMAL(15, 2) NOT NULL,
    balance_before DECIMAL(15, 2) NOT NULL,
    balance_after DECIMAL(15, 2) NOT NULL,
    description TEXT,
    related_wallet_id VARCHAR(36),
    status VARCHAR(20) NOT NULL DEFAULT 'completed',
    created_at TIMESTAMP WITH TIME ZONE DEFAULT NOW()
);

-- Index for fast wallet lookups
CREATE INDEX IF NOT EXISTS idx_wallets_email ON wallets(email);
CREATE INDEX IF NOT EXISTS idx_wallets_wallet_id ON wallets(wallet_id);
CREATE INDEX IF NOT EXISTS idx_transactions_wallet_id ON transactions(wallet_id);
CREATE INDEX IF NOT EXISTS idx_transactions_created_at ON transactions(created_at DESC);

-- Function to auto-update updated_at timestamp
CREATE OR REPLACE FUNCTION update_updated_at_column()
RETURNS TRIGGER AS $$
BEGIN
    NEW.updated_at = NOW();
    RETURN NEW;
END;
$$ language 'plpgsql';

CREATE TRIGGER update_wallets_updated_at
    BEFORE UPDATE ON wallets
    FOR EACH ROW
    EXECUTE FUNCTION update_updated_at_column();

-- Insert some seed data for demonstration
INSERT INTO wallets (wallet_id, owner_name, email, balance, currency) VALUES
    ('demo-wallet-001', 'Alice Johnson', 'alice@example.com', 1500.00, 'USD'),
    ('demo-wallet-002', 'Bob Smith', 'bob@example.com', 2500.50, 'USD')
ON CONFLICT DO NOTHING;

INSERT INTO transactions (transaction_id, wallet_id, transaction_type, amount, balance_before, balance_after, description) VALUES
    ('txn-seed-001', 'demo-wallet-001', 'deposit', 1500.00, 0.00, 1500.00, 'Initial deposit'),
    ('txn-seed-002', 'demo-wallet-002', 'deposit', 2500.50, 0.00, 2500.50, 'Initial deposit')
ON CONFLICT DO NOTHING;
