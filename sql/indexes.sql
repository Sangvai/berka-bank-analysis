-- Primary keys index account joins. The unique loan account ID indexes its foreign key.
CREATE INDEX ledger_account_month_snapshot
    ON ledger (account_id, month_start, trans_date DESC, trans_id DESC);
CREATE INDEX ledger_account_date
    ON ledger (account_id, trans_date, trans_id);
