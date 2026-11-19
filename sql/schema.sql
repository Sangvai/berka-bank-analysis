CREATE TABLE account (
    account_id INTEGER PRIMARY KEY,
    district_id INTEGER NOT NULL,
    frequency TEXT NOT NULL CHECK (frequency IN
        ('POPLATEK MESICNE', 'POPLATEK TYDNE', 'POPLATEK PO OBRATU')),
    opened_date TEXT NOT NULL
);

CREATE TABLE loan (
    loan_id INTEGER PRIMARY KEY,
    account_id INTEGER NOT NULL UNIQUE REFERENCES account (account_id),
    loan_date TEXT NOT NULL,
    amount_minor INTEGER NOT NULL CHECK (amount_minor > 0),
    duration_months INTEGER NOT NULL CHECK (duration_months > 0),
    payment_minor INTEGER NOT NULL CHECK (payment_minor >= 0),
    status TEXT NOT NULL CHECK (status IN ('A', 'B', 'C', 'D'))
);

CREATE TABLE ledger (
    trans_id INTEGER PRIMARY KEY,
    account_id INTEGER NOT NULL REFERENCES account (account_id),
    trans_date TEXT NOT NULL,
    month_start TEXT GENERATED ALWAYS AS (substr(trans_date, 1, 7) || '-01') STORED,
    type TEXT NOT NULL CHECK (type IN ('PRIJEM', 'VYDAJ', 'VYBER')),
    operation TEXT,
    amount_minor INTEGER NOT NULL CHECK (amount_minor >= 0),
    balance_minor INTEGER NOT NULL,
    k_symbol TEXT,
    bank TEXT,
    partner_account TEXT
);
