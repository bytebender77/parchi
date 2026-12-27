"""SQLite schema and connections. Money is stored in paise and quantities in pieces, as integers."""
import os
import sqlite3
from contextlib import contextmanager
from pathlib import Path

SCHEMA = """
CREATE TABLE IF NOT EXISTS customers(
  id INTEGER PRIMARY KEY, shop TEXT NOT NULL, person TEXT NOT NULL, phone TEXT UNIQUE NOT NULL,
  area TEXT, state_code TEXT NOT NULL, gstin TEXT, credit_limit INTEGER NOT NULL, terms_days INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS products(
  sku TEXT PRIMARY KEY, name TEXT NOT NULL, category TEXT NOT NULL, size REAL, family TEXT, mrp REAL,
  price INTEGER NOT NULL, gst INTEGER NOT NULL, hsn TEXT NOT NULL, case_size INTEGER NOT NULL,
  words TEXT NOT NULL, on_hand INTEGER NOT NULL, reserved INTEGER NOT NULL DEFAULT 0,
  CHECK(reserved >= 0 AND on_hand >= reserved));
CREATE TABLE IF NOT EXISTS orders(
  id INTEGER PRIMARY KEY, customer_id INTEGER NOT NULL REFERENCES customers(id),
  status TEXT NOT NULL CHECK(status IN ('asking','held','ready','confirmed','dispatched','cancelled')),
  created_at TEXT NOT NULL, deliver_on TEXT, auto INTEGER NOT NULL DEFAULT 0,
  confirmed_at TEXT, dispatched_at TEXT);
CREATE TABLE IF NOT EXISTS messages(
  id INTEGER PRIMARY KEY, customer_id INTEGER NOT NULL REFERENCES customers(id),
  direction TEXT NOT NULL CHECK(direction IN ('in','out')), text TEXT NOT NULL, at TEXT NOT NULL,
  status TEXT NOT NULL, order_id INTEGER REFERENCES orders(id), wa_id TEXT UNIQUE,
  notes TEXT NOT NULL DEFAULT '{}');
CREATE TABLE IF NOT EXISTS order_lines(
  id INTEGER PRIMARY KEY, order_id INTEGER NOT NULL REFERENCES orders(id), sku TEXT REFERENCES products(sku),
  said_qty REAL, unit TEXT, pieces INTEGER, state TEXT NOT NULL, problem TEXT,
  options TEXT NOT NULL DEFAULT '[]', reasons TEXT NOT NULL DEFAULT '[]', phrase TEXT NOT NULL DEFAULT '',
  spans TEXT NOT NULL DEFAULT '[]', message_id INTEGER REFERENCES messages(id), qty_checked INTEGER NOT NULL DEFAULT 0);
CREATE TABLE IF NOT EXISTS invoices(
  no TEXT PRIMARY KEY, order_id INTEGER UNIQUE NOT NULL REFERENCES orders(id), customer_id INTEGER NOT NULL,
  date TEXT NOT NULL, due TEXT NOT NULL, taxable INTEGER NOT NULL, cgst INTEGER NOT NULL, sgst INTEGER NOT NULL,
  igst INTEGER NOT NULL, round_off INTEGER NOT NULL, total INTEGER NOT NULL, paid INTEGER NOT NULL DEFAULT 0);
CREATE TABLE IF NOT EXISTS invoice_lines(
  invoice_no TEXT NOT NULL REFERENCES invoices(no), sku TEXT NOT NULL, name TEXT NOT NULL, hsn TEXT NOT NULL,
  pieces INTEGER NOT NULL, price INTEGER NOT NULL, gst INTEGER NOT NULL, taxable INTEGER NOT NULL, tax INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS payments(
  id INTEGER PRIMARY KEY, customer_id INTEGER NOT NULL, amount INTEGER NOT NULL CHECK(amount > 0), at TEXT NOT NULL,
  status TEXT NOT NULL CHECK(status IN ('claimed','received','rejected')), message_id INTEGER);
CREATE TABLE IF NOT EXISTS issues(
  id INTEGER PRIMARY KEY, customer_id INTEGER NOT NULL, message_id INTEGER, text TEXT NOT NULL,
  at TEXT NOT NULL, open INTEGER NOT NULL DEFAULT 1);
CREATE TABLE IF NOT EXISTS learned(
  customer_id INTEGER NOT NULL, phrase TEXT NOT NULL, sku TEXT NOT NULL, PRIMARY KEY(customer_id, phrase));
CREATE TABLE IF NOT EXISTS events(
  id INTEGER PRIMARY KEY, order_id INTEGER NOT NULL, at TEXT NOT NULL, who TEXT NOT NULL, what TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS settings(name TEXT PRIMARY KEY, value INTEGER NOT NULL);
CREATE INDEX IF NOT EXISTS i_msg ON messages(customer_id, id);
CREATE INDEX IF NOT EXISTS i_ord ON orders(customer_id, status);
CREATE INDEX IF NOT EXISTS i_line ON order_lines(order_id);
CREATE INDEX IF NOT EXISTS i_inv ON invoices(customer_id, due);
"""

TABLES = ("events", "learned", "issues", "payments", "invoice_lines", "invoices", "order_lines", "messages",
          "orders", "products", "customers", "settings")


def path() -> str:
    return os.environ.get("PARCHI_DB", str(Path(__file__).parent.parent / "parchi.db"))


def connect(where: str | None = None) -> sqlite3.Connection:
    con = sqlite3.connect(where or path(), isolation_level=None, timeout=10, check_same_thread=False)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA foreign_keys = ON")
    con.execute("PRAGMA journal_mode = WAL")
    con.executescript(SCHEMA)
    return con


@contextmanager
def tx(con: sqlite3.Connection):
    """One all-or-nothing change. BEGIN IMMEDIATE takes the write lock up front, so two
    people confirming at the same moment cannot both see the same free stock."""
    if con.in_transaction:                 # already inside a larger change
        yield con
        return
    con.execute("BEGIN IMMEDIATE")
    try:
        yield con
    except BaseException:
        con.execute("ROLLBACK")
        raise
    con.execute("COMMIT")
