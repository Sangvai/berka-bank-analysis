"""Validate the original Berka files and rebuild a local SQLite database."""
import argparse
from contextlib import closing
import csv
from decimal import Decimal
from pathlib import Path
import sqlite3
from tempfile import NamedTemporaryFile

import pandas as pd

ROOT = Path(__file__).resolve().parent
RAW_DIR = ROOT / "data" / "raw"
DB_PATH = ROOT / "data" / "berka.sqlite"
SQL_DIR = ROOT / "sql"
EXPECTED_ROWS = {"account": 4500, "loan": 682, "trans": 1056320}
HEADERS = {
    "account": "account_id district_id frequency date".split(),
    "loan": "loan_id account_id date amount duration payments status".split(),
    "trans": "trans_id account_id date type operation amount balance k_symbol bank account".split(),
}
INSERTS = {
    "account": "INSERT INTO account VALUES (?, ?, ?, ?)",
    "loan": "INSERT INTO loan VALUES (?, ?, ?, ?, ?, ?, ?)",
    "trans": """INSERT INTO ledger (trans_id, account_id, trans_date, type, operation,
                                    amount_minor, balance_minor, k_symbol, bank, partner_account)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
}


def inspect_file(path, table):
    with path.open(encoding="utf-8-sig", newline="") as source:
        reader = csv.reader(source, delimiter=";", strict=True)
        if next(reader, []) != HEADERS[table]:
            raise ValueError(f"{path.name}: expected semicolon-delimited original header")
        count = 0
        for row in reader:
            if not row:
                continue
            if len(row) != len(HEADERS[table]):
                raise ValueError(f"{path.name}: invalid field count on line {reader.line_num}")
            count += 1
        return count


def minor_units(value):
    scaled = Decimal(value) * 100
    integer = int(scaled)
    if scaled != integer:
        raise ValueError(f"More than two decimal places in amount {value!r}")
    return integer


def parse_chunk(frame, table):
    raw = frame["date"].str.strip()
    if not raw.str.fullmatch(r"\d{6}").all():
        raise ValueError("Expected six-digit YYMMDD dates")
    frame["date"] = pd.to_datetime("19" + raw, format="%Y%m%d").dt.strftime("%Y-%m-%d")
    for row in frame.itertuples(index=False, name=None):
        if table == "account":
            account_id, district, frequency, date = row
            yield int(account_id), int(district), frequency.strip(), date
        elif table == "loan":
            loan_id, account_id, date, amount, duration, payment, status = row
            yield (int(loan_id), int(account_id), date, minor_units(amount),
                   int(duration), minor_units(payment), status.strip())
        else:
            trans_id, account_id, date, code, operation, amount, balance, symbol, bank, other = row
            yield (int(trans_id), int(account_id), date, code.strip(), operation.strip() or None,
                   minor_units(amount), minor_units(balance), symbol.strip() or None,
                   bank.strip() or None, other.strip() or None)


def load_table(conn, path, source_name, expected):
    try:
        chunks = pd.read_csv(path, sep=";", encoding="utf-8-sig", dtype=str,
                             keep_default_na=False, chunksize=100_000)
        for chunk in chunks:
            conn.executemany(INSERTS[source_name], parse_chunk(chunk, source_name))
    except (ValueError, sqlite3.IntegrityError, ArithmeticError) as error:
        raise ValueError(f"{path.name}: {error}") from error
    table = "ledger" if source_name == "trans" else source_name
    id_column = {"ledger": "trans_id", "account": "account_id", "loan": "loan_id"}[table]
    date_column = {"ledger": "trans_date", "account": "opened_date", "loan": "loan_date"}[table]
    count, unique, start, end = conn.execute(
        f"SELECT count(*), count(DISTINCT {id_column}), min({date_column}),"
        f" max({date_column}) FROM {table}"
    ).fetchone()
    if count != expected or unique != expected:
        raise ValueError(f"{table}: source {expected:,}, loaded {count:,}, unique IDs {unique:,}")
    if start < "1993-01-01" or end > "1998-12-31":
        raise ValueError(f"{table}: dates outside Berka observation years: {start} to {end}")
    print(f"{table:7} source={expected:>9,} loaded={count:>9,} unique IDs={unique:>9,}  {start} to {end}")


def validate_relationships(conn):
    for table, date_column in [("loan", "loan_date"), ("ledger", "trans_date")]:
        unmatched, before_open = conn.execute(
            f"""SELECT count(*) FILTER (WHERE a.account_id IS NULL),
                       count(*) FILTER (WHERE x.{date_column} < a.opened_date)
                FROM {table} AS x LEFT JOIN account AS a USING (account_id)"""
        ).fetchone()
        print(f"{table}: {unmatched:,} unmatched account IDs; {before_open:,} rows dated before opening")
        if unmatched:
            raise ValueError(f"{table}: unmatched account IDs")
    for table, field in [("loan", "status"), ("account", "frequency"), ("ledger", "type")]:
        counts = dict(conn.execute(f"SELECT {field}, count(*) FROM {table} GROUP BY {field}"))
        print(f"{table}.{field}: {counts}")


def rebuild(raw_dir, db_path, allow_subset=False):
    paths = {table: raw_dir / f"{table}.asc" for table in HEADERS}
    missing = [path.name for path in paths.values() if not path.is_file()]
    if missing:
        raise ValueError(f"Missing in {raw_dir}: {', '.join(missing)}. See README for source.")
    counts = {table: inspect_file(path, table) for table, path in paths.items()}
    for table, count in counts.items():
        if not count or (not allow_subset and count != EXPECTED_ROWS[table]):
            raise ValueError(f"{table}.asc: found {count:,} rows; expected {EXPECTED_ROWS[table]:,}")
    db_path.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(prefix=".berka-", suffix=".sqlite", dir=db_path.parent,
                            delete=False) as handle:
        staged_path = Path(handle.name)
    try:
        with closing(sqlite3.connect(staged_path)) as conn, conn:
            conn.execute("PRAGMA foreign_keys = ON")
            conn.executescript((SQL_DIR / "schema.sql").read_text(encoding="utf-8"))
            for table, path in paths.items():
                load_table(conn, path, table, counts[table])
            validate_relationships(conn)
            index_sql = (SQL_DIR / "indexes.sql").read_text(encoding="utf-8")
            conn.executescript(index_sql)
            conn.execute("ANALYZE")
            if conn.execute("PRAGMA quick_check").fetchone()[0] != "ok":
                raise ValueError("SQLite quick_check failed")
        # SQLite publishes the validated copy in a transaction. This also
        # works on Windows when the existing database is open for reading.
        with closing(sqlite3.connect(staged_path)) as source, closing(
            sqlite3.connect(db_path, timeout=15)
        ) as destination:
            source.backup(destination)
    finally:
        staged_path.unlink(missing_ok=True)
    print(f"Ready: {db_path}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--raw-dir", type=Path, default=RAW_DIR)
    parser.add_argument("--db", type=Path, default=DB_PATH)
    parser.add_argument("--allow-subset", action="store_true", help="Use only for test fixtures.")
    args = parser.parse_args()
    try:
        rebuild(args.raw_dir, args.db, args.allow_subset)
    except (OSError, ValueError, csv.Error, sqlite3.Error) as error:
        parser.exit(1, f"Import failed: {error}\n")


if __name__ == "__main__":
    main()
