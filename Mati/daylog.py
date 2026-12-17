"""
Today's conversation, as a transcript. Append-only, one day at a time.

    python3 -m Mati.daylog              # today, as a log
    python3 -m Mati.daylog --day 2026-10-24
    python3 -m Mati.daylog --days       # which days exist

⚠️ WHY THIS EXISTS. The active recall that makes "say that again" work needs a
separate record for the day, and it should read like a transcript or log.

The episode store cannot answer it: the worker commits an episode tens of
seconds after the reply, so a replay typed straight after a cut-off reply would
hand back the PREVIOUS answer. An in-memory register fixes the timing and dies
with the process. This is the record: it survives a restart, it is one day,
and it reads like what it is.

⚠️ A TABLE, NOT A PLAINTEXT FILE, AND THE DIFFERENCE IS NOT COSMETIC. A log
file in `.cache` would be a transcript of someone's conversation sitting
unencrypted on disk, beside a notes store whose whole point is that bodies are
sealed. "Nothing leaves this machine" is not the same as "anything may be
written in the clear on it". The rows are sealed exactly as notes are; the
TRANSCRIPT is a rendering.

⚠️ AND IT IS NEVER IMPRINTED. Imprinting the day's log into the field
overnight sounds like consolidation, and it was preregistered and run:

    A per-turn   1/8      B nightly   0/8      C control (no imprint)   8/8

Batching the day into one imprint scores zero, and the control is the
finding: **imprinting at all is what destroys addressability**. `rest()` does
the thing that works — `promote()` then reindex. This module records; it does
not imprint.
"""

from __future__ import annotations

import argparse
import datetime as dt
import sqlite3
import sys

from . import vault

TABLE = "day_log"

_DDL = """
CREATE TABLE IF NOT EXISTS day_log (
    at    TEXT NOT NULL,
    day   TEXT NOT NULL,
    who   TEXT NOT NULL,
    text  TEXT NOT NULL,
    note  TEXT,
    ref   TEXT
);
CREATE INDEX IF NOT EXISTS day_log_day ON day_log (day, at);
"""

# Who is speaking. ⚠️ Not a name — a role. The person's name belongs in the
# profile, and a transcript that hard-codes it cannot be read by anyone else.
THEM = "them"
MATI = "mati"
OPENER = "opener"
_UNREAD = ("replay", OPENER)


def _db(db_path=None):
    from . import bridge
    return bridge.NOTES_DB_PATH if db_path is None else db_path


def _conn(db_path=None):
    conn = sqlite3.connect(_db(db_path))
    conn.executescript(_DDL)
    # ⚠️ ALTER … ADD COLUMN failing means `ref` is already there, which is the
    # usual case (as in `bridge._ensure_schema`).
    try:
        conn.execute(f"ALTER TABLE {TABLE} ADD COLUMN ref TEXT")
    except sqlite3.OperationalError as e:
        if "duplicate column" not in str(e).lower():
            raise
    return conn


# ⚠️ HOW FAR BACK A QUESTION CAN REACH. Limited to TODAY, last night's
# conversation would be structurally invisible — not ranked low, not gated out,
# never queried — and Mati, pressed, would find it in the verbatim and still
# say it had not had the conversation.
#
# ⚠️ BOUNDED, because the transcript grows forever and this runs on a turn. A
# week is what "did we talk about this recently" means; older than that is the
# episode store's and `notes.search`'s job, which is what they are for.
DAYS_BACK = 7


def today(now=None):
    """The day key. Local, because a person's day is local."""
    return (now or dt.datetime.now()).strftime("%Y-%m-%d")


def recent_days(n=DAYS_BACK, now=None):
    """The last `n` day keys, newest first, including today."""
    base = now or dt.datetime.now()
    return [(base - dt.timedelta(days=i)).strftime("%Y-%m-%d")
            for i in range(max(1, int(n)))]


def when_said(day, now=None):
    """"earlier today", "last night", "on Tuesday" — how a person says it.

    ⚠️ MATI HAS TO BE ABLE TO NAME WHEN, or "we talked about this" is a claim
    with no handle on it. A date string is not how anyone refers to a
    conversation they had.
    """
    base = now or dt.datetime.now()
    try:
        d = dt.datetime.strptime(day, "%Y-%m-%d").date()
    except (TypeError, ValueError):
        return "recently"
    delta = (base.date() - d).days
    if delta <= 0:
        return "earlier today"
    if delta == 1:
        return "last night"          # the common case, and what people say
    if delta < 7:
        return f"on {d.strftime('%A')}"
    return d.strftime("on %-d %B")


def append(who, text, note=None, db_path=None, now=None, ref=None):
    """Add one line. Returns the day it was filed under, or None.

    ⚠️ NEVER RAISES INTO A TURN. A transcript that can break a conversation is
    worse than no transcript — this is a record of what happened, not part of
    making it happen.
    """
    text = " ".join((text or "").split())
    if not text:
        return None
    try:
        when = now or dt.datetime.now()
        conn = _conn(db_path)
        try:
            conn.execute(
                f"INSERT INTO {TABLE} (at, day, who, text, note, ref) "
                "VALUES (?,?,?,?,?,?)",
                (when.isoformat(timespec="seconds"), today(when), who,
                 # ⚠️ SEALED, like a note body. See the module note.
                 vault.seal(text), note, ref))
            conn.commit()
        finally:
            conn.close()
        return today(when)
    except Exception:
        return None


def rows(day=None, db_path=None, limit=None):
    """The day's lines, oldest first. [] if the vault is locked."""
    day = day or today()
    # ⚠️ MIGRATE BEFORE READING, AND DO NOT READ READ-ONLY. `ref` is newer than
    # the table, and a read-only SELECT naming it fails on an older store —
    # swallowed, that would return [] while `days()` reported lines for the
    # same day. A silent [] from a record that exists is worse than an error:
    # "say that again" would quietly stop working and nothing would say why.
    try:
        _conn(db_path).close()
    except Exception:
        pass
    try:
        conn = sqlite3.connect(f"file:{_db(db_path)}?mode=ro", uri=True)
    except sqlite3.Error:
        return []
    try:
        got = conn.execute(
            f"SELECT at, who, text, note, ref FROM {TABLE} WHERE day=? "
            "ORDER BY at, rowid" + (f" LIMIT {int(limit)}" if limit else ""),
            (day,)).fetchall()
    except sqlite3.Error as e:
        # ⚠️ SAY SO. A bare `return []` hides a broken record: it reads
        # exactly like a day with nothing in it.
        print(f"  [daylog] cannot read {day}: {e}", file=sys.stderr)
        return []
    finally:
        conn.close()
    out = []
    for at, who, text, note, ref in got:
        try:
            out.append({"at": at, "who": who, "text": vault.open_body(text),
                        "note": note, "ref": ref})
        except Exception:
            continue            # a sealed line with no key is skipped, not faked
    return out


THREAD_EXCHANGES = 3
THREAD_CHARS = 500


def recent(day=None, db_path=None, k=THREAD_EXCHANGES):
    d = day or today()
    rs = [dict(r, day=d) for r in rows(d, db_path)
          if r.get("note") not in _UNREAD]
    while rs and rs[-1]["who"] == THEM:
        rs.pop()
    starts = [i for i, r in enumerate(rs) if r["who"] == THEM
              and (i == 0 or rs[i - 1]["who"] != THEM)]
    if not starts or k <= 0:
        return []
    return rs[starts[-k] if len(starts) >= k else starts[0]:]


def thread(day=None, db_path=None, k=THREAD_EXCHANGES, cap=THREAD_CHARS):
    msgs = []
    for r in recent(day, db_path, k):
        role = "user" if r["who"] == THEM else "assistant"
        t = r["text"] if len(r["text"]) <= cap else \
            r["text"][:cap].rstrip() + "…"
        if msgs and msgs[-1]["role"] == role:
            msgs[-1]["content"] += "\n" + t
        else:
            msgs.append({"role": role, "content": t})
    return msgs


def last_reply(day=None, db_path=None):
    """The last thing Mati said today, or None.

    ⚠️ THIS IS WHAT "SAY THAT AGAIN" READS. It must not return a line that was
    itself a replay, or asking twice would echo the echo rather than reaching
    the answer — `note='replay'` marks those and they are skipped.
    """
    for r in reversed(rows(day, db_path)):
        if r["who"] == MATI and r.get("note") not in _UNREAD:
            return r["text"]
    return None


def find(query, day=None, db_path=None, k=4):
    """Lines from the day that share the question's rarer words.

    ⚠️ THIS IS WHY THE DAY LOG IS WORTH CONSULTING AND NOT JUST READING: Mati
    needs a record it can refer to, and should remember better than a person
    does.

    ⚠️ AND IT HOLDS WHAT THE EPISODE STORE DOES NOT YET. Every turn becomes an
    episode, but after the reply, so the latest exchanges may not be in the
    store yet, and a locked vault keeps them out. The day log has them,
    because it records what was SAID.

    Lexical, like `notes.search`, for the reason that path is primary:
    field addressing scores 4/111 against lexical's 93/111.
    """
    from .desk import rarer
    want = rarer(query)
    if not want:
        return []
    # ⚠️ ACROSS DAYS UNLESS ONE IS NAMED. `day=None` means "the last
    # `DAYS_BACK` days", or last night's conversation would be unreachable;
    # passing a day still pins it to that day, which is what `transcript()` and
    # the CLI want.
    days = [day] if day else recent_days()
    hits = []
    for d in days:
        for r in rows(d, db_path):
            if r.get("note") == OPENER:
                continue
            n = len(want & rarer(r["text"]))
            if n:
                # ⚠️ The day travels with the hit, or Mati can quote the words
                # and not say when they were said.
                hits.append((n, dict(r, day=d)))
    # Most overlap first, then most recent — `days` is already newest-first, so
    # a stable sort on the count alone keeps recency as the tiebreak.
    hits.sort(key=lambda t: -t[0])
    return [r for _n, r in hits[:k]]


def block(query, day=None, db_path=None, k=3, recent_k=0):
    """What was said about this recently, for the prompt. "" if nothing.

    ⚠️⚠️ NOT "NOT MEMORY". Labelling the transcript "not memory, just what was
    said in this session" — to stop Mati claiming to remember something that
    is not an episode yet — guards against a small error and
    causes a much worse one: asked about the previous night's conversation,
    Mati finds it and says it did not have the conversation.

    ⚠️ A SEALED VERBATIM TRANSCRIPT IS THE STRONGEST EVIDENCE MATI HAS, not
    the weakest. Whether a turn has reached the episode store yet says
    nothing about whether the conversation happened.

    ⚠️ AND IMPRINTING THIS INTO THE FIELD IS NOT THE FIX — preregistered and
    run: nightly 0/8, per-turn 1/8, no-imprint control 8/8. Imprinting does
    not change a provenance label, so Mati would hold the memory and still deny
    it, which is the failure `continuity.py` exists for.
    """
    got = find(query, day, db_path, k=k)
    if recent_k:
        seen = {(r.get("day"), r["at"], r["text"]) for r in got}
        got = got + [r for r in recent(day, db_path, k=recent_k)
                     if (r.get("day"), r["at"], r["text"]) not in seen]
        got.sort(key=lambda r: (r.get("day") or "", r["at"]))
    if not got:
        return ""
    lines = []
    for r in got:
        said = when_said(r.get("day") or today())
        who = "you said" if r["who"] == THEM else "I said"
        lines.append(f"  {said}, {r['at'][11:16]} — {who}: {r['text'][:200]}"
                     + (f"   [file: {r['ref']}]" if r.get("ref") else ""))
    return ("<what_we_said>\nThese are our own words, from my transcript of "
            "the conversations we have actually had. This IS something you "
            "lived — you were there, and this is the record of it. Say when "
            "it was if it helps them place it. You may quote it exactly; it "
            "is what was said.\n"
            + "\n".join(lines) + "\n</what_we_said>")


def days(db_path=None, limit=14):
    """Which days have a transcript, newest first."""
    try:
        conn = sqlite3.connect(f"file:{_db(db_path)}?mode=ro", uri=True)
    except sqlite3.Error:
        return []
    try:
        return [(d, n) for d, n in conn.execute(
            f"SELECT day, count(*) FROM {TABLE} GROUP BY day "
            f"ORDER BY day DESC LIMIT {int(limit)}")]
    except sqlite3.Error:
        return []
    finally:
        conn.close()


def transcript(day=None, db_path=None, width=78):
    """The day, rendered as a log."""
    got = rows(day, db_path)
    from . import lifetime
    head = lifetime.day_heading(day or today(), lifetime.born(db_path))
    if not got:
        return f"{head}\n  nothing said yet."
    import textwrap
    out = [head, ""]
    for r in got:
        clock = r["at"][11:16]
        tag = "them " if r["who"] == THEM else "mati"
        body = r["text"] + (f"  ({r['note']})" if r.get("note") else "")
        wrapped = textwrap.wrap(body, width - 13) or [""]
        out.append(f"  {clock}  {tag}  {wrapped[0]}")
        for more in wrapped[1:]:
            out.append(" " * 15 + more)
    return "\n".join(out)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--day", default=None, help="YYYY-MM-DD, default today")
    ap.add_argument("--days", action="store_true", help="which days exist")
    a = ap.parse_args(argv)
    if not vault.unlocked():
        vault.unlock(reason="read the day log")
    if a.days:
        for d, n in days():
            print(f"  {d}  {n} lines")
        return 0
    print(transcript(a.day))
    return 0


if __name__ == "__main__":
    sys.exit(main())
