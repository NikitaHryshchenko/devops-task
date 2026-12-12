-- Таблиця відвідувань. IF NOT EXISTS — щоб міграція безпечно застосувалась
-- і до вже існуючої бази, створеної ще до появи міграцій.
CREATE TABLE IF NOT EXISTS visits (
    id         SERIAL PRIMARY KEY,
    visited_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    user_agent TEXT
);
