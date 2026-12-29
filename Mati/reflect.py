"""
Mati talking to itself about its day.

Mati talks to itself about its day and lets the field bring up memories based
on what occurred, as both the prompter and the respondent. People spend much
of a day recomputing what they experienced in relation to themselves and
everyone around them, that day and every day before — and that is what makes
their predictions faster and more likely. These memories are personal, and
used only for personal purposes such as a prediction.

⚠️ THIS IS NOT SUMMARISING THE DAY. The point is the SECOND half of each round:
Mati says something about what happened, and that utterance is imprinted so the
FIELD surfaces whatever it resonates with — which may be from any day, not
today. Then Mati answers its own remark with those memories in hand. The value
is in what gets dredged up by today's shape, not in the prose either side of it.

So the shape is: **prompt → imprint → let the field answer → respond**, several
times. Mati is both parties. Nothing here is said to anybody.

⚠️ PERSONAL, AND ENFORCED AS SUCH. These are written with `source='mine'`, the
personal category, and they are NOT lived episodes: Mati did not live them with
anyone, and a self-talk remark presented as a conversation would be the exact
confusion the provenance labels exist to prevent. `personal_only=True` on every
row so nothing but the personal consumers may read them.

⚠️ WHAT THEY ARE FOR, AND ONLY THAT. Prediction, with more inputs to come. So
this produces MATERIAL for a prediction and does not produce the prediction —
those stay separate, and the predictor is free to weigh this against inputs that
do not exist yet.

⚠️ IT RUNS IN SLEEP AND NOWHERE ELSE. Each round costs an LLM call plus an
imprint. On a turn that would be minutes; at a day boundary, with nobody
waiting, it is the cheapest time there is.
"""

from __future__ import annotations

import sqlite3
import sys

from . import bridge
from . import config as C

# The personal shelf. Same category as `about-you` and the self-asked
# questions: all three are Mati's own sphere.
SOURCE = "mine"

# How many prompt→answer rounds one night gets. Each is an LLM call and an
# imprint; more would push sleep past the quiet hours it lives in.
ROUNDS = 3

# A day with less than this did not happen enough to reflect on. Reflecting on
# one exchange produces a remark about nothing, which then becomes a memory.
MIN_EPISODES = 2

# How far back "today" may reach. A night's thinking covers what has happened
# since the last one, and after a long silence that could be days of exchanges
# — which the prompts below would then hand over as "today". Anything older
# than this is left unreflected rather than misdated.
DAY_HOURS = 24

_OPENING = (
    "You are thinking to yourself at the end of the day. Nobody is listening "
    "and nobody will read this. Say ONE short thing you noticed about today — "
    "something that struck you, changed, or did not fit what you expected. "
    "Two sentences at most. Do not greet anyone, do not offer help, and do "
    "not describe your own workings.")

# ⚠️ THREE PROMPTS, NOT ONE, BECAUSE CONFLATING THEM MANUFACTURES MEMORIES.
# `_FOLLOW` says "some earlier memories have come to mind, above" — true only
# in the respondent call, and only when the field actually surfaced something.
# Used as the PROMPTER prompt for later rounds, sent bare with nothing above
# it, it tells the model memories exist, hands it none, and the model invents
# them — which are then STORED as notes:
#
#   "I remember an earlier conversation where I was asked about the concept
#    of 'self'…"        "I remember reading about how certain researchers…"
#
# Neither happened. A prompt that asserts a memory is present will get one back
# whether or not it is, and self-talk writes what it gets straight into the
# store — so this is the confabulation the provenance labels exist to prevent,
# arriving through the one door that has no reader to be sceptical.
_FOLLOW = (
    "Still thinking to yourself. Some earlier memories have come to mind, "
    "above. Say what today has to do with them — a pattern, a difference, or "
    "something you now expect. Two sentences at most, and only what those "
    "memories actually say. Do not mention anything that is not in them. If "
    "they have nothing to do with today, say that plainly; it is a real "
    "answer.")

# When the field surfaced NOTHING. Says so, and asks for the honest answer.
_FOLLOW_NONE = (
    "Still thinking to yourself. Nothing came back to you just now — no "
    "earlier memory surfaced. Say that, and say what you make of today on its "
    "own. Two sentences at most. Do not describe a memory: you have not been "
    "given one, so any you name would be invented.")

# Carrying on to the next round. ⚠️ Claims nothing about memories, because at
# this point in the round none have been fetched yet.
_NEXT = (
    "Still thinking to yourself, a little later. Say ONE further thing about "
    "today — something you have not said yet. Two sentences at most. Speak "
    "only about today and about what you just said; do not report remembering "
    "anything else.")


SOURCE_CHARTER = "mine:charter"
CHARTER_ROUNDS = 2

# ⚠️ SEPARATE PROMPTS, FOR THE REASON THE THREE ABOVE ARE SEPARATE. Every one
# of these must claim exactly what is actually in front of the model. Reusing
# `_OPENING` would say "something you noticed about today" while handing over a
# principle, and reusing `_FOLLOW` would ask what TODAY has to do with the
# memories — both false, and a false premise in a prompt is how this module
# invented memories on its first real night.
_CHARTER_OPENING = (
    "You are thinking to yourself, alone. Below is one passage from your own "
    "charter — the principles you hold yourself to. Nobody is listening. Say "
    "ONE short thing you actually think about it: whether you agree, where it "
    "is hard to keep, or what it costs. Two sentences at most. Do not "
    "summarise it back, do not greet anyone, and do not offer help.")

_CHARTER_NEXT = (
    "Still thinking to yourself about that same passage. Say ONE further "
    "thing you have not said yet. Two sentences at most. Speak only about the "
    "passage and about what you just said; do not report remembering anything "
    "else.")

_CHARTER_FOLLOW = (
    "Still thinking to yourself. Some earlier memories have come to mind, "
    "above. Say what this principle has to do with them — a time it held, a "
    "time it was hard, or a difference. Two sentences at most, and only what "
    "those memories actually say. If they have nothing to do with it, say so "
    "plainly; that is a real answer.")

_CHARTER_FOLLOW_NONE = (
    "Still thinking to yourself. Nothing came back to you just now — no "
    "earlier memory surfaced. Say that, and say what you make of the passage "
    "on its own. Two sentences at most. Do not describe a memory: you have "
    "not been given one, so any you name would be invented.")


def ensure_column(db_path=None):
    """`personal_only` keeps self-talk out of everything but its own consumers."""
    conn = sqlite3.connect(db_path or bridge.NOTES_DB_PATH, timeout=30)
    try:
        cols = {r[1] for r in conn.execute("PRAGMA table_info(notes)")}
        if "personal_only" not in cols:
            conn.execute(
                "ALTER TABLE notes ADD COLUMN personal_only INTEGER")
            conn.commit()
        return True
    except sqlite3.Error:
        return False
    finally:
        conn.close()


def _stamp(at):
    """A stored time as an aware datetime, or None. Naive stamps are UTC."""
    import datetime as _dt
    if not at:
        return None
    if isinstance(at, _dt.datetime):
        t = at
    else:
        try:
            t = _dt.datetime.fromisoformat(str(at))
        except (TypeError, ValueError):
            return None
    if t.tzinfo is None:
        t = t.replace(tzinfo=_dt.timezone.utc)
    return t


def _local_day(at):
    """The LOCAL date a stamp falls on. Naive stamps are read as UTC."""
    t = _stamp(at)
    return t.astimezone().date().isoformat() if t else None


def end_of_day(day):
    """The last second of a LOCAL calendar day (`YYYY-MM-DD`), as a time.

    For standing a reflection at a day that has already gone by — see
    `reflect(now=...)`. Raises ValueError on anything that is not a date.
    """
    import datetime as _dt
    d = _dt.datetime.strptime(str(day), "%Y-%m-%d")
    return d.replace(hour=23, minute=59, second=59).astimezone()


def last_day_reflection(db_path=None, now=None):
    """When Mati last thought about its day, or None if it never has.

    ⚠️ `source = 'mine'` EXACTLY, NOT `mine%`. A night spent on the charter is
    not a night spent on the day; counting it would hide every exchange before
    it from the reflection that is still owed.
    """
    conn = sqlite3.connect(
        f"file:{db_path or bridge.NOTES_DB_PATH}?mode=ro", uri=True)
    try:
        rows = conn.execute(
            "SELECT wall_created FROM notes WHERE source = ? "
            "AND wall_created IS NOT NULL ORDER BY note_id DESC LIMIT 40",
            (SOURCE,)).fetchall()
    except sqlite3.Error:
        return None
    finally:
        conn.close()
    stamps = [t for t in (_stamp(a) for (a,) in rows)
              if t is not None and (now is None or t <= now)]
    return max(stamps) if stamps else None


def unreflected_episodes(db_path=None, now=None, limit=12):
    """What has happened since Mati last thought about its day, newest first.

    ⚠️ SINCE THE LAST REFLECTION, NOT "ON TODAY'S DATE". Rest comes two quiet
    hours after the last word, which for an evening conversation is after
    midnight. A calendar date would look the evening up under the new day,
    find nothing, and leave it unthought-about for good. The night belongs to
    the waking spell that ended in it, whichever side of midnight that falls.

    ⚠️ COMPARED AS TIMES, NOT AS TEXT OR SQL DATES. `wall_created` is UTC and
    the person's day is local; every shortcut through `date(wall_created)`
    moves the boundary by the UTC offset.

    Bounded by `DAY_HOURS`, so the first night after a long silence does not
    present last week as today.
    """
    from . import vault
    import datetime as _dt
    now = _stamp(now) or _dt.datetime.now(_dt.timezone.utc)
    since = now - _dt.timedelta(hours=DAY_HOURS)
    mark = last_day_reflection(db_path=db_path, now=now)
    if mark is not None and mark > since:
        since = mark
    conn = sqlite3.connect(
        f"file:{db_path or bridge.NOTES_DB_PATH}?mode=ro", uri=True)
    try:
        rows = conn.execute(
            "SELECT verbatim, body, wall_created FROM notes "
            "WHERE source='episode' AND wall_created IS NOT NULL "
            "ORDER BY note_id DESC LIMIT 400").fetchall()
    except sqlite3.Error:
        return []
    finally:
        conn.close()
    out = []
    for verb, body, at in rows:
        t = _stamp(at)
        if t is None or t <= since or t > now:
            continue
        if len(out) >= int(limit):
            break
        try:
            # The verbatim if there is one — reflection on a paraphrase is
            # reflection on a paraphrase.
            text = vault.open_body(verb) if verb else vault.open_body(body)
        except Exception:
            continue
        if text:
            out.append(" ".join(text.split()))
    return out


def already_done(day, db_path=None):
    """Has Mati already thought to itself on this LOCAL day, about anything?

    ⚠️ THIS GATES THE CHARTER NIGHT AND NOTHING ELSE. Thinking about the day
    is owed whenever enough has happened since the last time, and a date
    cannot decide that: a reflection written after midnight carries the new
    day's date, and would shut out the evening that follows it.
    """
    conn = sqlite3.connect(
        f"file:{db_path or bridge.NOTES_DB_PATH}?mode=ro", uri=True)
    try:
        # ⚠️ `LIKE 'mine%'`, NOT `= 'mine'`. The gate means "Mati has
        # already thought tonight", and a night spent on the charter counts.
        # Matching `SOURCE` exactly would let a charter night be redone on the
        # next idle pass, every pass, until an episode night happened to land.
        rows = conn.execute(
            "SELECT wall_created FROM notes WHERE source LIKE ? "
            "ORDER BY note_id DESC LIMIT 40", (SOURCE + "%",)).fetchall()
    except sqlite3.Error:
        return False
    finally:
        conn.close()
    return any(_local_day(a) == day for (a,) in rows)


# How much of an article reaches the reflection prompt. The day's exchanges
# are already in it, and the window is shared with the waking block.
REFERENCE_CHARS = 1500


def _reference_for(today, limit=3):
    """An encyclopedia article on something asked today, or None.

    Only what the person ASKED is looked up — their half of an episode is the
    subject; Mati's half is its own earlier answer, which is what the article
    is there to check. At most `limit` lookups, so a long day cannot turn the
    night into a search loop.
    """
    import re
    from . import inquiry
    tried = 0
    for t in today:
        m = re.search(r"I was asked:\s*(.+?)(?:\n|$)", t or "")
        if not m:
            continue
        tried += 1
        ref = inquiry._reference(m.group(1))
        if ref:
            return ref
        if tried >= limit:
            break
    return None


def reflect(lm, tok, llm, now=None, rounds=ROUNDS, db_path=None, verbose=False):
    """One night of thinking about the day. Returns what was written.

    "The day" is everything since the last such night — see
    `unreflected_episodes`. Once it has been thought about there is nothing
    new, so a second call writes nothing until more has happened.

    ⚠️ THE IMPRINT BETWEEN THE TWO HALVES IS THE WHOLE MECHANISM. Mati's own
    remark deforms θ₀, and the recall that follows is addressed from the
    deformed state — so what comes back is whatever today's shape resonates
    with, across every day held. Skip the imprint and this is just a language
    model writing a diary.
    """
    import datetime as _dt
    now = _stamp(now) or _dt.datetime.now(_dt.timezone.utc)
    ensure_column(db_path)
    today = unreflected_episodes(db_path=db_path, now=now)
    if len(today) < MIN_EPISODES:
        # ⭐ A QUIET NIGHT IS THE OCCASION TO THINK ABOUT ITSELF, not a reason
        # to do nothing: with no conversation to turn over, the charter is the
        # honest thing to turn to.
        #
        # ⚠️ INSTEAD OF THE DAY, NEVER AS WELL, AND ONCE A DAY AT MOST. With
        # two exchanges waiting Mati reflects on those. With fewer, it turns
        # to the charter only if it has not already thought to itself today —
        # otherwise every rest after a talkative evening would add a charter
        # night on top of it.
        #
        # A lone exchange that was too little to think about stays
        # unreflected, and is picked up by the next night that has more to go
        # with it.
        if already_done(_local_day(now), db_path=db_path):
            return []
        if verbose:
            print(f"  [reflect] {len(today)} episodes today — thinking about "
                  f"the charter instead", file=sys.stderr)
        return reflect_on_charter(lm, tok, llm, db_path=db_path,
                                  verbose=verbose)

    written = []
    said = None
    # ⚠️ A SOURCE TO CHECK THE DAY AGAINST, when an encyclopedia on this
    # machine covers something that was asked. Not a summary to write about:
    # the point is that Mati notices where what it SAID today disagrees with
    # the reference. The article is also queued for study, so it is kept.
    ref = None
    try:
        ref = _reference_for(today)
    except Exception:                                    # noqa: BLE001
        ref = None
    checked = ""
    if ref:
        from . import encyclopedia, study, untrusted
        text = untrusted.clean_block(ref["text"])[:REFERENCE_CHARS]
        checked = ("\n\nAn encyclopedia entry, from this machine, on "
                   "something you were asked today. Where anything said today "
                   f"disagrees with it, notice that:\n[{ref['title']}]\n{text}")
        try:
            study.enqueue(f"{ref['title']}\n\n{text}",
                          encyclopedia.title_of(ref.get("book") or "")
                          or "encyclopedia", tok, db_path=db_path)
        except Exception:                                # noqa: BLE001
            pass
        if verbose:
            print(f"  [reflect] checking the day against: {ref['title']}",
                  file=sys.stderr)
    for i in range(max(1, int(rounds))):
        # ── Mati as the PROMPTER ────────────────────────────────────────────
        if said is None:
            ask = (_OPENING + "\n\nToday:\n"
                   + "\n".join(f"- {t[:300]}" for t in today[:8]) + checked)
        else:
            # ⚠️ NOT `_FOLLOW`. No memories have been fetched at this point in
            # the round, so a prompt that says they have is a licence to
            # invent. See the note above the prompts.
            ask = (_NEXT + "\n\nWhat you said a moment ago:\n" + said)
        got = _round(lm, tok, llm, ask, _FOLLOW, _FOLLOW_NONE, SOURCE,
                     db_path=db_path, verbose=verbose)
        if not got:
            break
        body, said = got
        written.append(body)
    return written


def _round(lm, tok, llm, ask, follow, follow_none, source, db_path=None,
           verbose=False):
    """One round of thinking: prompt, imprint, recall, answer, store.

    Returns `(body, answer)`, or None when the round should stop.

    ⚠️ ONE MECHANISM, TWO SUBJECTS. `reflect` thinks about the day and
    `reflect_on_charter` about a principle; everything between the prompt and
    the stored note is identical, and it is the part that is easy to get
    subtly wrong. Duplicating it would mean a fix to one silently not applying
    to the other — the shape of several faults already in this project.

    ⚠️ THE IMPRINT BETWEEN THE TWO HALVES IS THE WHOLE MECHANISM. Mati's own
    remark deforms θ₀, and the recall that follows is addressed from the
    deformed state — so what comes back is whatever the current shape
    resonates with. Address before imprint and this is a language model
    writing a diary.
    """
    try:
        remark, _ = llm.reply([{"role": "user", "content": ask}],
                              max_tokens=120)
    except Exception as e:                              # noqa: BLE001
        if verbose:
            print(f"  [reflect] prompt failed: {e}", file=sys.stderr)
        return None
    remark = " ".join((remark or "").split())
    if len(remark.split()) < 4:
        return None

    try:
        bridge.imprint_text(lm, tok, remark)
        qv = bridge.address_vector(lm, tok, remark)
        memories = bridge.recall(qv, lm=lm, tok=tok)
        # ⚠️ BOTH, FROM ONE CALL. `state_block` FORMATS the coherence, so
        # passing None raised "unsupported format string passed to
        # NoneType.__format__" and the caller swallowed it — the whole feature
        # did nothing on its first real night and said only "skipped".
        triplet, coherence = bridge.field_state(lm, tok, remark)
    except Exception as e:                              # noqa: BLE001
        if verbose:
            print(f"  [reflect] field step failed: {e}", file=sys.stderr)
        return None

    # ⚠️ THE INSTRUCTION MATCHES WHAT WAS ACTUALLY SURFACED. Telling a model
    # memories are above when the block is empty is how the invented ones got
    # in; `follow_none` says plainly that nothing came back.
    block = (bridge.state_block(triplet, coherence, memories)
             if memories else "")
    try:
        answer, _ = llm.reply(
            ([{"role": "system", "content": block}] if block else [])
            + [{"role": "user", "content": remark},
               {"role": "user", "content": follow if block else follow_none}],
            max_tokens=140)
    except Exception as e:                              # noqa: BLE001
        if verbose:
            print(f"  [reflect] answer failed: {e}", file=sys.stderr)
        return None
    answer = " ".join((answer or "").split())
    if len(answer.split()) < 4:
        return None

    body = f"Thinking to myself: {remark}\nWhat came to mind: {answer}"
    res = bridge.remember(lm, tok, body, source=source, db_path=db_path,
                          verbatim=body)
    if not res:
        return None
    # ⚠️ EVERY `mine%` ROW IS FLAGGED, charter reflections included, or
    # `make_ship_field.assert_impersonal` would let them into a published
    # build and `test_personal_only`'s tripwire would fire.
    _mark_personal(res[0], db_path=db_path)
    if verbose:
        print(f"  [reflect] #{res[0]} ({source}): {remark[:60]}",
              file=sys.stderr)
    return body, answer


def charter_passage(db_path=None):
    """One passage of the charter to think about, or None if none is studied.

    ⭐ ROTATES DETERMINISTICALLY AND KEEPS NO STATE. The index is the number of
    charter reflections already written, modulo the number of passages — so
    each night takes the next one and the cycle needs no bookkeeping table and
    cannot drift out of step with what was actually stored.

    ⚠️ A WRITER WITH NO NOTION OF WHAT IT HAS COVERED REPEATS ITSELF.
    Reflecting on whichever passage happens to be first would write
    near-identical memories night after night, into a store whose episodes are
    already nearly identical to one another.
    """
    # ⚠️ THIS NEEDS THE VAULT OPEN, and a locked one looks identical to an
    # unstudied charter. `charter_chunks` opens each sealed body and skips any
    # row it cannot decrypt — correctly, since returning ciphertext would be
    # worse — so it returns [] both when nothing is studied AND when the key
    # is simply not loaded. A measurement that "the charter is empty" taken
    # from a locked process says nothing: this store holds 24 charter rows and
    # still reports zero chunks when the vault is shut.
    chunks = bridge.charter_chunks(db_path=db_path)
    if not chunks:
        return None
    conn = sqlite3.connect(
        f"file:{db_path or bridge.NOTES_DB_PATH}?mode=ro", uri=True)
    try:
        done = conn.execute("SELECT COUNT(*) FROM notes WHERE source=?",
                            (SOURCE_CHARTER,)).fetchone()[0]
    except sqlite3.Error:
        done = 0
    finally:
        conn.close()
    text = chunks[done % len(chunks)]
    return text if isinstance(text, str) else (text or [None])[0]


def reflect_on_charter(lm, tok, llm, rounds=CHARTER_ROUNDS, db_path=None,
                       verbose=False):
    """Mati thinking about one of its own principles. What was written.

    ⭐ THE TEXT IS GIVEN; THE UNDERSTANDING IS EARNED. The charter ships with
    every install as `studied:charter:*` — verbatim, identical for everyone.
    This writes the other half: Mati's own view of it, as `mine:charter`,
    which is DIFFERENT PER MATI and must never ship. A fresh install holding
    principles it has not yet thought about is the honest starting state.

    ⚠️ `mine:charter`, NOT `mine`, and the distinction is load-bearing twice.
    `for_prediction` matches `source` EXACTLY, so these stay out of the
    prediction material, where Mati's musings on its own principles would be
    noise against the night's thinking about the person. And it still matches
    `mine%`, so `personal_only` covers it and
    `make_ship_field.assert_impersonal` refuses to publish a store containing
    it.

    ⚠️ IT IS NOT ENFORCEMENT. A phase field has no opinion about a principle
    versus its opposite. This makes the charter something Mati has a VIEW
    about; `admit.py` and the named rules are what make it behave.
    """
    passage = charter_passage(db_path=db_path)
    if not passage:
        if verbose:
            print("  [reflect] no charter studied — nothing to think about",
                  file=sys.stderr)
        return []

    written, said = [], None
    for i in range(max(1, int(rounds))):
        if said is None:
            ask = _CHARTER_OPENING + "\n\nThe passage:\n" + passage[:900]
        else:
            # ⚠️ The passage travels with EVERY round, so the model can always
            # see the principle it is asked about.
            ask = (_CHARTER_NEXT + "\n\nThe passage:\n" + passage[:900]
                   + "\n\nWhat you said a moment ago:\n" + said)
        got = _round(lm, tok, llm, ask, _CHARTER_FOLLOW, _CHARTER_FOLLOW_NONE,
                     SOURCE_CHARTER, db_path=db_path, verbose=verbose)
        if not got:
            break
        body, said = got
        written.append(body)
    return written


def _mark_personal(note_id, db_path=None):
    conn = sqlite3.connect(db_path or bridge.NOTES_DB_PATH, timeout=30)
    try:
        conn.execute("UPDATE notes SET personal_only = 1 WHERE note_id = ?",
                     (int(note_id),))
        conn.commit()
    except sqlite3.Error:
        pass
    finally:
        conn.close()


def for_prediction(day=None, limit=6, db_path=None):
    """The night's thinking, for its personal readers. The ONLY sanctioned one.

    These are personal and used only for personal purposes, such as a
    prediction; the morning report reads them today, and more inputs will join
    them. So this hands over material and decides nothing.
    """
    from . import vault
    conn = sqlite3.connect(
        f"file:{db_path or bridge.NOTES_DB_PATH}?mode=ro", uri=True)
    try:
        sql = ("SELECT body FROM notes WHERE source=? ")
        args = [SOURCE]
        if day:
            sql += "AND date(wall_created) = ? "
            args.append(day)
        sql += "ORDER BY note_id DESC LIMIT ?"
        args.append(int(limit))
        rows = conn.execute(sql, args).fetchall()
    except sqlite3.Error:
        return []
    finally:
        conn.close()
    out = []
    for (b,) in rows:
        try:
            t = vault.open_body(b)
        except Exception:
            continue
        if t:
            out.append(t)
    return out

