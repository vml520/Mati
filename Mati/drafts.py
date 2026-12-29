"""
A piece of writing Mati is helping with, held between turns.

    python3 -m Mati.drafts                 what is open
    python3 -m Mati.drafts --open "title"  start or resume one
    python3 -m Mati.drafts --close

⚠️ WHY THIS EXISTS. Mati should act more like an editor than a ghostwriter,
and hold the document in mind until it is finished — without the person
having to remind it of the project before it can carry on helping.

That is not about memory in the field sense: without this, every turn simply
starts cold about the draft. There would be nowhere for "the thing we are
working on" to live.

⚠️ MODELLED ON THE ACCOUNTANT, DELIBERATELY. `budgets` is the same shape — a
persistent, user-owned record that outlives a turn — and its integration
carries the lesson: the write path must be ACTED ON BEFORE the read block is
built, or a request is recognised, answered, and stores nothing.

⚠️ THE ONE THING THE ACCOUNTANT DOES NOT HAVE IS A POINTER. Budgets are all
equal; there is no "the one in hand". A draft needs exactly that, because
having to remind Mati of the project IS the absence of it.

⚠️⚠️ THE TEXT DOES NOT GO IN THE PROMPT, AND THAT IS NOT A COMPROMISE. A
4,096-token window, ~696 for the system prompt and 160 for the reply leave
~3,240 for memories, charter, day log and world. A 1,500-word draft is ~2,025
tokens and would crowd out the things that make Mati itself; a 3,000-word
draft does not fit at all.

⭐ An EDITOR works on a passage with the shape of the whole in mind. A
GHOSTWRITER needs the entire text because it is generating the next
sentence. What the person asked for and what the hardware allows are the
same thing.
"""

from __future__ import annotations

import argparse
import datetime as dt
import re
import sqlite3
import sys

TABLE = "drafts"
OPEN, DONE = "open", "done"
ABOUT_MAX = 400           # characters of the person's own description kept

# The kinds of writing a person names. ⚠️ ONE LIST, used by every trigger
# below: with a list per trigger, a kind missing from one — `story` in the
# open trigger and not in `asks_about_draft` — opens a piece that is then never
# "about the writing".
_WRITING = (r"draft|essay|piece|chapter|article|letter|story|stories|paper|"
            r"book|novel|novella|script|screenplay|poem|outline|manuscript")
# ⚠️ A QUOTE MARK TOUCHING A LETTER IS AN APOSTROPHE. Without the lookarounds
# the `'` in "Let's" opened a quotation that ran to the real title's opening
# mark and swallowed it.
_ANY_QUOTE = re.compile(
    r"(?<![A-Za-z])[\"“‘']([^\"”’']{2,80})[\"”’'](?![A-Za-z])")


def _db(db_path=None):
    from . import bridge
    return bridge.NOTES_DB_PATH if db_path is None else db_path


def _conn(db_path=None):
    conn = sqlite3.connect(_db(db_path))
    conn.execute(f"""CREATE TABLE IF NOT EXISTS {TABLE} (
            draft_id  INTEGER PRIMARY KEY,
            title     TEXT NOT NULL,
            body      TEXT NOT NULL,
            status    TEXT NOT NULL,
            created   TEXT,
            touched   TEXT
        )""")
    conn.execute(f"CREATE UNIQUE INDEX IF NOT EXISTS {TABLE}_title "
                 f"ON {TABLE}(title)")
    # ⚠️ `CREATE TABLE IF NOT EXISTS` DOES NOT ADD COLUMNS to a table that
    # already exists — the trap that bit `notes.corrects` and `predictions`.
    cols = {r[1] for r in conn.execute(f"PRAGMA table_info({TABLE})")}
    if "about" not in cols:
        conn.execute(f"ALTER TABLE {TABLE} ADD COLUMN about TEXT")
    return conn


def _now():
    return dt.datetime.now().isoformat(timespec="seconds")


def open_draft(title, body="", db_path=None, about=None):
    """Start one, or resume it if the title is already known.

    ⚠️ ONE OPEN AT A TIME, and opening a second closes the first. The pointer
    is the whole feature; two pointers is no pointer. Resuming does not touch
    the body — a draft is reopened to continue, not to be blanked.

    `about` is the person's own description of the piece — the sentence in
    which they named it. It is what lets "my story" find the conversations
    about it; see `recall_query`. Given on resume, it fills an empty one and
    never overwrites what they said first.
    """
    from . import vault
    title = " ".join((title or "").split())[:200]
    if not title:
        return None
    about = " ".join((about or "").split())[:ABOUT_MAX] or None
    conn = _conn(db_path)
    try:
        conn.execute(f"UPDATE {TABLE} SET status=? WHERE status=?",
                     (DONE, OPEN))
        # ⚠️ CASE-INSENSITIVE. "the salt road" typed later is the same
        # piece as "The Salt Road" named first, not a second one.
        row = conn.execute(f"SELECT draft_id, title, about FROM {TABLE} "
                           f"WHERE lower(title)=lower(?)", (title,)).fetchone()
        if row:
            title = row[1]
            conn.execute(f"UPDATE {TABLE} SET status=?, touched=? "
                         f"WHERE draft_id=?", (OPEN, _now(), row[0]))
            if about and not row[2]:
                conn.execute(f"UPDATE {TABLE} SET about=? WHERE draft_id=?",
                             (vault.seal(about), row[0]))
        else:
            conn.execute(
                f"INSERT INTO {TABLE} (title, body, status, created, touched, "
                "about) VALUES (?,?,?,?,?,?)",
                # ⚠️ SEALED. A draft is the person's own writing — at least as
                # private as an episode, and `shelved`/`personal_only` set the
                # precedent that what is theirs stays sealed at rest. `about`
                # is their own words about it, sealed for the same reason.
                (title, vault.seal(body or ""), OPEN, _now(), _now(),
                 vault.seal(about) if about else None))
        conn.commit()
    finally:
        conn.close()
    return title


def current(db_path=None):
    """The draft in hand, or None. ⚠️ This is the pointer."""
    from . import vault
    try:
        conn = sqlite3.connect(f"file:{_db(db_path)}?mode=ro", uri=True)
    except sqlite3.Error:
        return None
    try:
        cols = {r[1] for r in conn.execute(f"PRAGMA table_info({TABLE})")}
        about_col = "about" if "about" in cols else "NULL"
        row = conn.execute(
            f"SELECT title, body, created, touched, {about_col} FROM {TABLE} "
            f"WHERE status=? ORDER BY touched DESC LIMIT 1", (OPEN,)).fetchone()
    except sqlite3.Error:
        return None
    finally:
        conn.close()
    if not row:
        return None
    title, sealed, created, touched, sealed_about = row
    try:
        body = vault.open_body(sealed)
        about = vault.open_body(sealed_about) if sealed_about else ""
    except Exception:
        return {"title": title, "body": None, "locked": True, "about": "",
                "created": created, "touched": touched}
    return {"title": title, "body": body, "locked": False, "about": about,
            "created": created, "touched": touched,
            "words": len(body.split())}


def latest(db_path=None):
    """The most recently touched piece, open or not — its title, or None.

    ⚠️ THIS IS WHAT "LET'S WORK ON MY STORY" RESUMES. Closing a piece is not
    forgetting it; a person who comes back to "my story" after closing it
    for the night means that one, not a new nameless one.
    """
    try:
        conn = sqlite3.connect(f"file:{_db(db_path)}?mode=ro", uri=True)
    except sqlite3.Error:
        return None
    try:
        row = conn.execute(f"SELECT title FROM {TABLE} "
                           f"ORDER BY touched DESC LIMIT 1").fetchone()
    except sqlite3.Error:
        return None
    finally:
        conn.close()
    return row[0] if row else None


def find_title(text_in, db_path=None):
    """A known piece's title, if the person QUOTED it. None otherwise.

    'Do you remember the title? "The Salt Road"' names the piece as plainly
    as anything can. Only quoted text is checked, and only against titles
    that already exist — a quotation is not a request to start something.
    """
    quoted = [q.strip().lower() for q in _ANY_QUOTE.findall(text_in or "")]
    if not quoted:
        return None
    for t in (d["title"] for d in all_drafts(db_path, limit=50)):
        if t.lower() in quoted:
            return t
    return None


def revise(body, db_path=None):
    """Replace the open draft's text. Returns the word count, or None.

    ⚠️ MATI DOES NOT CALL THIS ON ITS OWN. The person's writing is theirs;
    an editor marks a passage, it does not rewrite the manuscript while the
    author is out. Every caller is an explicit instruction.
    """
    from . import vault
    cur = current(db_path)
    if not cur:
        return None
    conn = _conn(db_path)
    try:
        conn.execute(f"UPDATE {TABLE} SET body=?, touched=? "
                     f"WHERE title=? AND status=?",
                     (vault.seal(body or ""), _now(), cur["title"], OPEN))
        conn.commit()
    finally:
        conn.close()
    return len((body or "").split())


def close(db_path=None):
    """Finish the open draft. Returns its title, or None."""
    cur = current(db_path)
    if not cur:
        return None
    conn = _conn(db_path)
    try:
        conn.execute(f"UPDATE {TABLE} SET status=?, touched=? WHERE title=?",
                     (DONE, _now(), cur["title"]))
        conn.commit()
    finally:
        conn.close()
    return cur["title"]


N_TABLE = "draft_notes"


def _notes_conn(db_path=None):
    conn = _conn(db_path)
    conn.execute(f"""CREATE TABLE IF NOT EXISTS {N_TABLE} (
            note_id   INTEGER PRIMARY KEY,
            title     TEXT NOT NULL,
            anchor    TEXT NOT NULL,
            note      TEXT NOT NULL,
            created   TEXT
        )""")
    return conn


def annotate(anchor_text, note, db_path=None):
    """Attach a note to a passage. Returns the anchor kept, or None.

    ⚠️ ANCHORED BY ITS WORDS, NOT BY AN OFFSET. A character position is
    invalidated by every edit above it, silently — the note would still
    resolve and point at the wrong sentence, which is worse than losing it.
    A quoted fragment can be looked for, and when it is gone it is VISIBLY
    gone.

    ⚠️ AN ANNOTATION WHOSE SUBJECT HAS MOVED GOES ON ASSERTING. A stale anchor
    must SAY it is stale.
    """
    from . import vault
    cur = current(db_path)
    if not cur or not (anchor_text or "").strip() or not (note or "").strip():
        return None
    # ⚠️ A SHORT ANCHOR MATCHES EVERYWHERE. Enough words to be unique in a
    # draft, few enough to survive the sentence being reworded around it.
    keep = " ".join(anchor_text.split())[:120]
    conn = _notes_conn(db_path)
    try:
        conn.execute(
            f"INSERT INTO {N_TABLE} (title, anchor, note, created) "
            "VALUES (?,?,?,?)",
            (cur["title"], vault.seal(keep), vault.seal(note.strip()), _now()))
        conn.commit()
    finally:
        conn.close()
    return keep


def annotations(db_path=None, body=None):
    """Notes on the open draft, each marked attached or orphaned.

    ⚠️ ORPHANS ARE REPORTED, NOT DROPPED. A note whose passage was rewritten
    is still something Mati thought about this piece — and silently binning
    it would lose the observation while looking tidy. It is shown as adrift so
    the person can re-place it or let it go.
    """
    from . import vault
    cur = current(db_path)
    if not cur:
        return []
    text = body if body is not None else (cur.get("body") or "")
    try:
        conn = _notes_conn(db_path)
        rows = conn.execute(
            f"SELECT anchor, note, created FROM {N_TABLE} WHERE title=? "
            "ORDER BY note_id", (cur["title"],)).fetchall()
        conn.close()
    except sqlite3.Error:
        return []
    out = []
    for a, n, c in rows:
        try:
            anchor, note = vault.open_body(a), vault.open_body(n)
        except Exception:
            continue
        out.append({"anchor": anchor, "note": note, "created": c,
                    "attached": anchor in text})
    return out


# ⚠️ A CEILING IN WORDS, because the whole design rests on the draft NOT
# filling the window. ~3,240 tokens are left after the system prompt and the
# reply ceiling, and that space belongs to memories, the charter, the day log
# and the world. 260 words is ~350 tokens — a passage, not a manuscript.
TAIL_WORDS = 260
HEADING_MAX = 8


def shape(body):
    """Headings and length — the map, not the territory."""
    import re
    lines = [l.strip() for l in (body or "").splitlines() if l.strip()]
    heads = [l.lstrip("#").strip() for l in lines
             if l.startswith("#") or (len(l) < 60 and l.endswith(":"))]
    return heads[:HEADING_MAX]


def block(db_path=None, full=False):
    """What Mati is handed about the open draft. "" if none.

    ⚠️ TWO SIZES, AND THE SMALL ONE IS THE POINT. A draft being open is worth
    one line on EVERY turn — that line is the entire answer to "I have to
    remind Mati of the project". The passage is only worth its tokens when
    the turn is actually about the writing.

    ⚠️ THE TAIL, NOT THE HEAD. Without a cursor the best guess at "where we
    are" is where the writing stops. A draft is continued at its end far more
    often than at its beginning.

    ⚠️ AND IT SAYS EDITOR, IN THE BLOCK, NOT ONLY IN THE SYSTEM PROMPT. The
    standing finding here is that an instruction far from the material does
    not bind — the role has to arrive attached to the thing it governs.
    """
    cur = current(db_path)
    if not cur:
        return ""
    if cur.get("locked"):
        return ("<draft>\nA draft called “%s” is open, but the vault is "
                "locked so I cannot read it.\n</draft>" % cur["title"])
    words = cur.get("words") or 0
    # ⚠️ THEIR WORDS ABOUT IT, QUOTED AND ATTRIBUTED. A piece still being
    # planned has 0 words and everything that matters is in how they
    # described it; without this the block would say "0 words so far" and
    # nothing about what the piece is. Third person, because "you" in a block
    # addressed to Mati gets re-aimed at the person when Mati speaks.
    said = (f"\nHow they described it: “{cur['about']}”"
            if cur.get("about") else "")
    if not full:
        # ⚠️ ONE LINE, EVERY TURN. Cheap enough to always be true.
        return ("<draft>\nWe have a piece of writing open: “%s”, %d words so "
                "far. I have not been shown the text this turn.%s\n</draft>"
                % (cur["title"], words, said))
    heads = shape(cur["body"])
    tail = " ".join((cur["body"] or "").split()[-TAIL_WORDS:])
    out = ["<draft>",
           "We are working on “%s” — %d words." % (cur["title"], words)
           + said]
    if heads:
        out.append("Its sections: " + "; ".join(heads))
    out.append("")
    out.append("The end of it as it stands, which is where we are:")
    out.append(tail)
    # ⚠️ ONLY THE NOTES ABOUT WHAT IS ON SCREEN, plus a count of the rest.
    # Every annotation in the prompt would cost more than the passage does,
    # and a note about a paragraph Mati cannot see is not actionable.
    notes = annotations(db_path, body=cur["body"])
    here = [n for n in notes if n["anchor"] in tail]
    adrift = [n for n in notes if not n["attached"]]
    elsewhere = len(notes) - len(here) - len(adrift)
    if here:
        out.append("")
        out.append("What I have noted about this part:")
        for n in here:
            out.append(f"  on “{n['anchor'][:52]}” — {n['note']}")
    if adrift:
        # ⚠️ SAID, NOT HIDDEN. The passage moved out from under these; the
        # observation still stands even though its anchor does not.
        out.append("")
        out.append("Notes whose passage has since been rewritten, so I cannot "
                   "place them any more:")
        for n in adrift[:3]:
            out.append(f"  (adrift) {n['note']}")
    if elsewhere:
        out.append("")
        out.append(f"I have {elsewhere} more note(s) on parts of this I am "
                   f"not looking at right now.")
    out.append("")
    out.append("⚠️ I am the EDITOR here, not the writer. The words are theirs. "
               "I ask about what is unclear, name what is not working and why, "
               "and offer an alternative only when asked for one. I do not "
               "hand back a rewritten passage as though it were theirs, and I "
               "do not claim to have read more of it than I was shown.")
    out.append("</draft>")
    return "\n".join(out)


def asks_about_draft(text_in, title=None):
    """Is this turn about the writing? A literal trigger, not a judgement.

    ⚠️ `story` COUNTS. "my story", "the story you're helping me write", "start
    the story with the storm" are all turns about the writing. The piece's own
    title counts too: naming it is the plainest reference.
    """
    t = text_in or ""
    if title and title.lower() in t.lower():
        return True
    return bool(re.search(
        r"\b(" + _WRITING + r"|paragraph|wrote|writing|write|"
        r"edit|rewrite|reword|phrasing|sentence|wording|prose|plot|scene|"
        r"opening line|character|characters|title)\b", t, re.I))


# ⚠️ THE GAP AFTER THE VERB IS WIDE. "Let's work on the opening scene of my
# lighthouse story" names the PART before the piece, and the trigger has to
# reach past it.
_OPEN_RE = re.compile(
    r"\b(?:let'?s |lets |please )?(?:start|begin|open|work on|working on|"
    r"pick up|continue|resume|get back to|go back to)\b[^.?!]{0,48}?"
    r"\b(?:a |an |the |my |our )?(?:" + _WRITING + r")\b"
    r"(?:\s+(?:called|titled|named)\s+(?P<title>[^.?!\n]{2,80}))?",
    re.I)

# ⚠️⚠️ NAMING A PIECE IS THE MOMENT TO REMEMBER IT. The first time a story
# comes up, it often comes up like this:
#
#   "I need help with the plot outline. It is called 'The Salt Road'. It is
#    a story about two sisters who carry salt across a desert."
#
# That sentence is the project's name AND its description, in the person's
# own words — both are kept, or weeks later "my story" reaches nothing.
_NAMED_RE = re.compile(
    r"\b(?:it|this|that|mine|the title|its title|my title|"
    r"(?:the|my|our) (?:" + _WRITING + r"))\s+(?:is|was|'s|will be)\s+"
    r"(?:called|titled|named|going to be called)?\s*"
    r"[\"“‘'](?P<title>[^\"”’']{2,80})[\"”’'](?![A-Za-z])", re.I)

# ⚠️⚠️ CLOSING NEEDS A PIECE IN THE SENTENCE. A bare "That's it" usually means
# "yes, that is right", and with a draft open it would shut it
# mid-conversation. "That's it for tonight" and "close the story" still close;
# nothing here deletes.
_CLOSE_RE = re.compile(
    r"\b(?:that'?s|that is)\s+(?:it|all)\s+for\s+(?:now|today|tonight)\b"
    r"|\b(?:we'?re|we are|i'?m|i am)\s+(?:done|finished)\s+(?:with\s+)?"
    r"(?:the|this|my|our)\s+(?:" + _WRITING + r")\b"
    r"|\b(?:close|finish|put away|set aside)\s+(?:the\s+|this\s+|my\s+)?"
    r"(?:" + _WRITING + r")\b", re.I)


_NOTE_RE = re.compile(
    r"\b(?:make|leave|add|jot)\s+(?:a\s+)?note\b[^\w]*(?:that|about|saying|:)?\s*"
    r"(?P<note>.+)$"
    r"|^note(?:\s+that|\s*:)\s*(?P<note2>.+)$"
    r"|\bremember\s+(?:that\s+)?(?P<note3>[^.?!]{6,160})\s+about\s+(?:this|that)\b",
    re.I)
# A fragment the person quoted — the anchor they meant, said in their words.
_QUOTED = re.compile(r"[\"“]([^\"”]{6,120})[\"”]")


def note_from(text_in, db_path=None):
    """Make a note because the person asked for one. A sentence, or None.

    ⚠️ THE ANCHOR IS THE HARD PART AND IT IS GUESSED, SO IT IS STATED. "Make
    a note that this opener buries the claim" does not say WHICH passage. If
    they quoted one, that is the anchor and there is nothing to guess. If they
    did not, it anchors to where the writing stops — the same assumption the
    block already makes about "where we are" — and the confirmation SAYS what
    it attached to, so a wrong guess is visible and correctable rather than
    silently wrong.

    ⚠️ This is the shape `act` already follows: a literal trigger, an explicit
    confirmation, and no judgement about whether the observation is any good.
    """
    cur = current(db_path)
    if not cur or cur.get("locked"):
        return None
    m = _NOTE_RE.search(" ".join((text_in or "").split()))
    if not m:
        return None
    note = (m.group("note") or m.group("note2") or m.group("note3") or "").strip()
    note = note.strip(" .\"'“”")
    if len(note) < 4:
        return None
    q = _QUOTED.search(text_in or "")
    if q:
        anchor = q.group(1)
        where = f"“{anchor[:48]}”"
        # ⚠️ THE QUOTE IS THE ANCHOR, NOT THE NOTE. Left in, every quoted note
        # reads back as the passage followed by the remark, and the remark —
        # the only part worth keeping — gets truncated out of the 120 chars.
        note = note.replace(anchor, "")
        note = note.strip(" .,;:—-\"'“”") or "—"
    else:
        # ⚠️ The last sentence of the draft, not the last 260 words — an
        # anchor has to be short enough to survive the rest being reworded.
        tail_words = (cur.get("body") or "").split()
        anchor = " ".join(tail_words[-14:]) if tail_words else ""
        where = "where the writing stops" if anchor else "the piece as a whole"
    if not anchor:
        return None
    annotate(anchor, note, db_path)
    return f"Noted, against {where}: {note}"


def act(text_in, db_path=None):
    """Open or close a draft because the person said so. A sentence, or None.

    ⚠️ ACTED ON BEFORE THE BLOCK IS BUILT — the accountant's lesson: a read
    block alone means a request is recognised, answered, and stores NOTHING.
    The same shape here would be Mati agreeing to work on an essay and
    forgetting it by the next turn, which is exactly what this module exists
    to prevent.

    ⚠️ A LITERAL TRIGGER, NOT A JUDGEMENT. Opening a draft is a small,
    reversible act, but a false positive would hijack a conversation into
    being about writing. The patterns require a writing NOUN, not just a verb.

    ⚠️ AND IT NEVER WRITES THE PERSON'S PROSE. `act` only opens and closes.
    `revise` exists but nothing calls it automatically — an editor marks a
    passage, it does not rewrite the manuscript while the author is out.
    """
    t = " ".join((text_in or "").split())
    if not t:
        return None
    # ⚠️ NOTES FIRST. "make a note that we should open with the claim"
    # contains "open" and would otherwise be read as a request to open a
    # draft — the note trigger is the more specific reading and wins.
    said = note_from(text_in, db_path)
    if said:
        return said
    cur = current(db_path)

    # 1. NAMED: "It is called 'The Salt Road'" in a message about writing.
    # ⚠️ THE WRITING NOUN IS REQUIRED IN THE SAME MESSAGE. "It is called
    # 'the dial'" about a radio button is not a piece of writing.
    m = _NAMED_RE.search(t)
    if m and asks_about_draft(t):
        title = m.group("title").strip(" .,;:")
        if cur and cur["title"].lower() == title.lower():
            if not cur.get("about"):
                open_draft(title, db_path=db_path, about=t)   # fill it in
            return None                  # already in hand; say nothing
        title = open_draft(title, db_path=db_path, about=t)
        return (f"I'll keep “{title}” open as what we're working on, with "
                f"what you just told me about it, until you say we're done.")

    # 2. A KNOWN TITLE, QUOTED: resume it.
    known = find_title(t, db_path)
    if known and not (cur and cur["title"] == known):
        open_draft(known, db_path=db_path)
        return f"Back to “{known}”."

    if _CLOSE_RE.search(t) and cur:
        title = close(db_path)
        return (f"Closed “{title}” for now — it is kept, and “let's work on "
                f"{title}” brings it back.") if title else None

    m = _OPEN_RE.search(t)
    if not m:
        return None
    title = (m.group("title") or "").strip(" \"'“”")
    if not title:
        # ⚠️ "let's work on my story" with one already open means CONTINUE,
        # not start a nameless second one.
        if cur:
            return None
        # ⚠️ AND WITH NONE OPEN IT MEANS THE LAST ONE, NOT A QUESTION. "Which
        # piece should I open?" REPLACES the reply, and would do so on any
        # sentence with "start … story" in it.
        last = latest(db_path)
        if not last:
            return None                  # nothing to resume; just talk
        open_draft(last, db_path=db_path)
        return f"Back to “{last}”."
    if cur and cur["title"].lower() == title.lower():
        return None                      # already in hand; say nothing
    title = open_draft(title, db_path=db_path)
    return f"Open: “{title}”. I will keep it until you say we are done."


def recall_query(text_in, db_path=None):
    """What to search for when the person refers to the piece in hand.

    ⚠️⚠️ THIS IS WHAT "MY STORY" MEANS. In "Do you recall the story you are
    helping me with?" the only distinctive word is `story`, and passages that
    contain it — myths, say — tie with the episodes about the piece and win.
    The piece's own name and the person's own description of it ("…two sisters
    who carry salt across a desert") carry the words those conversations actually used.

    None unless a piece is open, readable, and this turn is about the
    writing. The title is QUOTED so `notes.asking_part` keeps it whatever
    sentence it lands in.
    """
    cur = current(db_path)
    if not cur or cur.get("locked"):
        return None
    if not asks_about_draft(text_in, cur["title"]):
        return None
    return f"“{cur['title']}” {cur.get('about') or ''}".strip()


def all_drafts(db_path=None, limit=20):
    try:
        conn = sqlite3.connect(f"file:{_db(db_path)}?mode=ro", uri=True)
    except sqlite3.Error:
        return []
    try:
        return [{"title": t, "status": s, "touched": u}
                for t, s, u in conn.execute(
                    f"SELECT title, status, touched FROM {TABLE} "
                    f"ORDER BY touched DESC LIMIT {int(limit)}")]
    except sqlite3.Error:
        return []
    finally:
        conn.close()


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--open", metavar="TITLE")
    ap.add_argument("--close", action="store_true")
    a = ap.parse_args(argv)
    from . import vault
    if not vault.unlocked():
        vault.unlock(reason="read your drafts")
    if a.open:
        print(f"  open: {open_draft(a.open)}")
    elif a.close:
        print(f"  closed: {close() or '(nothing open)'}")
    cur = current()
    if cur:
        print(f"  in hand: {cur['title']}"
              f"  ({cur.get('words', '?')} words, touched {cur['touched']})")
    else:
        print("  nothing open")
    for d in all_drafts(limit=6):
        print(f"    {d['status']:<5} {d['title'][:48]}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
