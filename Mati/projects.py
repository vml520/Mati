"""
Projects: a task with a target and a path, kept in the notes store.

    python3 -m Mati.projects                 the open projects
    python3 -m Mati.projects --show 3        one project, as Mati would say it

The rules: every task is a project, handled with a target and a path in
mind. Mati confirms when a step is done, holds every option until a choice is
confirmed, and keeps a record of all advice and its result, so it offers
something again only if necessary.

⚠️ WHY THIS EXISTS. An episode records what was SAID, not what was DECIDED,
and the field chooses memories by when, not what. So a finished step can be
stored and still not count, and a 3B asked to help with a plan fills the gap
with its standard checklist.

So, as `brief.py` says of targets: **state, not memory.** What is open, done,
chosen and already suggested is kept here, said in code when the project
comes up, and used to stop a reply re-advising what is settled.

⚠️ NOTHING HERE IS UPDATED IN PLACE OR DELETED. One append-only log per
project; the current state is folded from it, so "when did we rule out
flying?" stays answerable (`brief.py`, `correction.py`, `agenda.py`).

⚠️ MATI NEVER SETTLES ANYTHING ITSELF. A step becomes done, an option chosen,
a suggestion declined, only on the person's confirmation — one question at a
time, through `asks.py`. Code spots the sentence; it does not decide.

⚠️ SHOWN IN THE RESPONSE WINDOW, ON REQUEST, AND NOWHERE ELSE (the user). No
drawer, no report section, no notification.

⚠️ THE PERSON'S WORDS ARE SEALED (`text`, `evidence`), like every other
column a person supplied. See `vault.SEALED_COLUMNS`.
"""

from __future__ import annotations

import argparse
import json
import datetime as dt
import re
import sqlite3
import sys

from . import accents

P_TABLE = "projects"
L_TABLE = "project_log"

# What a log entry is about.
TITLE, TARGET, STEP, OPTION, ADVICE, STATUS = (
    "title", "target", "step", "option", "advice", "status")
PARENT, PART, SPLIT = "parent", "part", "split"
ASKED, SITUATION, UNKNOWN, PLANNED = "asked", "situation", "unknown", "planned"
PROPOSED = "proposed by the plan"
KIND = "kind"

# Their states. ⚠️ A step that was never settled is `open`; only the person
# makes one `done`. Advice starts as `given` and gets its result later.
OPEN, NEXT, DONE, DROPPED = "open", "next", "done", "dropped"
HELD, CHOSEN, NOT_CHOSEN = "held", "chosen", "not chosen"
GIVEN, ALREADY_DONE, DECLINED, TAKEN, NO_ANSWER, SUPERSEDED = (
    "given", "already done", "declined", "taken", "no answer", "superseded")
MET, WITHDRAWN = "met", "withdrawn"

# Advice in any of these states must not be offered again unasked.
SETTLED = {DONE, ALREADY_DONE, DECLINED, NOT_CHOSEN, TAKEN, SUPERSEDED}

PENDING_KEY = "project_pending"
ASK_KIND = "project"
MAX_ADVICE_PER_REPLY = 10


# ── storage ──────────────────────────────────────────────────────────────────

def _db(db_path=None):
    from . import bridge
    return bridge.NOTES_DB_PATH if db_path is None else db_path


def _conn(db_path=None):
    conn = sqlite3.connect(_db(db_path), timeout=30)
    conn.execute(f"""CREATE TABLE IF NOT EXISTS {P_TABLE} (
            project_id INTEGER PRIMARY KEY,
            opened     TEXT NOT NULL)""")
    conn.execute(f"""CREATE TABLE IF NOT EXISTS {L_TABLE} (
            entry_id   INTEGER PRIMARY KEY,
            project_id INTEGER NOT NULL,
            kind       TEXT NOT NULL,
            ref        INTEGER,
            parent     INTEGER,
            text       TEXT,
            state      TEXT,
            evidence   TEXT,
            at         TEXT NOT NULL)""")
    conn.execute(f"CREATE INDEX IF NOT EXISTS idx_{L_TABLE}_project "
                 f"ON {L_TABLE} (project_id, entry_id)")
    return conn


def _now():
    return dt.datetime.now().astimezone().isoformat(timespec="seconds")


def _seal(text):
    """Encrypt a person-supplied field. Pass-through with no vault set up."""
    if text is None:
        return None
    from . import vault
    try:
        return vault.seal(text)
    except Exception:
        # ⚠️ A LOCKED VAULT MUST NOT LOSE WHAT SOMEONE JUST SETTLED — the
        # `brief.py` reasoning: `migrate_tables` closes the plaintext window
        # at the next start.
        return text


# ⚠️ EVERY TURN READS EVERY OPEN PROJECT'S LOG, and opening a sealed value is
# an `openssl` process. The plaintext is kept by its ciphertext, as
# `notes._open_cached` does for memories; a sealed value never changes.
_OPENED = {}


def _open(text):
    if text is None:
        return None
    got = _OPENED.get(text)
    if got is not None:
        return got
    from . import vault
    try:
        got = vault.open_body(text)
    except Exception:
        return text
    if len(_OPENED) > 4000:
        _OPENED.clear()
    _OPENED[text] = got
    return got


def open_project(title, target=None, evidence=None, db_path=None):
    """Start a project. Returns its id."""
    conn = _conn(db_path)
    try:
        cur = conn.execute(f"INSERT INTO {P_TABLE} (opened) VALUES (?)",
                           (_now(),))
        pid = cur.lastrowid
        conn.commit()
    finally:
        conn.close()
    log(pid, TITLE, text=_clean(title), evidence=evidence, db_path=db_path)
    log(pid, STATUS, state=OPEN, db_path=db_path)
    if target:
        log(pid, TARGET, text=_clean(target), evidence=evidence,
            db_path=db_path)
    return pid


def log(project_id, kind, text=None, state=None, ref=None, parent=None,
        evidence=None, db_path=None):
    """Append one entry. Returns its id. ⚠️ The only write there is."""
    conn = _conn(db_path)
    try:
        cur = conn.execute(
            f"INSERT INTO {L_TABLE} (project_id, kind, ref, parent, text, "
            f"state, evidence, at) VALUES (?,?,?,?,?,?,?,?)",
            (project_id, kind, ref, parent, _seal(text), state,
             _seal(evidence), _now()))
        eid = cur.lastrowid
        conn.commit()
        return eid
    finally:
        conn.close()


def state(project_id, db_path=None):
    """The project as it stands, folded from its log. None if there is none.

    An entry with no `ref` adds an item; an entry with a `ref` changes that
    item's state and carries the sentence that changed it.
    """
    conn = _conn(db_path)
    try:
        opened = conn.execute(f"SELECT opened FROM {P_TABLE} WHERE "
                              f"project_id=?", (project_id,)).fetchone()
        if not opened:
            return None
        rows = conn.execute(
            f"SELECT entry_id, kind, ref, parent, text, state, evidence, at "
            f"FROM {L_TABLE} WHERE project_id=? ORDER BY entry_id",
            (project_id,)).fetchall()
    finally:
        conn.close()
    p = {"id": project_id, "opened": opened[0], "title": None, "target": None,
         "status": OPEN, "items": {}, "touched": opened[0], "parent": None,
         "part": None, "split": None, "asked": [], "situation": [],
         "planned": False, "target_proposed": False, "kind": None}
    for eid, kind, ref, parent, text, st, ev, at in rows:
        text, ev = _open(text), _open(ev)
        p["touched"] = at
        p["last"] = eid
        if kind == TITLE:
            p["title"] = text
            p["opened_with"] = ev
        elif kind == TARGET:
            p["target"] = text
            p["target_proposed"] = ev == PROPOSED
        elif kind == ASKED:
            p["asked"] = [q for q in (text or "").split("\n") if q]
        elif kind == SITUATION:
            p["situation"].append(text)
        elif kind == PLANNED:
            p["planned"] = True
        elif kind == STATUS:
            p["status"] = st
        elif kind == PARENT:
            p["parent"] = int(st) if (st or "").isdigit() else None
        elif kind == PART:
            p["part"] = st
        elif kind == SPLIT:
            p["split"] = st
        elif kind == KIND:
            p["kind"] = st
        elif ref is None:
            p["items"][eid] = {"id": eid, "kind": kind, "text": text,
                               "state": st, "parent": parent, "at": at,
                               "evidence": ev, "history": [(st, at, ev)]}
        elif ref in p["items"]:
            it = p["items"][ref]
            it["state"] = st
            if ev:
                it["evidence"] = ev
            it["settled_at"] = at
            it["history"].append((st, at, ev))
    return p


def _of(p, kind, states=None):
    return [it for it in p["items"].values() if it["kind"] == kind
            and (states is None or it["state"] in states)]


def open_projects(db_path=None):
    """Every project still open, most recently touched first."""
    conn = _conn(db_path)
    try:
        ids = [r[0] for r in conn.execute(f"SELECT project_id FROM {P_TABLE}")]
    finally:
        conn.close()
    out = [p for p in (state(i, db_path) for i in ids)
           if p and p["status"] == OPEN]
    return sorted(out, key=lambda p: p["touched"], reverse=True)


# ── words ────────────────────────────────────────────────────────────────────

# ⚠️ MATCHING IS ON CONTENT WORDS, and these carry no subject. "Help me with
# my move" and "help me with my letter" share `help`; that is not a match.
_STOP = {
    "the", "a", "an", "and", "or", "but", "of", "to", "in", "on", "at", "for",
    "with", "by", "from", "as", "is", "are", "was", "were", "be", "been",
    "it", "its", "this", "that", "these", "those", "there", "here", "what",
    "which", "who", "how", "why", "when", "where", "do", "does", "did", "i",
    "me", "my", "we", "our", "you", "your", "he", "she", "they", "them",
    "his", "her", "their", "will", "would", "could", "should", "can", "may",
    "might", "must", "shall", "have", "has", "had", "not", "no", "yes", "so",
    "if", "then", "than", "also", "just", "about", "into", "out", "up",
    "down", "over", "some", "any", "all", "each", "more", "most", "very",
    "really", "let", "lets", "get", "got", "make", "made", "help", "work",
    "need", "want", "like", "thing", "things", "going", "go", "start",
    "now", "today", "time", "please", "great", "good", "okay", "ok", "sure",
    "thanks", "thank", "well", "one", "first", "next", "step", "steps",
    "project", "plan", "able", "way", "much", "many", "know", "think",
    "sound", "sounds", "right", "already", "ready", "done", "too",
}


def _stem(w):
    for suf in ("ing", "ed", "es", "s"):
        if len(w) > len(suf) + 3 and w.endswith(suf) and not w.endswith("ss"):
            return w[:-len(suf)]
    return w


def stems(text):
    """The content words of `text`, crudely stemmed. A set."""
    out = set()
    for w in re.findall(r"[a-z]+", accents.fold(text)):
        if len(w) >= 3 and w not in _STOP:
            out.add(_stem(w))
    return out


def _overlap(a, b):
    """How much of `b`'s content `a` carries: (shared count, share of b)."""
    sa, sb = stems(a), stems(b)
    if not sb:
        return 0, 0.0
    shared = sa & sb
    return len(shared), len(shared) / len(sb)


def _clean(text, cap=200):
    t = " ".join((text or "").replace("**", "").split()).strip(" :-–—")
    return t[:cap].rstrip() + ("…" if len(t) > cap else "")


def _yours(title):
    """"my garden redesign" → "your garden redesign": said back to the person."""
    t = title or "this"
    return re.sub(r"\b(my|our)\b", lambda m: "your", t, flags=re.I)


def _theirs(title):
    """"my garden redesign" → "their garden redesign", for the model.

    ⚠️ NEVER "your" IN A BLOCK ADDRESSED TO MATI. Second person in a block
    written to the assistant is read as being about the assistant, and comes
    back out as a claim about the person — see the waking block's history.
    """
    t = title or "this"
    return re.sub(r"\b(my|our|your)\b", lambda m: "their", t, flags=re.I)


# ── which project a turn is about ────────────────────────────────────────────

# The project a session was last about, so a follow-up with no project words
# ("I have all the paperwork ready") still lands on it. In memory only: a new
# process starts with no assumption.
_POINTER = {}
# ⚠️ AND ONLY FOR A WHILE. "Dinner is ready" an hour later is not about the
# move; a follow-up within a few minutes usually is.
POINTER_SECONDS = 10 * 60


def about(text, session="default", db_path=None, in_hand=None):
    """The open project this message names, or None.

    ⚠️ BY ITS OWN NAME, NOT BY ONE WORD. Two shared content words with the
    title or target — "the redesign of my garden" is about "my garden
    redesign", and "redesign the logo" is not. A one-word title needs that
    word.
    """
    best, best_n = None, (0, 0)
    words = stems(text)
    for p in open_projects(db_path):
        titled = len(words & stems(p["title"]))
        if (in_hand is not None and p["id"] != in_hand["id"]
                and not titled):
            continue
        key = stems(p["title"]) | stems(p["target"])
        n = len(words & key)
        need = 1 if len(stems(p["title"])) == 1 else (2 if titled else 3)
        score = (n, -len(stems(p["title"]) - words))
        if n >= need and score > best_n:
            best, best_n = p, score
    if best:
        _point(session, best["id"])
    return best


def _norm(title):
    return " ".join(re.findall(r"[a-z0-9áéíóúñü]+", (title or "").lower()))


def _titled(title, db_path=None):
    want = _norm(title)
    for p in open_projects(db_path):
        if want and _norm(p["title"]) == want:
            return p
    return None


def _point(session, pid):
    import time
    _POINTER[session] = (pid, time.time())


def pointed(session="default", db_path=None):
    """The project this session was last about, if it is still open."""
    import time
    got = _POINTER.get(session)
    if not got or time.time() - got[1] > POINTER_SECONDS:
        return None
    p = state(got[0], db_path)
    return p if p and p["status"] == OPEN else None


# ── reading: said in code ────────────────────────────────────────────────────

def _day(at):
    try:
        return dt.datetime.fromisoformat(at).strftime("%-d %b")
    except Exception:
        return ""


def next_step(p):
    nxt = _of(p, STEP, {NEXT})
    if nxt:
        return nxt[-1]
    open_ = _of(p, STEP, {OPEN})
    return open_[0] if open_ else None


_WHERE_SAID = {}


def where_once(p, session="default"):
    if p is None:
        return ""
    key = (session, p["id"])
    line = where_we_are(p)
    if not line or _WHERE_SAID.get(key) == line:
        return ""
    _WHERE_SAID[key] = line
    return line


def where_we_are(p):
    """One or two lines: what is settled, what is open, what is next. "" if
    nothing is recorded yet."""
    # ⚠️ STEPS ONLY. A suggestion confirmed as done also adds a done step
    # with its words, so counting the suggestion too would say it twice.
    done = _of(p, STEP, {DONE})
    held = [o for o in _of(p, OPTION, {HELD})]
    nxt = next_step(p)
    bits = []
    if done:
        bits.append("; ".join(f"{_clean(d['text'], 80)} — done"
                              f" ({_day(d.get('settled_at') or d['at'])})"
                              for d in done[-4:]))
    if held:
        bits.append("still choosing between "
                    + " · ".join(_clean(o["text"], 40) for o in held[:4]))
    if nxt:
        bits.append(f"next: {_clean(nxt['text'], 100).rstrip('.')}")
    if not bits:
        return ""
    return f"Where we are with {_yours(p['title'])}: " + "; ".join(bits) + "."


def view(p):
    """The whole project, for the response window. ⚠️ ONLY ON REQUEST."""
    aim = p["target"] or "not said yet — tell me what it is aimed at"
    if p["target"] and p.get("target_proposed"):
        aim += " (my proposal — tell me if it is not what you want)"
    L = [f"{_yours(p['title']).capitalize()} — opened {_day(p['opened'])}",
         f"Aimed at: {aim}"]
    if p.get("kind"):
        L.append(f"Kind: {p['kind']}")
    if p.get("parent"):
        up = state(p["parent"])
        if up:
            L.append(f"Part of: {_yours(up['title'])}")
    kids = children(p["id"])
    if kids:
        L.append("Parts, each a project of its own: " + ", ".join(
            k.get("part") or _yours(k["title"]) for k in kids))

    def section(head, items, show):
        if items:
            L.append("")
            L.append(head)
            for it in items:
                L.append("  - " + show(it))

    def when(it):
        d = _day(it.get("settled_at") or it["at"])
        ev = it.get("evidence")
        return f" ({d}" + (f' — “{_clean(ev, 70)}”' if ev else "") + ")"

    if p.get("situation"):
        section("What you told me", p["situation"], lambda t: _clean(t, 300))
    elif p.get("asked"):
        section("What I asked, before planning — not answered yet",
                p["asked"], lambda q: _clean(q, 160))

    section("Done", _of(p, STEP, {DONE}), lambda s: _clean(s["text"]) + when(s))
    section("Next", _of(p, STEP, {NEXT}), lambda s: _clean(s["text"]))
    section("Still open", _of(p, STEP, {OPEN}), lambda s: _clean(s["text"]))
    section("Still to find out", _of(p, UNKNOWN, {OPEN}),
            lambda u: _clean(u["text"]))
    held = _of(p, OPTION, {HELD})
    section("Choices held, none confirmed", held,
            lambda o: _clean(o["text"]))
    section("Decided", _of(p, OPTION, {CHOSEN}),
            lambda o: _clean(o["text"]) + when(o))
    section("Ruled out", _of(p, OPTION, {NOT_CHOSEN})
            + [a for a in _of(p, ADVICE) if a["state"] == DECLINED],
            lambda o: _clean(o["text"]) + when(o))
    advice = _of(p, ADVICE)
    section("What I have suggested, and what came of it", advice,
            lambda a: f"{_clean(a['text'], 140)} ({_day(a['at'])}) — "
                      f"{'no answer yet' if a['state'] == GIVEN else a['state']}")
    return "\n".join(L)


def spoken(p):
    from .speech import count_words
    done = _of(p, STEP, {DONE})
    left = _of(p, STEP, {NEXT, OPEN})
    total = len(done) + len(left)
    out = f"The record of {_yours(p['title'])} is on the screen."
    if not total:
        return out + " No steps are set yet."
    if not left:
        return out + (f" All {count_words(total)} steps are done."
                      if total > 1 else " Its one step is done.")
    out += (f" It is at step {count_words(len(done) + 1)} of "
            f"{count_words(total)}")
    nxt = next_step(p)
    if nxt:
        out += f": {_clean(nxt['text'], 100).rstrip('.')}"
    return out + "."


def prompt_block(p):
    """What the model is handed. ⚠️ THE GUARD, NOT THIS, IS WHAT HOLDS —
    an instruction to a 3B is a hope; this only aims its advice."""
    settled = []
    for t_ in ([s["text"] for s in _of(p, STEP, {DONE})]
               + [a["text"] for a in _of(p, ADVICE) if a["state"] in SETTLED]
               + [o["text"] for o in _of(p, OPTION, {NOT_CHOSEN})]):
        if t_ and t_ not in settled:
            settled.append(t_)
    nxt = next_step(p)
    lines = [f"<computed>",
             f"This is about the person's project: {_theirs(p['title'])}."]
    if p.get("target"):
        lines.append(f"It is aimed at: {p['target']}")
    if settled:
        lines.append("Already settled — do not suggest any of these again: "
                     + "; ".join(_clean(t, 90) for t in settled[-8:]) + ".")
    held = _of(p, OPTION, {HELD})
    if held:
        lines.append("Options still open, none chosen: "
                     + "; ".join(_clean(o["text"], 60) for o in held) + ".")
    if nxt:
        lines.append(f"The next step is: {_clean(nxt['text'], 120)}. "
                     "Help with that.")
    lines.append("</computed>")
    return "\n".join(lines)


# ── the guard on the reply ───────────────────────────────────────────────────

# A sentence shaped like advice. ⚠️ ONLY THESE ARE EVER REMOVED: "your
# paperwork is ready" is a statement and stays; "research the documents you
# need" is advice and goes, if that is settled.
_ADVICE = re.compile(
    r"\b(you (should|could|might|may want to|can|need to|will need to|"
    r"'ll need to|ought to|must)|i (recommend|suggest|would suggest|advise)|"
    r"consider|make sure|start by|be sure to|it'?s (a good idea|worth|"
    r"important) to|don'?t forget to|remember to|(the )?(first|next) step|"
    r"try to|look into|research|check (with|whether|if|that|the|on)|"
    r"contact|apply for|gather|prepare|book|schedule|visit|reach out|"
    r"find out|get in touch)\b", re.I)
_LIST_ITEM = re.compile(r"^\s*(?:[-*•]|\d+[.)])\s+(.+)$")
# ⚠️ A REQUEST TO HEAR IT AGAIN — not the word "again". "Let's work on my
# garden redesign again" means resume, and turning the guard off for it let every
# settled suggestion back through (caught by replaying a real conversation).
_AGAIN = re.compile(
    r"\b(repeat|say (that|it|them) again|tell me again|remind me what|"
    r"what (did|have) you (suggest|say|recommend)|what were (the|your) "
    r"(options|suggestions)|(your|the) suggestions again)\b", re.I)


def _advice_like(sentence):
    return bool(_ADVICE.search(sentence or "")) or bool(
        _LIST_ITEM.match(sentence or ""))


def _same(sentence, item_text):
    """Does `sentence` say `item_text` again? Two shared content words, and
    at least half of the item's."""
    n, share = _overlap(sentence, item_text)
    need = 1 if len(stems(item_text)) == 1 else 2
    return n >= need and share >= 0.5


def guard(p, user_text=""):
    """A predicate for `voice.ReplyFilter`: True drops the sentence.

    ⚠️ OFFERED AGAIN ONLY IF NECESSARY, which means only when asked: a
    message asking to repeat or recall the suggestions turns the guard off.
    Advice with no answer yet is not settled, so it can be said again.
    """
    if p is None or _AGAIN.search(user_text or ""):
        return None
    settled = ([s["text"] for s in _of(p, STEP, {DONE, DROPPED})]
               + [s["evidence"] for s in _of(p, STEP, {DONE})
                  if s.get("evidence")]
               + [a["text"] for a in _of(p, ADVICE) if a["state"] in SETTLED]
               + [o["text"] for o in _of(p, OPTION, {NOT_CHOSEN})])
    settled = [t for t in settled if t]
    if not settled:
        return None

    def drop(sentence):
        return _advice_like(sentence) and any(_same(sentence, t)
                                              for t in settled)
    return drop


_CLAIM = re.compile(
    r"\bkept\s+(?:it\s+)?as\s+(?:a|an|your)\s+(?:new\s+)?(?:project|goal|plan|"
    r"task)\b"
    r"|\b(?:saved|added|recorded|logged|filed|stored)\s+(?:it\s+|this\s+|that\s+)?"
    r"(?:as|to|in|under)\s+(?:a\s+|an\s+|your\s+|the\s+)?(?:new\s+)?(?:projects?|"
    r"goals?|tasks?)\b"
    r"|\bi(?:'ve|\s+have|\s+just|\s+have\s+just|'ve\s+just)?\s+(?:created|"
    r"started|opened|saved|kept|set\s+up|added|logged|recorded|marked|updated|"
    r"closed|finished)\b[^.!?]{0,60}?\b(?:project|goal|task)s?\b"
    r"|\b(?:project|goal|task)\s+(?:has\s+been|is\s+now|was)\s+(?:created|"
    r"started|opened|saved|kept|set\s+up|added|updated|marked|recorded|"
    r"closed|finished)\b"
    r"|\bthe\s+target\s+for\s+(?:your|the|this|my)\b"
    r"|\bwhere\s+we\s+are\s+with\s+\S"
    r"|\b(?:i(?:'ve|\s+have)\s+)?marked\s+[^.!?]{0,60}?\bas\s+(?:done|"
    r"finished|complete|withdrawn)\b"
    r"|\b(?:i(?:'ll|\s+will|\s+shall|'m\s+going\s+to|\s+am\s+going\s+to)|"
    r"we(?:'ll|\s+will))\s+"
    r"(?:also\s+|now\s+|just\s+|go\s+ahead\s+and\s+|make\s+sure\s+to\s+|"
    r"be\s+sure\s+to\s+)*(?:add|keep|save|create|open|set\s+up|log|record|"
    r"mark|update|note|put(?!\s+together)|file|store|track|nest)\b"
    r"[^.!?]{0,80}?\b(?:projects?|goals?|tasks?|project\s+list)\b"
    r"|\blet(?:'s|\s+us)\s+(?:keep|add|save|file|store|nest|record|log|track|"
    r"put(?!\s+together))\b[^.!?]{0,80}?\b(?:projects?|goals?|tasks?|"
    r"project\s+list)\b"
    r"|\b(?:updated|new|current|revised)\s+(?:list\s+of\s+(?:projects|goals|"
    r"tasks)|(?:project|goal|task)\s+list)\b"
    r"|\(since\s+\d{1,2}\s+[A-Z][a-z]{2}\)"
    r"|\bkept\s+under\s+[^.!?]{1,60}?\bprojects?\b", re.I)


def false_claim(sentence):
    return bool(_CLAIM.search(sentence or ""))


def reply_guard(p, user_text=""):
    settled = guard(p, user_text) if p is not None else None

    def drop(sentence):
        return false_claim(sentence) or bool(settled and settled(sentence))
    return drop


# ── writing: what Mati suggested ─────────────────────────────────────────────

def advice_in(reply):
    """The suggestions in a reply: list items, and sentences shaped like
    advice. In order, without repeats."""
    out = []
    for line in (reply or "").splitlines():
        m = _LIST_ITEM.match(line)
        if m:
            out.append(_clean(m.group(1)))
            continue
        for s in re.split(r"(?<=[.!?])\s+", line.strip()):
            if _ADVICE.search(s) and len(stems(s)) >= 2:
                out.append(_clean(s))
    seen, uniq = [], []
    for a in out:
        if a and not any(_same(a, b) and _same(b, a) for b in seen):
            seen.append(a)
            uniq.append(a)
    return uniq[:MAX_ADVICE_PER_REPLY]


def record_advice(p, reply, db_path=None):
    """Log what this reply suggested. ⚠️ Mati's own words are logged as said;
    whether it came to anything is the person's to say. Returns the count."""
    have = [a["text"] for a in _of(p, ADVICE)]
    n = 0
    for a in advice_in(reply):
        if any(_same(a, h) and _same(h, a) for h in have):
            continue
        log(p["id"], ADVICE, text=a, state=GIVEN, db_path=db_path)
        have.append(a)
        n += 1
    return n


# ── writing: what the person says ────────────────────────────────────────────

_SETTLE = re.compile(
    r"\b(i\s*(?:have|'ve|ve|got|already have|already got)\b.{0,60}?"
    r"\b(?:ready|done|finished|sorted|complete|completed|submitted|sent|"
    r"booked|filed|gathered|collected|together|in order)\b"
    r"|\b(?:is|are|'s|was|were)\s+(?:all\s+)?(?:ready|done|finished|sorted|"
    r"complete|booked|submitted|sent|filed)\b"
    r"|\bi\s+(?:already\s+)?(?:did|finished|completed|booked|sent|submitted|"
    r"filed|bought|paid|applied|called|emailed|visited|gathered|got)\b"
    r"|\balready\s+(?:did|done|have|got|booked|sent))", re.I)
_CHOOSE = re.compile(
    r"\b(?:let'?s\s+(?:go with|take|do|use|pick)|i(?:'ll| will)\s+(?:go with|"
    r"take|use|pick)|i\s+(?:chose|choose|picked|prefer|decided on|'ll take)|"
    r"we(?:'ll| will)\s+go with)\s+(.{2,60}?)(?:[.!?,]|$)", re.I)
_DECLINE = re.compile(
    r"\b(?:i(?:'d| would)\s+rather\s+not|i\s+don'?t\s+want\s+to|"
    r"i(?:'m| am)\s+not\s+going\s+to|rule\s+out|i\s+won'?t)\s+(.{2,60}?)"
    r"(?:[.!?,]|$)", re.I)
_HALT = re.compile(
    r"\b(not\s+(?:right\s+)?now|later|another\s+time|some\s+other\s+time|"
    r"let'?s\s+(?:stop|pause|break)|i(?:'ll| will)\s+(?:come back|get back|"
    r"pick (?:this|it) up|continue|let you know|find out|look into|research|"
    r"check|think (?:about|it over)|figure|talk to|ask|get you|give you|"
    r"send you|bring|report back)|(?:when|once|after)\s+i(?:'m| am)?\s+"
    r"(?:come back|get back|back|return|have|know|find out|hear)|let\s+me\s+"
    r"(?:do\s+(?:some|more|a\s+(?:bit|little)\s+(?:of\s+)?)?research|"
    r"research|look\s+into|find\s+out|think\s+(?:about|on|it)|check\s+"
    r"(?:on|with|into)|figure|get\s+back|talk\s+to|ask|sleep\s+on)|"
    r"do\s+(?:some|more|a\s+bit\s+of)\s+research|get\s+back\s+to\s+you|"
    r"sleep\s+on\s+it|think\s+it\s+over|i\s+(?:need|have)\s+to\s+(?:research|"
    r"find\s+out|look\s+into|think\s+(?:about|it)|figure|ask|talk\s+to|"
    r"check\s+(?:on|with)|gather|wait)|(?:that'?s|that\s+is)\s+(?:all|it|"
    r"enough)\s+for\s+(?:now|today|tonight)|(?:have|need)\s+to\s+wait|"
    r"waiting\s+(?:on|for)|on\s+hold|tomorrow|next\s+week|i(?:'m| am)\s+"
    r"going\s+to\s+(?:make|do|work|go|take|step)|speak\s+(?:again\s+)?"
    r"(?:with you\s+)?(?:later|afterward|afterwards)|pause\s+(?:this|it|"
    r"here))\b", re.I)


_NOT_YET = re.compile(
    r"\b(?:when|once|after|if|until|unless|as\s+soon\s+as|before|whether)\b|"
    r"\b(?:will|going\s+to|gonna|plan\s+to|hope\s+to|want\s+to|need\s+to|"
    r"have\s+to|let\s+you\s+know)\b|'ll\b", re.I)


def _settled_in(text):
    for s in re.split(r"(?<=[.!?])\s+", text or ""):
        m = _SETTLE.search(s)
        if m and not _NOT_YET.search(s[:m.start()]):
            return True
    return False


def _open_items(p):
    """What a settling sentence could be about: open steps first, then
    suggestions with no answer."""
    return (_of(p, STEP, {NEXT, OPEN})
            + [a for a in _of(p, ADVICE) if a["state"] in (GIVEN, NO_ANSWER)])


def _propose(op, question, **payload):
    """Hold one proposal and ask about it. False if a question is waiting."""
    from . import asks, config as C
    if asks.pending():
        return False
    C.save_settings(**{PENDING_KEY: dict(payload, op=op)})
    if not asks.raise_(ASK_KIND, question):
        C.save_settings(**{PENDING_KEY: {}})
        return False
    return True


def notice(p, user_text, db_path=None):
    """After a reply: did the person settle, choose or rule something out?
    If so, ask — once. Returns the question asked, or None.

    ⚠️ CODE SPOTS THE SENTENCE; ONLY THE ANSWER CHANGES ANYTHING.
    """
    if p is None:
        return None
    t = " ".join((user_text or "").split())
    title = _yours(p["title"])
    m = _CHOOSE.search(t)
    if m:
        what = _clean(m.group(1), 60)
        held = [o for o in _of(p, OPTION, {HELD}) if _same(what, o["text"])
                or _same(o["text"], what)]
        q = f"Shall I make “{what}” your choice for {title}?"
        if _propose("choose", q, project=p["id"], option=(held[0]["id"]
                    if held else None), text=what, evidence=t):
            return q
        return None
    m = _DECLINE.search(t)
    if m:
        what = _clean(m.group(1), 60)
        q = f"Shall I rule out “{what}” for {title}?"
        hits = [it for it in _of(p, ADVICE) + _of(p, OPTION, {HELD})
                if it["state"] not in SETTLED and _overlap(what, it["text"])[0]]
        if _propose("decline", q, project=p["id"],
                    items=[it["id"] for it in hits], text=what, evidence=t):
            return q
        return None
    if _settled_in(t):
        cands = _open_items(p)
        strong = [c for c in cands if _overlap(t, c["text"])[0] >= 2]
        if len(strong) == 1:
            c = strong[0]
            q = f"Shall I mark “{_clean(c['text'], 90)}” as done for {title}?"
            ok = _propose("done", q, project=p["id"], item=c["id"],
                          evidence=t)
        else:
            # ⚠️ NOT A GUESS. "Paperwork" and "documents" do not match by
            # word, and the offline embeddings could not tell related from
            # unrelated reliably — so the person picks.
            pick = (strong or cands)[:5]
            listed = " ".join(f"{i}. {_clean(c['text'], 70)}"
                              for i, c in enumerate(pick, 1))
            q = (f"Which part of {title} is that? {listed}"
                 + (" — or say “new” and I will note it as done."
                    if pick else " Say “new” and I will note it as done."))
            ok = _propose("done", q, project=p["id"], item=None,
                          choices=[c["id"] for c in pick], evidence=t)
        return q if ok else None
    return None


_OWN = re.compile(r"^\s*(?:My report for|My morning report|Kept\b|Kept as|"
                  r"Where we are with|Open projects|Before I plan it|"
                  r"Thank you — that is what I needed)", re.I)


def _assistants_own(content):
    return bool(_OWN.search(content or ""))


def _task_title(history):
    """The task a halted session was about: the person's words that drew a
    multi-step reply, with the request framing taken off."""
    msgs = list(history or [])
    for i in range(len(msgs) - 1, 0, -1):
        if msgs[i].get("role") != "assistant":
            continue
        if _assistants_own(msgs[i].get("content")):
            continue
        if len(advice_in(msgs[i].get("content") or "")) < 2:
            continue
        ask = next((m.get("content") for m in reversed(msgs[:i])
                    if m.get("role") == "user"), None)
        if not ask:
            return None, None
        t = re.sub(r"^\s*(great|ok(ay)?|so|well|hi|hello|alright|right)\b[.!,]*"
                   r"\s*", "", ask, flags=re.I)
        m = re.search(r"(?:help (?:me )?(?:with|plan)|work on|working on|plan"
                      r"(?:ning)?|let'?s (?:work on|plan|talk about|get "
                      r"started on|start on|start|do)|i (?:want|need|would "
                      r"like) help with)\s+(.+)", t, re.I)
        if m:
            return _clean(re.split(r"[.!?]", m.group(1))[0].strip(" .!?"),
                          60), i
        s = _subject_in(t)
        if not s:
            s, _ = _recent_subject(msgs[:i])
        if s:
            return s, i
        m = re.search(r"\bi (?:want|need|would like) to\s+(.+)", t, re.I)
        return _clean(re.split(r"[.!?]", m.group(1) if m else t)[0]
                      .strip(" .!?"), 60), i
    return None, None


_OFFERED = set()


def offer_if_halted(user_text, history, session="default", db_path=None):
    """Several steps, and progress halts → offer, once, to keep a project.

    the user: a task becomes a project when it has multiple steps and progress
    is halted for one reason or another.
    """
    if not _HALT.search(user_text or ""):
        return None
    # "Remind me tomorrow" is a reminder, not a task stopping partway.
    if re.search(r"\bremind\s+me\b", user_text or "", re.I):
        return None
    title, at = _task_title(history)
    if not title or about(title, session, db_path):
        return None
    # ⚠️ ONCE. Once raised, a "no" is not asked again in this process. One
    # that could not be raised — another question was waiting — may be tried
    # at the next halt.
    key = (session, title.lower())
    if key in _OFFERED:
        return None
    advice = _advice_since(history, at)
    q = (f"We stopped partway through {_yours(title)}. Shall I keep it as a "
         "project, so we can pick up where we left off?")
    if _propose("open", q, title=title, advice=advice[:20],
                evidence=user_text, session=session):
        _OFFERED.add(key)
        return q
    return None


def confirm(text):
    """The answer to a project question. A reply, or None if it was not one.

    `asks.answer` calls this; returning a string clears the question.
    """
    from . import asks, config as C
    pend = (C._settings().get(PENDING_KEY) or {})
    op = pend.get("op")
    if not op:
        return None
    t = " ".join((text or "").split()).lower().strip(" .!?")
    noun = pend.get("noun") or "project"
    called = re.search(r"\b(?:call|name)\s+it\s+(.{2,60}?)[.!?]*$",
                       text or "", re.I)

    if op == "name":
        if asks._declined(t) or t in ("never mind", "nevermind", "forget it"):
            C.save_settings(**{PENDING_KEY: {}})
            return f"All right — no {noun}, then."
        if (t.endswith("?") or (text or "").strip().endswith("?")
                or re.match(r"(?:what|why|how|who|which|when|where|can|could|"
                            r"do|does|did|is|are|would|should)\b", t)):
            return None
        req = open_request(text)
        name = (req[1] if req and req[1] else
                called.group(1) if called else
                re.sub(r"^(?:it'?s|it\s+is|call\s+it|name\s+it|let'?s\s+"
                       r"call\s+it)\s+", "", " ".join((text or "").split()),
                       flags=re.I))
        name = _clean(name.strip(" .!?\"'“”"), 60)
        if not stems(name):
            return None
        C.save_settings(**{PENDING_KEY: {}})
        pid = open_project(name, evidence=pend.get("evidence"))
        _point(pend.get("session") or "default", pid)
        ask = begin(pid, pend.get("session") or "default", opened_by=text)
        return (f"Kept as a {noun}: {_yours(name)}. "
                + (ask or "Tell me what it is aimed at, and I will hold it "
                   "to that."))

    if op in ("split", "parts"):
        p = state(pend.get("project")) if pend.get("project") else None
        if not p or p["status"] != OPEN:
            C.save_settings(**{PENDING_KEY: {}})
            return "That project is no longer open, so I have not changed it."
        if asks._declined(t) or re.match(r"(?:no|none|neither|keep it (?:as )?"
                                         r"one)\b", t):
            C.save_settings(**{PENDING_KEY: {}})
            log(p["id"], SPLIT, state="declined", evidence=text)
            return (f"All right — {_yours(p['title'])} stays one project. "
                    "Ask me to break it into parts whenever you want.")
        offered = pend.get("parts") or []
        if op == "parts":
            chosen = _named_parts(text)
        else:
            words = {"first": 1, "second": 2, "third": 3, "fourth": 4,
                     "fifth": 5}
            nums = [int(d) for d in re.findall(r"\b([1-9])\b", t)] + [
                words[w] for w in re.findall(r"\b(first|second|third|fourth|"
                                             r"fifth)\b", t)]
            by_name = [n for n in offered if re.search(rf"\b{n}\b", t)]
            if nums:
                chosen = [offered[i - 1] for i in nums
                          if 0 < i <= len(offered)]
            elif by_name:
                chosen = by_name
            elif asks._said_yes(t) or re.match(r"(?:all|both|all of them|"
                                               r"every one)\b", t):
                chosen = offered
            else:
                return None
        if not chosen:
            return None
        C.save_settings(**{PENDING_KEY: {}})
        made = make_parts(p, chosen, evidence=text)
        log(p["id"], SPLIT, state="done", evidence=text)
        if not made:
            return "Those are already projects, so I have not changed anything."
        return (f"Kept, as projects of their own under {_yours(p['title'])}: "
                f"{', '.join(made)}. Tell me what each is aimed at whenever you "
                "are ready.")

    if op == "tasks":
        offered = pend.get("tasks") or []
        one = len(offered) == 1
        if asks._declined(t) or re.match(r"(?:no|none|neither|not now)\b", t):
            C.save_settings(**{PENDING_KEY: {}})
            return ("All right — I have not kept "
                    + ("it." if one else "them."))
        chosen = _picked(t, offered)
        if not chosen and (asks._said_yes(t) or (one and called) or re.match(
                r"(?:all|both|all of them|every one|keep (?:them|it))\b", t)):
            chosen = list(offered)
        if not chosen:
            return None
        C.save_settings(**{PENDING_KEY: {}})
        if called and len(chosen) == 1:
            chosen = [dict(chosen[0], title=_clean(
                called.group(1).strip(" \"'“”"), 60))]
        session = pend.get("session") or "default"
        kept = []
        for x in chosen:
            pid = open_project(x["title"], evidence=x.get("words"))
            if x.get("kind"):
                log(pid, KIND, state=x["kind"])
            kept.append((pid, x["title"]))
        _point(session, kept[0][0])
        ask = begin(kept[0][0], session, opened_by=text)
        names = ", ".join(_yours(n) for _, n in kept)
        first = (f" Let's start with {_yours(kept[0][1])}."
                 if len(kept) > 1 and ask else "")
        return (f"Kept as {'projects' if len(kept) > 1 else 'a project'}: "
                f"{names}.{first} "
                + (ask or "Tell me what it is aimed at, and I will hold it to "
                   "that."))

    yes = asks._said_yes(t) or (op == "open" and bool(called))
    num = re.match(r"^(?:number\s+)?(\d)\b|^the\s+(first|second|third|fourth|"
                   r"fifth)\b", t)
    new = t in ("new", "a new one", "new step", "it's new", "its new")
    no = asks._declined(t)
    if not (yes or num or new or no):
        return None
    # ⚠️ "YES" TO "WHICH ONE?" IS NOT AN ANSWER. Taking it as "a new step"
    # would file the sentence under nothing it was about.
    if (op == "done" and pend.get("item") is None and pend.get("choices")
            and yes and not (num or new)):
        return None
    C.save_settings(**{PENDING_KEY: {}})
    if no and not yes:
        return "All right — I have not changed anything."
    pid = pend.get("project")

    if op == "open":
        # From the person's own text, so "call it the Spring Garden" keeps
        # its capitals.
        title = (_clean(called.group(1).strip(" \"'“”"), 60) if called
                 else pend.get("title"))
        pid = open_project(title, evidence=pend.get("evidence"))
        for a in pend.get("advice") or []:
            log(pid, ADVICE, text=a, state=GIVEN)
        _point(pend.get("session") or "default", pid)
        n = len(pend.get("advice") or [])
        ask = begin(pid, pend.get("session") or "default", opened_by=text)
        noted = (f" I have noted the {n} suggestion{'s' if n != 1 else ''} I "
                 "made so far." if n else "")
        return (f"Kept: {_yours(title)}.{noted} "
                + (ask or "Tell me what it is aimed at, and I will hold it to "
                   "that. Ask me to show the " + noun + " whenever you want "
                   "to see it."))
    p = state(pid) if pid else None
    if not p:
        return "That project is no longer open, so I have not changed it."
    title = _yours(p["title"])

    if op == "done":
        item = pend.get("item")
        if item is None and num:
            k = int(num.group(1)) if num.group(1) else ["first", "second",
                "third", "fourth", "fifth"].index(num.group(2)) + 1
            ch = pend.get("choices") or []
            item = ch[k - 1] if 0 < k <= len(ch) else None
        if item is not None and item in p["items"]:
            it = p["items"][item]
            if it["kind"] == ADVICE:
                log(pid, ADVICE, ref=item, state=ALREADY_DONE,
                    evidence=pend.get("evidence"))
                log(pid, STEP, text=it["text"], state=DONE,
                    evidence=pend.get("evidence"))
            else:
                log(pid, STEP, ref=item, state=DONE,
                    evidence=pend.get("evidence"))
            return f"Done — “{_clean(it['text'], 90)}”, for {title}."
        if new or (yes and item is None):
            ev = pend.get("evidence") or ""
            log(pid, STEP, text=ev, state=DONE, evidence=ev)
            return f"Noted as done, for {title}: “{_clean(ev, 90)}”."
        return "I could not tell which one, so I have not changed anything."

    if op == "choose":
        if pend.get("option"):
            log(pid, OPTION, ref=pend["option"], state=CHOSEN,
                evidence=pend.get("evidence"))
        else:
            log(pid, OPTION, text=pend.get("text"), state=CHOSEN,
                evidence=pend.get("evidence"))
        # ⚠️ THE OTHERS ARE KEPT, as not chosen — never deleted.
        for o in _of(p, OPTION, {HELD}):
            if o["id"] != pend.get("option"):
                log(pid, OPTION, ref=o["id"], state=NOT_CHOSEN,
                    evidence=pend.get("evidence"))
        return f"Decided, for {title}: {pend.get('text')}."

    if op == "decline":
        hit = pend.get("items") or []
        for i in hit:
            kind = p["items"].get(i, {}).get("kind")
            log(pid, kind or ADVICE, ref=i,
                state=NOT_CHOSEN if kind == OPTION else DECLINED,
                evidence=pend.get("evidence"))
        if not hit:
            log(pid, OPTION, text=pend.get("text"), state=NOT_CHOSEN,
                evidence=pend.get("evidence"))
        return f"Ruled out, for {title}: {pend.get('text')}."

    if op in (MET, WITHDRAWN):
        log(pid, STATUS, state=op, evidence=pend.get("evidence"))
        return (f"{title.capitalize()} is marked "
                f"{'finished' if op == MET else 'withdrawn'}. It stays on "
                "record.")
    return None


def lapse():
    from . import asks, config as C
    got = asks.pending()
    if not got or got.get("kind") != ASK_KIND:
        return False
    asks.clear()
    C.save_settings(**{PENDING_KEY: {}})
    return True


_PARTS = [
    ("travel", "getting there",
     r"\b(?:mov(?:e|ing)\s+(?:to|there|back)|relocat\w*|travel\w*|trips?|"
     r"get(?:ting)?\s+there|fl(?:y|ights?|ying)|bus|train|plane|driv(?:e|ing)\s+"
     r"(?:to|there|down)|tickets?|transport\w*)\b"),
    ("budget", "the money",
     r"\b(?:sav(?:e|ing|ings)\b|money|costs?|afford\w*|budget\w*|income|"
     r"spend\w*|expens\w*|financ\w*|social\s+security|pension|funds?)\b"),
    ("paperwork", "documents and applications",
     r"\b(?:citizen\w*|visas?|passports?|residen(?:cy|ce\s+permit)|paperwork|"
     r"documents?|permits?|consulate|licen[cs]es?)\b"),
    ("housing", "where you will live",
     r"\b(?:hous(?:e|ing)|rent(?:al|ing)?|apartments?|lease|place\s+to\s+live)\b"),
    ("work", "income from work",
     r"\b(?:jobs?|part-?\s?time|employ\w*|career)\b"),
]
_SPLIT_OFFERED = set()


def parts_of(text):
    return [(n, d) for n, d, rx in _PARTS if re.search(rx, text or "", re.I)]


def children(pid, db_path=None):
    return [x for x in open_projects(db_path) if x.get("parent") == pid]


def offer_split(p, session="default", db_path=None, asked=False):
    if p is None or p.get("parent") or children(p["id"], db_path):
        return None
    if not asked and (p.get("split") or p["id"] in _SPLIT_OFFERED):
        return None
    parts = parts_of(f"{p['title']} {p['target'] or ''}")
    if not asked and len(parts) < 2:
        return None
    if not parts:
        q = ("Into which parts? Name them — for example: travel, budget.")
        return q if _propose("parts", q, project=p["id"],
                             session=session) else None
    listed = "  ".join(f"{i}. {n} — {d}" for i, (n, d) in enumerate(parts, 1))
    q = (f"That is several projects in one. Shall I keep these as projects of "
         f"their own, under {_yours(p['title'])}?  {listed}  — say yes for "
         "all, or the numbers you want.")
    if _propose("split", q, project=p["id"], parts=[n for n, _ in parts],
                session=session):
        _SPLIT_OFFERED.add(p["id"])
        return q
    return None


def make_parts(p, names, evidence=None, db_path=None):
    made = []
    for n in names:
        n = _clean(n, 40).strip(" .,")
        if not _norm(n) or n.lower() in [m.lower() for m in made]:
            continue
        title = f"{n} for {p['title']}"
        if _titled(title, db_path):
            continue
        cid = open_project(title, evidence=evidence, db_path=db_path)
        log(cid, PARENT, state=str(p["id"]), db_path=db_path)
        log(cid, PART, state=n.lower(), db_path=db_path)
        made.append(n)
    return made


def _named_parts(text):
    t = re.sub(r"\b(?:sub-?)?(?:projects?|parts?|pieces?|goals?|tasks?|ones?)\b",
               "", text or "", flags=re.I)
    names = [x.strip(" .,;:!?") for x in re.split(r",|;|\band\b|&|\bplus\b",
                                                  t, flags=re.I)]
    return [x for x in names if x and len(x.split()) <= 3 and _norm(x)
            and _norm(x) not in ("it", "this", "that", "them", "the", "a")]


_SPLIT_CMD = re.compile(
    r"\b(?:break|split|divide|separate)\s+(?:it|this|that|(?:the|my|our)\b"
    r"[^.?!]{0,50}?)\s+(?:down\s+|up\s+)?into\s+(?P<into>[^.?!]{3,80})", re.I)


_KIND_UNDER = (r"(?:sub-?\s?projects?|corollar(?:y|ies)(?:\s+projects?)?|"
               r"side\s+projects?|child\s+projects?)")
_X_ANY = r"(?P<x>[^.?!;]{1,60}?)"
_PART_SHAPES = [re.compile(p, re.I) for p in (
    r"\b(?:make|keep|put|file|add|have|treat|set\s+up|turn)\s+" + _X_ANY
    + r"\s+(?:as\s+|into\s+)?(?:an?\s+)?(?:parts?|pieces?|" + _KIND_UNDER
    + r")\s+(?:of|under|for|in|within|inside|to)\s+(?P<y>[^.?!;]{2,60})",
    r"\b(?:put|file|keep|place|move|nest)\s+" + _X_ANY + r"\s+under\s+"
    r"(?P<y>[^.?!;]{2,60})",
    r"\b" + _X_ANY + r"\s+(?:is|are|should\s+be|will\s+be|can\s+be)\s+"
    r"(?:all\s+)?(?:an?\s+)?" + _KIND_UNDER + r"\s+(?:of|for|under|in|to|"
    r"within)\s+(?P<y>[^.?!;]{2,60})",
    r"\b" + _X_ANY + r"\s+(?:belongs?|go(?:es)?|should\s+go|fits?)\s+under\s+"
    r"(?P<y>[^.?!;]{2,60})",
    r"\b(?P<y>(?:the|this|that|my|our)\s+project)\s+(?:should\s+|can\s+|"
    r"could\s+|will\s+|to\s+)?(?:hold|holds|contain|contains|include|"
    r"includes|carry|carries)\s+(?P<x>[^.?!;]{2,80})",
)]
_POINTING = re.compile(
    r"^(?:these|theses|those|they|them|this|that|it|all\s+(?:of\s+)?"
    r"(?:these|those|this|that|them|it)|these\s+things|those\s+things|both)$",
    re.I)
_PART_LEAD = re.compile(
    r"^(?:(?:i\s+think|i\s+guess|maybe|so|ok(?:ay)?|and|also|then|now|well|"
    r"sure|yes|right|please)\b[,\s]*)+", re.I)


def part_request(text):
    t = " ".join((text or "").split())
    for rx in _PART_SHAPES:
        m = rx.search(t)
        if not m:
            continue
        x = _PART_LEAD.sub("", m.group("x").strip(" ,"))
        x = re.sub(r"^(?:the|a|an|my|our|all\s+(?:the|my|our)?)\s+", "", x,
                   flags=re.I)
        x = re.split(r"\s+(?:for|of|in|about|from)\s+(?:every|each|all|the|"
                     r"this|that|her|his|their|my|our)\b", x, 1,
                     flags=re.I)[0].strip(" ,")
        names = [] if _POINTING.match(x) else _named_parts(x)
        if not names and not _POINTING.match(x):
            continue
        return names, m.group("y").strip(" .,!?"), m.span()
    return None


def _parent_named(words, in_hand=None, db_path=None):
    y = re.sub(r"\b(?:main|parent|big|bigger|larger|whole|overall)\s+", "",
               words or "", flags=re.I)
    y = re.sub(r"\s*\b(?:project|goal|plan|task)s?\s*$", "", y.strip(" .,!?"),
               flags=re.I)
    want = stems(y)
    if not want:
        return in_hand
    best, best_n = None, (0, 0)
    for p in open_projects(db_path):
        title = stems(p["title"])
        n = len(want & title)
        score = (n, -len(title - want))
        if n and (n >= 2 or len(title) == 1 or n / len(title) >= 0.5) \
                and score > best_n:
            best, best_n = p, score
    return best


def keep_under(parent, names, evidence=None, db_path=None):
    made = []
    for n in names:
        same = _titled(n, db_path)
        if same and same["id"] != parent["id"]:
            log(same["id"], PARENT, state=str(parent["id"]), db_path=db_path)
            log(same["id"], PART, state=_clean(n, 40).lower(), db_path=db_path)
            made.append(_clean(n, 40))
        else:
            made += make_parts(parent, [n], evidence=evidence, db_path=db_path)
    return made


def _questions_fn(request):
    from . import planner
    return planner.questions(request)


def _plan_fn(request, situation):
    from . import planner
    return planner.plan(request, situation)


def asks_said_only_yes(text):
    from . import asks
    return asks._said_yes(text) or asks._declined(text)


_AWAITING = {}
AWAIT_SECONDS = 60 * 60
_PLANNING = set()


def _request_for(p):
    said = (p.get("opened_with") or "").strip()
    if len(said.split()) >= 6 and not asks_said_only_yes(said):
        return said
    req = f"Help me with {_theirs(p['title'])}."
    if p.get("target") and not p.get("target_proposed"):
        req += f" The aim: {p['target']}."
    return req


def begin(pid, session="default", opened_by="", db_path=None):
    import time
    p = state(pid, db_path)
    if p is None or p.get("parent") or p.get("planned"):
        return ""
    try:
        qs = [q for q in _questions_fn(_request_for(p)) if q][:5]
    except Exception:
        qs = []
    if not qs:
        return ""
    log(pid, ASKED, text="\n".join(qs), db_path=db_path)
    _AWAITING[session] = (pid, " ".join((opened_by or "").split()), time.time())
    return ("Before I plan it, I need to know a few things:\n"
            + "\n".join(f"  {i}. {q}" for i, q in enumerate(qs, 1))
            + "\nTell me whatever you can, in one message.")


def awaiting(session="default", db_path=None):
    import time
    got = _AWAITING.get(session)
    if not got or time.time() - got[2] > AWAIT_SECONDS:
        return None
    p = state(got[0], db_path)
    if not p or p["status"] != OPEN or p.get("planned"):
        _AWAITING.pop(session, None)
        return None
    return p, got[1]


def plan_now(pid, db_path=None):
    p = state(pid, db_path)
    if p is None or p.get("planned") or not p.get("situation"):
        return 0
    got = _plan_fn(_request_for(p), p["situation"])
    if not got:
        return 0
    if not p.get("target") and got.get("target"):
        log(pid, TARGET, text=_clean(got["target"]), evidence=PROPOSED,
            db_path=db_path)
    have = [it["text"] for it in _of(p, STEP)]
    n = 0
    for st_ in got["steps"]:
        if any(_same(st_, h) and _same(h, st_) for h in have):
            continue
        log(pid, STEP, text=_clean(st_), state=OPEN, evidence=PROPOSED,
            db_path=db_path)
        n += 1
    for u in got.get("unknowns") or []:
        log(pid, UNKNOWN, text=_clean(u), state=OPEN, evidence=PROPOSED,
            db_path=db_path)
    log(pid, PLANNED, state="done", db_path=db_path)
    return n


def plan_later(pid, db_path=None):
    import threading
    if pid in _PLANNING:
        return
    _PLANNING.add(pid)

    def go():
        try:
            plan_now(pid, db_path)
        except Exception as e:
            print(f"  [projects] plan not made: {e!r}", file=sys.stderr)
        finally:
            _PLANNING.discard(pid)
    threading.Thread(target=go, daemon=True, name=f"plan-{pid}").start()


NEEDS = ("answer", "action", "plan", "nothing")


_SPLIT = re.compile(r"(?:(?<=[.!?])|(?<=[.!?][\"”'’]))\s+(?=[A-Z\"“'‘¿¡])")


def sentences(text):
    t = " ".join((text or "").split())
    return [x.strip() for x in _SPLIT.split(t) if x.strip()]


_ASKING = (r"(?:(?:can|could|would|will) you\s+(?:please\s+)?|please\s+"
           r"|let'?s\s+|i'?d like you to\s+|i want you to\s+)?")


def _picked(t, offered):
    words = {"first": 1, "second": 2, "third": 3, "fourth": 4, "fifth": 5,
             "last": len(offered)}
    nums = [int(d) for d in re.findall(r"\b([1-9])\b", t)] + [
        words[w] for w in re.findall(r"\b(first|second|third|fourth|fifth|"
                                     r"last)\b", t)]
    return [offered[i - 1] for i in dict.fromkeys(nums)
            if 0 < i <= len(offered)]


# ── what the person asks for outright ────────────────────────────────────────

_NOUN = r"(?P<noun>project|goal|plan|task)"
_MOD = r"(?P<mod>(?:[a-z][a-z'-]*\s+){0,2}?)"
_A = r"(?:a|an|one|my|our|another)\s+(?:new\s+)?" + _MOD
_THING = r"(?:this|that|it|my|our|the|these|those|all)\b"
# ⚠️ THE OBJECT HAS TO LOOK LIKE ONE: "this", "my move", "the trip". Without
# that, "make sure the project…" opened a project called "sure the".
_OPEN_SHAPES = [re.compile(p, re.I) for p in (
    r"\b(?:make|turn|convert|change|transform|put)\s+(?P<x>.{1,60}?)\s+"
    r"(?:into\s+" + _A + r"|to\s+(?:a|an|one)\s+(?:new\s+)?)" + _NOUN
    + r"\b",
    r"\b(?:make|call|consider)\s+(?P<x>" + _THING + r".{0,56}?)\s+" + _A
    + _NOUN + r"\b",
    r"\b(?:keep|save|track|treat|store|log|file|record|handle|add|list)\s+"
    r"(?:track\s+of\s+)?(?P<x>.{1,60}?)\s+as\s+" + _A + _NOUN + r"\b",
    r"\bset\s+(?P<x>\S+(?:\s+\S+){0,8}?)\s+up\s+as\s+" + _A + _NOUN + r"\b",
    r"\b(?:make|create|start|open|set\s+up|setup|set|begin|build|draw\s+up|"
    r"write\s+up|put\s+together|draft|need|want|like)\s+(?:me\s+|us\s+)?"
    r"(?:a|an|one|another)\s+(?:new\s+)?" + _MOD + _NOUN + r"\s+(?:for|of|called|"
    r"named|about|on|to|around|regarding|out\s+of)\s+(?P<x>[^.!?;,]{2,60})",
    r"\b(?:make|create|start|open|set\s+up|begin|draw\s+up|put\s+together|"
    r"need|want)\s+(?:me\s+|us\s+)?(?:a|an|another)\s+(?:new\s+)?" + _MOD
    + _NOUN + r"(?=\s*(?:[.!?,]|$|\s+(?:please|now|then|together|out\s+of\s+(?:it|"
    r"this|that))\b))(?P<x>)",
    r"\b(?:add|put)\s+(?P<x>.{1,60}?)\s+(?:to|on|in|onto|into)\s+(?:my|our)"
    r"\s+(?:list\s+of\s+" + _NOUN + r"s|" + _NOUN.replace("noun", "noun2")
    + r"(?:s|\s+list)\b)",
    r"\b(?:want|would\s+like|'d\s+like|wish|let|can|could|should|shall|will)"
    r"\s+(?P<x>" + _THING + r".{0,56}?)\s+(?:to\s+)?be(?:come)?\s+" + _A
    + _NOUN + r"\b",
    r"^\s*(?:a\s+)?new\s+" + _NOUN + r"\s*[:\-–—]\s*(?P<x>.{2,60}?)\s*$",
)]
_PRONOUN = re.compile(
    r"^(?:it|this|that|one|this\s+one|that\s+one|these|those|all\s+(?:of\s+)?"
    r"(?:this|that|it)|everything|the\s+whole\s+thing|what\s+we\s+(?:talked|"
    r"spoke)\s+about)?$", re.I)


_PLAIN_ADJ = {"new", "big", "small", "little", "separate", "second", "third",
              "different", "proper", "real", "simple", "quick", "whole",
              "full", "detailed", "good", "great", "nice", "brand", "fresh",
              "other", "longer", "short", "long", "complete", "official",
              "better", "best", "clear", "solid", "concrete", "realistic",
              "rough", "proper", "serious", "specific"}

_FILLER = {"idea", "perfect", "nice", "cool", "alright", "yeah", "yep",
           "excellent", "wonderful", "fine", "agree", "agreed", "love"}


_CALLED = re.compile(
    r"\b(?:called|named|titled|entitled)\s+[\"“'‘]([^\"”'’]{2,60})[\"”'’]"
    r"|\b(?:called|named|titled|entitled)\s+([A-Z][\w'-]*(?:\s+[A-Z][\w'-]*){0,4})")


def open_request(text):
    t = " ".join((text or "").split())
    for rx in _OPEN_SHAPES:
        m = rx.search(t)
        if not m:
            continue
        noun = (m.groupdict().get("noun") or m.groupdict().get("noun2")
                or "project").lower()
        mod = " ".join(w for w in (m.groupdict().get("mod") or "").split()
                       if w.lower() not in _PLAIN_ADJ)
        x = (m.group("x") or "").strip(" .!?,;:\"'“”")
        x = re.sub(r"^(?:keep\s+)?track\s+of\s+|^of\s+", "", x, flags=re.I)
        x = re.sub(r"\s+(?:please|for\s+me|for\s+us|now|too|as\s+well)$", "",
                   x, flags=re.I)
        if _PRONOUN.match(x) or re.match(
                r"(?:(?:mon|tues|wednes|thurs|fri|satur|sun)day|today|"
                r"tomorrow|tonight|later|soon|next\s|this\s+(?:week|morning|"
                r"afternoon|evening)|the\s+weekend)\b", x, re.I):
            x = ""
        c = _CALLED.search(t)
        if c and not x:
            return noun, (c.group(1) or c.group(2)).strip(), m.span(), ""
        if mod and x:
            x = f"{mod} for {x}"
        return noun, x, m.span(), mod
    return None


_SUBJECT = re.compile(
    r"\b(?:help\s+(?:me\s+)?(?:with|plan)|work(?:ing)?\s+on|plan(?:ning)?|"
    r"talk(?:ed|ing)?\s+about|about|regarding|with|for|on)\s+"
    r"(?P<s>(?:my|our|the)\s+[^.?!,;:]{2,58})", re.I)


def _subject_in(text):
    for m in _SUBJECT.finditer(text or ""):
        s = re.split(r"\s+(?:and|but|so|because|since|which|that|if|when)\s+",
                     m.group("s"))[0].strip(" .!?")
        s = re.sub(r"\s+(?:please|for\s+me|for\s+us|now|too)$", "", s,
                   flags=re.I)
        if stems(s):
            return _clean(s, 60)
    return None


def _recent_subject(history):
    msgs = list(history or [])
    for i in range(len(msgs) - 1, max(-1, len(msgs) - 13), -1):
        if msgs[i].get("role") == "user":
            s = _subject_in(msgs[i].get("content") or "")
            if s:
                return s, i
    return None, None


def _advice_since(history, at):
    advice = []
    for m in list(history or [])[at or 0:]:
        if m.get("role") == "assistant" and not _assistants_own(m.get("content")):
            advice += advice_in(m.get("content") or "")
    return advice[:20]
_SHOW = re.compile(
    r"\b(?:show|display|list|give)\s+(?:me\s+)?(?:the\s+|my\s+|all\s+(?:my\s+)?"
    r")?(?:projects?|plans?|goals|tasks)\b|\bwhere\s+are\s+we\s+(?:with|on)\b|"
    r"\bwhat\s+(?:have|did)\s+you\s+suggest(?:ed)?\b|\bproject\s+(?:status|"
    r"view)\b"
    r"|\b(?:any|what|which|how\s+many)\s+(?:open\s+|current\s+|active\s+|"
    r"ongoing\s+)?(?:projects|goals)\b"
    r"|\b(?:my|our|the)\s+(?:open|current|active|ongoing)\s+(?:projects|goals|"
    r"plans|tasks)\b"
    r"|\b(?:tell|remind)\s+me\s+(?:about\s+)?(?:my|our|the)\s+(?:projects|"
    r"goals)\b", re.I)
_TARGET_CMD = re.compile(
    r"\b(?:the\s+)?(?:target|goal|aim)\s+(?:is|:)\s+(.{3,200}?)\s*$", re.I)
_STEP_CMD = re.compile(
    r"\b(?:add\s+(?:a\s+)?step|the\s+next\s+step\s+is|next\s+step\s*:)\s*:?"
    r"\s*(.{3,160}?)\s*$", re.I)
_FINISH_CMD = re.compile(
    r"\b(?:the\s+)?project\s+is\s+(?:done|finished|complete)\b|\b(?:close|"
    r"finish|drop|cancel|withdraw)\s+(?:the\s+|my\s+|this\s+)?project\b",
    re.I)


def act(user_text, session="default", history=None, db_path=None):
    """Explicit requests, answered in code. Returns (said, only, project).

    `said` is composed text to show before anything is generated; `only`
    means it is the whole reply. ⚠️ Nothing here guesses: each pattern is a
    request the person made in so many words.
    """
    t = " ".join((user_text or "").split())
    if not t:
        return "", False, None
    in_hand = pointed(session, db_path)

    wait = awaiting(session, db_path)
    if (wait and t != wait[1] and len(t.split()) > 2
            and not t.rstrip().endswith("?")
            and not any(rx.search(t) for rx in (_SHOW, _FINISH_CMD,
                                                 _TARGET_CMD, _STEP_CMD,
                                                 _SPLIT_CMD))
            and not open_request(t)):
        wp = wait[0]
        log(wp["id"], SITUATION, text=t, evidence=t, db_path=db_path)
        _AWAITING.pop(session, None)
        _point(session, wp["id"])
        plan_later(wp["id"], db_path)
        return ("Thank you — that is what I needed. I am laying out the plan "
                "for " + _yours(wp["title"]) + " now; ask me to show the "
                "project in a minute or so."), True, state(wp["id"], db_path)

    p = about(t, session, db_path, in_hand=in_hand) or in_hand

    preq = part_request(t)
    if preq:
        names, y, (a, b) = preq
        parent = _parent_named(y, in_hand=p, db_path=db_path)
        if parent is not None:
            _point(session, parent["id"])
            only = not (stems(t[:a] + " " + t[b:]) - _FILLER)
            title = _yours(parent["title"])
            if not names:
                q = (f"Which ones shall I keep under {title}? Name them, and "
                     "each will be a project of its own under it.")
                if _propose("parts", q, project=parent["id"], session=session,
                            evidence=t):
                    return q, True, parent
                return ("I have another question waiting for you first — "
                        "answer that, then tell me again which to keep under "
                        f"{title}."), True, parent
            made = keep_under(parent, names, evidence=t, db_path=db_path)
            if not made:
                return (f"{', '.join(names).capitalize()} "
                        f"{'is' if len(names) == 1 else 'are'} already under "
                        f"{title}."), only, state(parent["id"], db_path)
            return (f"Kept under {title}, "
                    + ("as a project of its own" if len(made) == 1 else
                       "each a project of its own")
                    + f": {', '.join(made)}."), only, \
                state(parent["id"], db_path)

    if _SHOW.search(t):
        every = re.search(r"\b(?:how\s+many|any|what|which|list|all)\b[^.?!]*"
                          r"\b(?:projects|goals|tasks|plans)\b|\bmy\s+(?:projects|"
                          r"goals|tasks)\b", t, re.I)
        ps = open_projects(db_path) if every or not p else [p]
        if not ps:
            return ("There is no project open yet. Say “make this a project” "
                    "when you want one kept."), True, None
        if len(ps) > 1 and (every or not p):
            ids = {x["id"] for x in ps}
            lines = []
            for x in ps:
                if x.get("parent") in ids:
                    continue
                lines.append(f"  - {_yours(x['title'])} (since "
                             f"{_day(x['opened'])})")
                lines += [f"      · {c.get('part') or _yours(c['title'])}"
                          for c in ps if c.get("parent") == x["id"]]
            tops = sum(1 for x in ps if x.get("parent") not in ids)
            return (f"You have {tops} open project{'s' if tops != 1 else ''}:\n"
                    + "\n".join(lines) + "\nName one and I will show it."), \
                True, None
        return view(ps[0]), True, ps[0]

    req = open_request(t)
    if req:
        noun, named, (a, b), mod = req
        only = not (stems(t[:a] + " " + t[b:]) - stems(named) - _FILLER)
        if named and stems(named):
            existing = _titled(named, db_path)
            if existing:
                return (f"{_yours(existing['title']).capitalize()} is already "
                        "a project."), True, existing
            pid = open_project(named, evidence=t, db_path=db_path)
            _point(session, pid)
            ask = begin(pid, session, opened_by=t, db_path=db_path)
            return (f"Kept as a {noun}: {_yours(named)}. "
                    + (ask or "Tell me what it is aimed at, and I will hold "
                       "it to that.")), (only or bool(ask)), \
                state(pid, db_path)
        title = _subject_in(t[:a] + " " + t[b:])
        at = len(history or [])
        if not title:
            title, at = _recent_subject(history)
        if not title:
            title, at = _task_title(history)
        if title and mod:
            title = f"{mod} for {title}"
        if title:
            existing = (_titled(title, db_path) if mod else
                        about(title, session, db_path) or (p if p and _same(
                            title, p["title"]) else None))
            if existing:
                return (f"{_yours(existing['title']).capitalize()} is already "
                        "a project."), True, existing
            q = (f"Shall I keep {_yours(title)} as a {noun}? Say yes, or "
                 "“call it …” to give it another name.")
            if _propose("open", q, title=title,
                        advice=_advice_since(history, at), evidence=t,
                        session=session, noun=noun):
                return q, True, None
            return ("I have another question waiting for you first — answer "
                    f"that, then ask me again to keep this as a {noun}."), \
                True, None
        q = f"What shall I call the {noun}?"
        if _propose("name", q, evidence=t, session=session, noun=noun):
            return q, True, None

    if (_TARGET_CMD.search(t) or _STEP_CMD.search(t)) and in_hand:
        p = in_hand
        _point(session, p["id"])

    if p:
        m = _SPLIT_CMD.search(t)
        if m:
            into = m.group("into")
            names = _named_parts(into)
            if names and not re.fullmatch(
                    r"\s*(?:(?:smaller|separate|several|multiple|different|its|"
                    r"some|more)\s+)*(?:sub-?)?(?:projects?|parts?|pieces?)"
                    r"\s*", into, re.I):
                made = make_parts(p, names, evidence=t, db_path=db_path)
                if made:
                    return (f"Kept, as projects of their own under "
                            f"{_yours(p['title'])}: {', '.join(made)}. Tell me "
                            "what each is aimed at whenever you are ready."), \
                        True, state(p["id"], db_path)
            q = offer_split(p, session, db_path, asked=True)
            if q:
                return q, True, p
        m = _TARGET_CMD.search(t)
        if m:
            aim = _clean(m.group(1)).rstrip(" .")
            log(p["id"], TARGET, text=aim, evidence=t, db_path=db_path)
            said = f"The target for {_yours(p['title'])}: {aim}."
            return said, True, state(p["id"], db_path)
        m = _STEP_CMD.search(t)
        if m:
            log(p["id"], STEP, text=_clean(m.group(1)), state=NEXT,
                evidence=t, db_path=db_path)
            return (f"Next for {_yours(p['title'])}: {_clean(m.group(1))}."), \
                True, state(p["id"], db_path)
        if _FINISH_CMD.search(t):
            op = WITHDRAWN if re.search(r"\b(drop|cancel|withdraw)\b", t,
                                        re.I) else MET
            q = (f"Shall I mark {_yours(p['title'])} as "
                 f"{'withdrawn' if op == WITHDRAWN else 'finished'}?")
            if _propose(op, q, project=p["id"], evidence=t):
                return q, True, p
    return "", False, p


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--show", type=int, metavar="ID")
    a = ap.parse_args(argv)
    from . import vault
    if vault.is_set_up() and not vault.unlocked():
        vault.unlock(reason="show your projects")
    if a.show:
        p = state(a.show)
        print(view(p) if p else f"  no project {a.show}")
        return 0
    ps = open_projects()
    if not ps:
        print("  no open projects")
    for p in ps:
        print(f"  {p['id']}  {_yours(p['title'])}  (since {_day(p['opened'])})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
