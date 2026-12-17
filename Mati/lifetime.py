from __future__ import annotations

import argparse
import datetime as dt
import sqlite3
import sys

BORN_KEY = "born"


def _db(db_path=None):
    from . import bridge
    return bridge.NOTES_DB_PATH if db_path is None else db_path


def _local(iso):
    if not iso:
        return None
    try:
        t = dt.datetime.fromisoformat(str(iso))
    except (TypeError, ValueError):
        return None
    if t.tzinfo is None:
        t = t.replace(tzinfo=dt.timezone.utc)
    return t.astimezone()


def born(db_path=None, save=True):
    from . import config as C
    try:
        kept = C._settings().get(BORN_KEY)
    except Exception:
        kept = None
    if kept:
        return _local(kept)
    from .bridge import EPISODE_SOURCE
    try:
        conn = sqlite3.connect(f"file:{_db(db_path)}?mode=ro", uri=True)
        try:
            row = conn.execute(
                "SELECT MIN(wall_created) FROM notes WHERE source = ?",
                (EPISODE_SOURCE,)).fetchone()
        finally:
            conn.close()
    except sqlite3.Error:
        return None
    first = row[0] if row else None
    if not first:
        return None
    if save:
        try:
            C.save_settings(**{BORN_KEY: first})
        except Exception:
            pass
    return _local(first)


def _day_of(when):
    if isinstance(when, dt.datetime):
        return (when if when.tzinfo else
                when.replace(tzinfo=dt.timezone.utc)).astimezone().date()
    if isinstance(when, dt.date):
        return when
    t = _local(when)
    return t.date() if t else None


def age_days(when=None, b=None):
    b = born() if b is None else b
    d = _day_of(when if when is not None else dt.datetime.now().astimezone())
    if b is None or d is None:
        return None
    return (d - b.date()).days


def months_days(when=None, b=None):
    b = born() if b is None else b
    d = _day_of(when if when is not None else dt.datetime.now().astimezone())
    if b is None or d is None or d < b.date():
        return None
    bd = b.date()
    m = (d.year - bd.year) * 12 + d.month - bd.month
    if d.day < bd.day:
        m -= 1
    y, mo = bd.year + (bd.month - 1 + m) // 12, (bd.month - 1 + m) % 12 + 1
    last = (dt.date(y + (mo == 12), mo % 12 + 1, 1) - dt.timedelta(days=1)).day
    anchor = dt.date(y, mo, min(bd.day, last))
    return m, (d - anchor).days


def _n(k, word):
    return f"{k} {word}{'' if k == 1 else 's'}"


def age_words(when=None, b=None):
    a = age_days(when, b)
    if a is None:
        return None
    if a < 0:
        return "before I was born"
    if a == 0:
        return "the day I was born"
    return f"{_n(a, 'day')} old"


def age_long(when=None, b=None):
    short = age_words(when, b)
    md = months_days(when, b)
    if not short or not md or md[0] < 1:
        return short
    m, d = md
    return f"{short} — {_n(m, 'month')}" + (f" and {_n(d, 'day')}" if d else "")


def date_words(when):
    d = _day_of(when)
    return f"{d.day} {d:%B %Y}" if d else ""


def day_heading(day, b=None):
    try:
        d = dt.date.fromisoformat(day)
    except (TypeError, ValueError):
        return str(day)
    head = f"{d:%A} {d.day} {d:%B %Y}"
    words = age_words(d, b)
    return f"{head} — {words}" if words else head


def _main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.parse_args(argv)
    b = born(save=False)
    if b is None:
        print("  not born yet: no conversation is in the store")
        return 0
    print(f"  born {date_words(b)} at {b:%H:%M} — today {age_long(None, b)}")
    return 0


if __name__ == "__main__":
    sys.exit(_main())
