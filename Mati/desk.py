from __future__ import annotations

import datetime as dt
import re
import sqlite3

TABLE = "desk_items"
DESK_DAYS = 7
MATERIAL_WORDS = 300
LONG_WORDS = 600
FRAMING_WORDS = 60
SECTION_WORDS = 200
BLOCK_SECTIONS = 2
SHOW_WORDS = int(SECTION_WORDS * 1.5)
OUTLINE_LINES = 8

_MEMORY = {}
_DOC = (r"(?:article|text|paper|essay|piece|chapter|manuscript|document|"
        r"draft|story|report|post|letter|transcript|section|passage)")
_REFERS = re.compile(rf"\b(?:the|this|that|your|my|its)\s+(?:\w+\s+)?{_DOC}s?\b",
                     re.I)
_ADDRESSED = re.compile(
    r"\?|\b(?:you|your|here'?s|here is|this|these|read|look|tell me|what do|"
    r"thoughts|opinion|discuss|summari[sz]e)\b", re.I)
_DONE = re.compile(
    rf"\b(?:(?:done|finished|through)\s+with\s+(?:the|this|that|my)\s+"
    rf"(?:\w+\s+)?{_DOC}|clear\s+(?:the|your|my)\s+desk)\b", re.I)


def _now():
    return dt.datetime.now().isoformat(timespec="seconds")


def _db(db_path=None):
    from . import bridge
    return bridge.NOTES_DB_PATH if db_path is None else db_path


def _conn(db_path=None):
    conn = sqlite3.connect(_db(db_path))
    conn.execute(f"CREATE TABLE IF NOT EXISTS {TABLE} (item_id INTEGER "
                 "PRIMARY KEY AUTOINCREMENT, at TEXT, session TEXT, title "
                 "TEXT, body TEXT, words INTEGER, status TEXT)")
    return conn


def _seal(t):
    from . import vault
    return vault.seal(t)


def _open(t):
    from . import vault
    return vault.open_body(t)


def _paragraphs(text):
    t = (text or "").replace("\r\n", "\n").strip()
    ps = [p.strip() for p in re.split(r"\n\s*\n", t) if p.strip()]
    if len(ps) < 3:
        ps = [p.strip() for p in t.split("\n") if p.strip()]
    return ps


def _words(t):
    return len((t or "").split())


def split(text):
    ps = _paragraphs(text)
    n = _words(text)
    if n < MATERIAL_WORDS or (len(ps) < 3 and n < LONG_WORDS):
        return text, None
    lead, tail = [], []
    if len(ps) > 1 and _words(ps[0]) <= FRAMING_WORDS \
            and _ADDRESSED.search(ps[0]):
        lead = [ps.pop(0)]
    if len(ps) > 1 and _words(ps[-1]) <= FRAMING_WORDS \
            and _ADDRESSED.search(ps[-1]):
        tail = [ps.pop()]
    material = "\n\n".join(ps)
    if _words(material) < MATERIAL_WORDS // 2:
        return text, None
    return " ".join(lead + tail), material


def _heading(p):
    return 0 < _words(p) <= 12 and not re.search(r"[.!?]\s*$", p)


def title_of(material):
    first = _paragraphs(material)[0] if material else ""
    if _heading(first):
        return first.strip(" #*\"“”")
    return " ".join((material or "").split()[:6]).rstrip(".,;:") + "…"


def placeholder(item):
    return (f"[pasted: “{item['title']}” — {item['words']:,} words, on "
            "your desk]")


_PLACE = re.compile(r"\s*\[pasted: “[^”]*” — [\d,]+ words, on your desk\]\s*")


def strip(text):
    return _PLACE.sub(" ", text or "").strip()


def take(text, session="default", keep=True, db_path=None):
    framing, material = split(text)
    if material is None:
        return text, None
    item = put(material, session=session, keep=keep, db_path=db_path)
    rest = placeholder(item)
    return (f"{framing}\n\n{rest}" if framing else rest), item


def put(material, session="default", keep=True, title=None, db_path=None):
    title = title or title_of(material)
    words = _words(material)
    for it in items(db_path=db_path, session=session):
        if it["body"] == material:
            _touch(it, session, db_path)
            return it
    if not keep:
        iid = -(len(_MEMORY) + 1)
        _MEMORY[iid] = {"id": iid, "at": _now(), "session": session,
                        "title": title, "body": material, "words": words,
                        "status": "open"}
        return _MEMORY[iid]
    conn = _conn(db_path)
    try:
        cur = conn.execute(
            f"INSERT INTO {TABLE} (at, session, title, body, words, status) "
            "VALUES (?,?,?,?,?,?)",
            (_now(), session, _seal(title), _seal(material), words, "open"))
        conn.commit()
        iid = cur.lastrowid
    finally:
        conn.close()
    return {"id": iid, "at": _now(), "session": session, "title": title,
            "body": material, "words": words, "status": "open"}


def _touch(it, session, db_path=None):
    if it["id"] < 0:
        it["at"], it["session"] = _now(), session
        return
    conn = _conn(db_path)
    try:
        conn.execute(f"UPDATE {TABLE} SET at=?, session=? WHERE item_id=?",
                     (_now(), session, it["id"]))
        conn.commit()
    finally:
        conn.close()


def items(db_path=None, session=None, days=DESK_DAYS):
    since = (dt.datetime.now() - dt.timedelta(days=days)).isoformat(
        timespec="seconds")
    out = [dict(v) for v in _MEMORY.values()
           if v["status"] == "open" and v["at"] >= since
           and (session is None or v["session"] == session)]
    try:
        conn = _conn(db_path)
        try:
            got = conn.execute(
                f"SELECT item_id, at, session, title, body, words FROM {TABLE}"
                " WHERE status='open' AND at>=? ORDER BY at DESC, item_id DESC",
                (since,)).fetchall()
        finally:
            conn.close()
    except sqlite3.Error:
        got = []
    for iid, at, sess, title, body, words in got:
        try:
            out.append({"id": iid, "at": at, "session": sess,
                        "title": _open(title), "body": _open(body),
                        "words": words, "status": "open"})
        except Exception:
            continue
    return sorted(out, key=lambda x: x["at"], reverse=True)


def done(db_path=None):
    n = 0
    for v in _MEMORY.values():
        if v["status"] == "open":
            v["status"] = "done"
            n += 1
    conn = _conn(db_path)
    try:
        n += conn.execute(f"UPDATE {TABLE} SET status='done' WHERE "
                          "status='open'").rowcount
        conn.commit()
    finally:
        conn.close()
    return n


def done_request(text):
    return bool(_DONE.search(text or ""))


def current(text, session="default", db_path=None):
    from .projects import stems
    got = items(db_path=db_path)
    if not got:
        return None
    today = dt.date.today().isoformat()
    want = stems(text)
    for it in got:
        if it["at"][:10] == today and it["session"] == session:
            return it
        if _REFERS.search(text or "") or len(want & stems(it["title"])) >= 2:
            return it
        if want and any(len(want & stems(s)) >= 2
                        for s in sections(it["body"])):
            return it
    return None


def sections(body, size=SECTION_WORDS):
    from .projects import sentences
    out, cur = [], []
    ps = _paragraphs(body)
    if len(ps) > 1 and _heading(ps[0]):
        ps = ps[1:]
    for p in ps:
        parts = [p] if _words(p) <= size * 1.5 else sentences(p)
        for x in parts:
            if cur and _words(" ".join(cur + [x])) > size \
                    and _words(" ".join(cur)) >= size // 4:
                out.append(" ".join(cur))
                cur = []
            cur.append(x)
        if cur and _words(" ".join(cur)) >= size * 0.6:
            out.append(" ".join(cur))
            cur = []
    if cur:
        out.append(" ".join(cur))
    return out


_ORD = {"first": 1, "second": 2, "third": 3, "fourth": 4, "fifth": 5,
        "sixth": 6, "seventh": 7, "eighth": 8, "ninth": 9, "tenth": 10,
        "last": -1}


def _asked_part(text, n):
    t = (text or "").lower()
    m = re.search(r"\b(?:section|part|paragraph)\s+(\d{1,2})\b", t)
    if m and 1 <= int(m.group(1)) <= n:
        return int(m.group(1)) - 1
    m = re.search(r"\b(first|second|third|fourth|fifth|sixth|seventh|eighth|"
                  r"ninth|tenth|last)\s+(?:section|part|paragraph|argument|"
                  r"point)\b", t)
    if m:
        k = _ORD[m.group(1)]
        return n - 1 if k == -1 else (k - 1 if k <= n else None)
    return None


def _cut(t, words):
    w = t.split()
    return t if len(w) <= words else " ".join(w[:words]) + " …"


def rarer(text):
    from .projects import _STOP, _stem
    return {_stem(w) for w in re.findall(r"[a-z0-9áéíóúñü]+",
                                         (text or "").lower())
            if len(w) >= 4 and w not in _STOP}


def block(text, session="default", db_path=None):
    it = current(text, session, db_path)
    if not it:
        return "", None
    return compose(it, text), it


def compose(it, text, summaries=None):
    from .projects import sentences
    secs = sections(it["body"])
    if summaries is not None and len(summaries) != len(secs):
        summaries = None
    if summaries:
        first = [" ".join(s.split()) for s in summaries]
        head = "Each section in one line:"
    else:
        first = [_cut((sentences(s) or [s])[0], 25) for s in secs]
        head = "How each section opens:"
    want = rarer(text)
    asked = _asked_part(text, len(secs))
    scored = []
    for i, s in enumerate(secs):
        have = rarer(s) | (rarer(summaries[i]) if summaries else set())
        scored.append((len(want & have), -i, i))
    pick = [] if asked is None else [asked]
    for n, _, i in sorted(scored, reverse=True):
        if len(pick) >= BLOCK_SECTIONS:
            break
        if n and i not in pick:
            pick.append(i)
    if not pick:
        pick = [0]
    lines = [f"  {i + 1}. {f}" for i, f in enumerate(first[:OUTLINE_LINES])]
    if len(first) > OUTLINE_LINES:
        lines.append(f"  … {len(first) - OUTLINE_LINES} more sections")
    shown = "\n".join(f"[section {i + 1}]\n{_cut(secs[i], SHOW_WORDS)}"
                      for i in sorted(pick))
    return (f"<on_my_desk>\nA text they gave me to discuss, held on my desk "
            f"— not read into memory. Only these parts of it are in front of "
            f"me now.\nTitle: {it['title']} — {it['words']:,} words, "
            f"{len(secs)} sections.\n{head}\n"
            + "\n".join(lines) + f"\n\n{shown}\n</on_my_desk>")


def ack(item):
    n = len(sections(item["body"]))
    return (f"It's on my desk: “{item['title']}” — {item['words']:,} words, "
            f"{n} section{'s' if n != 1 else ''}. I have not read it into "
            "memory; I can look at any part of it while we talk. What would "
            "you like to start with?")
