"""SQLite store. The `ledger` table is append-only ground truth: reports are built from it,
never from what a model *says* it did (the anti-fabrication rule borrowed from jarvis-ai)."""
from __future__ import annotations

import sqlite3
from pathlib import Path

SCHEMA = """
CREATE TABLE IF NOT EXISTS leads(
  id INTEGER PRIMARY KEY, name TEXT NOT NULL, headline TEXT DEFAULT '', company TEXT DEFAULT '',
  profile_url TEXT UNIQUE, source TEXT DEFAULT '', status TEXT NOT NULL DEFAULT 'new',
  score INTEGER DEFAULT 0, notes TEXT DEFAULT '', created_at TEXT NOT NULL DEFAULT (datetime('now')),
  updated_at TEXT NOT NULL DEFAULT (datetime('now')));
CREATE TABLE IF NOT EXISTS outreach(
  id INTEGER PRIMARY KEY, lead_id INTEGER NOT NULL REFERENCES leads(id), kind TEXT NOT NULL,
  body TEXT NOT NULL, status TEXT NOT NULL DEFAULT 'draft', channel TEXT DEFAULT '',
  created_at TEXT NOT NULL DEFAULT (datetime('now')), approved_at TEXT, sent_at TEXT, error TEXT DEFAULT '');
CREATE TABLE IF NOT EXISTS replies(
  id INTEGER PRIMARY KEY, lead_id INTEGER NOT NULL REFERENCES leads(id), body TEXT NOT NULL,
  sentiment TEXT DEFAULT '', received_at TEXT NOT NULL DEFAULT (datetime('now')));
CREATE TABLE IF NOT EXISTS posts(
  id INTEGER PRIMARY KEY, topic TEXT DEFAULT '', hook TEXT DEFAULT '', body TEXT DEFAULT '',
  status TEXT NOT NULL DEFAULT 'idea', url TEXT DEFAULT '', impressions INTEGER DEFAULT 0,
  reactions INTEGER DEFAULT 0, comments INTEGER DEFAULT 0, created_at TEXT NOT NULL DEFAULT (datetime('now')),
  approved_at TEXT, posted_at TEXT);
CREATE TABLE IF NOT EXISTS ledger(
  id INTEGER PRIMARY KEY, ts TEXT NOT NULL DEFAULT (datetime('now','localtime')), actor TEXT NOT NULL,
  action TEXT NOT NULL, target_type TEXT DEFAULT '', target_id INTEGER, detail TEXT DEFAULT '', ok INTEGER DEFAULT 1);
CREATE TABLE IF NOT EXISTS memory(
  id INTEGER PRIMARY KEY, kind TEXT DEFAULT 'fact', content TEXT NOT NULL, approved INTEGER DEFAULT 0,
  created_at TEXT NOT NULL DEFAULT (datetime('now')));
CREATE TABLE IF NOT EXISTS kv(key TEXT PRIMARY KEY, value TEXT);
CREATE INDEX IF NOT EXISTS ix_ledger_ts ON ledger(ts);
CREATE INDEX IF NOT EXISTS ix_outreach_status ON outreach(status);
"""


def connect(path: Path | str) -> sqlite3.Connection:
    if str(path) != ":memory:":
        Path(path).parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(str(path), check_same_thread=False)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA foreign_keys=ON")
    con.executescript(SCHEMA)
    return con
