import json
import sqlite3
import time
import uuid
from contextlib import contextmanager
from . import config

SCHEMA = """
CREATE TABLE IF NOT EXISTS rooms (code TEXT PRIMARY KEY, created REAL, superlatives TEXT);
CREATE TABLE IF NOT EXISTS readings (
  id TEXT PRIMARY KEY, name TEXT, room_code TEXT, source TEXT, tracks TEXT, reading TEXT,
  is_decoy INTEGER DEFAULT 0, created REAL);
CREATE TABLE IF NOT EXISTS blind_trials (
  id INTEGER PRIMARY KEY AUTOINCREMENT, reading_id TEXT, decoy_id TEXT, chose_own INTEGER, created REAL);
CREATE TABLE IF NOT EXISTS guesses (
  id INTEGER PRIMARY KEY AUTOINCREMENT, room_code TEXT, guesser_id TEXT, target_id TEXT,
  guessed_id TEXT, n_options INTEGER, created REAL);
CREATE TABLE IF NOT EXISTS tipi (reading_id TEXT PRIMARY KEY, scores TEXT, created REAL);
CREATE TABLE IF NOT EXISTS meta (k TEXT PRIMARY KEY, v TEXT);
CREATE TABLE IF NOT EXISTS ratings (reading_id TEXT PRIMARY KEY, stars INTEGER, created REAL);
"""


@contextmanager
def conn():
    c = sqlite3.connect(config.DB_PATH)
    c.row_factory = sqlite3.Row
    try:
        yield c
        c.commit()
    finally:
        c.close()


def init():
    with conn() as c:
        c.executescript(SCHEMA)


def new_id():
    return uuid.uuid4().hex[:12]


def save_reading(name, tracks, reading, source, room_code=None, is_decoy=False):
    rid = new_id()
    with conn() as c:
        c.execute("INSERT INTO readings VALUES (?,?,?,?,?,?,?,?)",
                  (rid, name, room_code, source, json.dumps(tracks), json.dumps(reading), int(is_decoy), time.time()))
    return rid


def _row(r):
    if r is None:
        return None
    d = dict(r)
    d["tracks"] = json.loads(d["tracks"])
    d["reading"] = json.loads(d["reading"])
    return d


def get_reading(rid):
    with conn() as c:
        return _row(c.execute("SELECT * FROM readings WHERE id=?", (rid,)).fetchone())


def room_readings(code):
    with conn() as c:
        return [_row(r) for r in c.execute("SELECT * FROM readings WHERE room_code=? ORDER BY created", (code,))]


def other_readings(rid, limit=20):
    """Candidate decoys: real people first, never another reading by the same name (could be the same person)."""
    with conn() as c:
        return [_row(r) for r in c.execute(
            "SELECT * FROM readings WHERE id<>? AND lower(name)<>(SELECT lower(name) FROM readings WHERE id=?) "
            "ORDER BY is_decoy, RANDOM() LIMIT ?", (rid, rid, limit))]


def secret() -> bytes:
    """Per-installation key for opaque tokens (kept in the DB so it survives restarts)."""
    import secrets as _s
    with conn() as c:
        row = c.execute("SELECT v FROM meta WHERE k='secret'").fetchone()
        if row:
            return row[0].encode()
        v = _s.token_hex(32)
        c.execute("INSERT INTO meta VALUES ('secret', ?)", (v,))
        return v.encode()
