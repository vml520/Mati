from __future__ import annotations

import hashlib
import hmac
import os
import sqlite3

from . import bridge

TABLE = "positions"
MIN_AT = 10.0
END_SLACK = 30.0


def _conn(db_path=None):
    conn = sqlite3.connect(db_path or bridge.NOTES_DB_PATH, timeout=30)
    conn.execute(f"CREATE TABLE IF NOT EXISTS {TABLE} ("
                 f"key TEXT PRIMARY KEY, at REAL NOT NULL, length REAL, "
                 f"updated TEXT)")
    return conn


def _identity(url):
    url = str(url or "")
    if url.startswith("/media/file/"):
        from . import local_media
        path = local_media.path_for(url.rsplit("/", 1)[-1])
        if not path:
            return None
        try:
            real = os.path.realpath(path)
            return f"file:{real}:{os.path.getsize(real)}"
        except OSError:
            return None
    if url.startswith(("https://", "http://")):
        return url
    return None


def _key(url):
    ident = _identity(url)
    if not ident:
        return None
    from . import vault
    try:
        k = vault.key()
    except Exception:
        return None
    sub = hmac.new(k, b"media-positions", hashlib.sha256).digest()
    return hmac.new(sub, ident.encode(), hashlib.sha256).hexdigest()


def finished(at, length):
    return bool(length) and at >= min(length - END_SLACK, 0.97 * length)


def save(url, at, length=None, db_path=None):
    key = _key(url)
    if not key:
        return False
    try:
        at = float(at)
        length = float(length) if length else None
    except (TypeError, ValueError):
        return False
    conn = _conn(db_path)
    try:
        if at < MIN_AT or finished(at, length):
            conn.execute(f"DELETE FROM {TABLE} WHERE key = ?", (key,))
        else:
            conn.execute(f"INSERT OR REPLACE INTO {TABLE} "
                         f"(key, at, length, updated) VALUES (?,?,?,?)",
                         (key, at, length, bridge._now()))
        conn.commit()
        return True
    finally:
        conn.close()


def place(url, db_path=None):
    key = _key(url)
    if not key:
        return None
    conn = _conn(db_path)
    try:
        row = conn.execute(f"SELECT at, length FROM {TABLE} WHERE key = ?",
                           (key,)).fetchone()
    finally:
        conn.close()
    if not row or row[0] < MIN_AT or finished(row[0], row[1]):
        return None
    return float(row[0])


def forget(url, db_path=None):
    key = _key(url)
    if not key:
        return False
    conn = _conn(db_path)
    try:
        conn.execute(f"DELETE FROM {TABLE} WHERE key = ?", (key,))
        conn.commit()
        return True
    finally:
        conn.close()


def clock(seconds):
    s = int(seconds)
    h, m = divmod(s // 60, 60)
    return f"{h}:{m:02d}:{s % 60:02d}" if h else f"{m}:{s % 60:02d}"


def attach(said, restart=False, db_path=None):
    if not isinstance(said, dict) or not said.get("play_video"):
        return said
    video = said["play_video"]
    try:
        if restart:
            forget(video.get("url"), db_path=db_path)
            return said
        at = place(video.get("url"), db_path=db_path)
    except Exception:
        return said
    if not at:
        return said
    say = (said.get("say") or "").rstrip()
    return dict(said, play_video=dict(video, start=at),
                say=(f"{say} Carrying on from {clock(at)}; say “from the "
                     f"beginning” to start over."))
