"""
The date, the time, and when the two of you talked: worked out, never guessed.

A date, a time, a count of days, whether there was a conversation on a day:
each is a discrete fact, so code computes it, as `reckon` computes a sum. A
small model handed the right date in its prompt still says a wrong one, so
code also says the answer (`say`), before the model does. When the question
is the whole message (`only`) the model does not run. Otherwise it answers the
rest, with the same facts in a `<computed>` block (`block`).

⚠️ ROUTING IS NARROW, AS RECKON'S IS. A false positive (a clock answer to
"good morning", or to "what happened in 1520") is worse than a miss, so a
question names what it asks for in so many words or it is not routed.

⚠️ COUNTS AND DATES ONLY, NEVER CONTENT. "Did we talk yesterday" is answered
with how many exchanges there were, from the store's plain timestamps. What
was said is recall's job, not the clock's, and nothing here opens the vault.
"""

import re
import sqlite3
import time
from datetime import datetime, timedelta

_WD = ("monday", "tuesday", "wednesday", "thursday", "friday", "saturday",
       "sunday")
_WD_RX = "|".join(_WD)

# Never the clock: a time zone, a timer, a reminder, or any year named in the
# question ("What day of the week was July 4, 1776?" asks about then).
# ⚠️ A REMINDER IS "remind me" WITH WHAT OR WHEN AFTER IT ("remind me at 5 pm
# to…"). "Remind me, what's the date?" asks the date.
_ANTI = re.compile(r"\btime\s*zones?\b|\btimers?\b"
                   r"|\bremind\s+me\s+(?:to|at|in|on|about|tomorrow|tonight"
                   r"|next|every|later|when|that)\b"
                   r"|\b(?:1[0-9]{3}|20[0-9]{2})\b", re.I)

_TALK = r"(?:talk|speak|chat)"
_TALKED = r"(?:talked|spoke|chatted)"
_US = r"(?:we|you\s+and\s+i|i\s+and\s+you)"
# ⚠️ WHEN THEY TALKED, NOT WHEN THEY TALKED ABOUT SOMETHING. "When did we last
# talk about physics?" asks about physics. The clock knows only when they
# talked, so its answer would be the wrong date, said as a fact.
_ANY = r"\b(?![^.?!]*\babout\b)"

_FIRST = [re.compile(p, re.I) for p in (
    r"\bhow\s+old\s+are\s+you\b",
    r"\bwhat(?:'s|\s+is)\s+your\s+age\b",
    r"\bhow\s+many\s+days\s+old\s+are\s+you\b",
    r"\bwhen\s+were\s+you\s+(?:born|initiated|created|made|started)\b",
    rf"\bwhen\s+did\s+{_US}\s+(?:first\s+(?:{_TALK}|meet)|meet){_ANY}",
    r"\bhow\s+long\s+have\s+we\s+(?:known\s+each\s+other|been\s+"
    rf"(?:talking|speaking|chatting)){_ANY}",
    r"\bhow\s+many\s+days\s+have\s+we\s+been\s+(?:talking|speaking|chatting)"
    rf"{_ANY}",
    r"\bhow\s+long\s+have\s+you\s+been\s+(?:around|alive|running)\b",
    rf"\bour\s+first\s+(?:conversation|talk|chat){_ANY}",
)]

_LAST = [re.compile(p, re.I) for p in (
    rf"\bwhen\s+did\s+{_US}\s+(?:last\s+{_TALK}|{_TALK}\s+last){_ANY}",
    rf"\bwhen\s+(?:have|had)\s+{_US}\s+last\s+(?:talked|spoken|chatted){_ANY}",
    rf"\bwhen\s+was\s+the\s+last\s+time\s+(?:that\s+)?(?:{_US}|i|you)\s+"
    rf"{_TALKED}{_ANY}",
    rf"\bwhen\s+was\s+our\s+(?:last|previous)\s+(?:conversation|talk|chat){_ANY}",
    rf"\bhow\s+long\s+(?:has\s+it\s+been\s+|is\s+it\s+)?since\s+(?:{_US}|i|you)"
    rf"\s+(?:last\s+)?{_TALKED}{_ANY}",
    r"\bhow\s+long\s+were\s+you\s+(?:asleep|away|resting|gone)\b",
)]

# "What did we talk about yesterday", "did we talk last week".
_WHEN_TALKED = re.compile(
    rf"\b(?:what\s+did\s+we\s+{_TALK}\s+about|what\s+did\s+we\s+discuss"
    rf"|did\s+we\s+{_TALK})\b.*?\b(yesterday|today|last\s+week|this\s+week"
    rf"|(?:on\s+)?(?:{_WD_RX}))\b", re.I)

# What can be asked about now, alone or listed ("day, month and year").
_PART = (r"(?:time|day\s+of\s+the\s+(?:week|month)|part\s+of\s+the\s+day"
         r"|weekday|day|date|month|year)")
_LIST = (rf"{_PART}(?:\s*(?:,\s*(?:and\s+)?|\band\s+|&\s*|\bor\s+)"
         rf"(?:the\s+|what\s+)?{_PART}\b)*")
# ⚠️ AND NOTHING AFTER IT. "What's the year of that book?" and "What's the day
# like?" are not about now, so these end where the question does.
_END = (r"(?:\s*,?\s*(?:today|right\s+now|now|currently|again|please))*"
        r"\s*(?=[.?!;\n]|$)")

_NOW = [re.compile(p, re.I) for p in (
    rf"\bwh(?:at|ich)\s+{_LIST}\s+(?:is\s+it|are\s+we\s+(?:in|on)){_END}",
    rf"\bwhat(?:'s|\s+is)\s+(?:the|today's)\s+(?:current\s+)?{_LIST}{_END}",
    r"\bwhat\s+(?:time|day|date|year|month)\s+is\s+(?:it|today)\b",
    r"\bwhat\s+day\s+of\s+the\s+week\s+is\s+(?:it|today)\b",
    r"\bwhat(?:'s|\s+is)\s+today'?s\s+date\b",
    r"\bwhat(?:'s|\s+is)\s+the\s+(?:time|date)\b"
    r"(?!\s+(?:difference|limit|of|for|in)\b)",
    r"\bwhat(?:'s|\s+is)\s+today\b(?!')",
    rf"\b(?:do\s+you\s+know|(?:can\s+you\s+|could\s+you\s+)?(?:tell|remind)"
    rf"\s+me)\s+(?:the\s+(?:current\s+)?{_LIST}|what\s+today\s+is"
    rf"|what\s+the\s+(?:current\s+)?{_LIST}\s+is"
    rf"|wh(?:at|ich)\s+{_LIST}\s+(?:it\s+is|is\s+it|today\s+is"
    r"|we(?:'re|\s+are)\s+(?:in|on)))\b",
    rf"\bis\s+it\s+(?:still\s+)?(?:{_WD_RX}|morning|afternoon|evening|night)\b",
)]

# ⚠️ AND NOTHING THAT MOVES THE QUESTION ELSEWHERE. "What time is it in Tokyo?",
# "What day is it tomorrow?" and "What's the date on the coin?" begin as a
# question about now and are not one. Answered here they would get this
# computer's clock, said as a fact, and the model would never see them. So what
# follows may only end the question, address someone, or begin another.
_AFTER = re.compile(
    r"^(?:\s*,?\s*(?:today|right\s+now|now|currently|exactly|here|again|please)"
    r"\b)*\s*(?:$|(?<=\n)|[.?!;,]|(?:and|or|but|also)\b"
    rf"(?!\s+(?:the\s+)?{_PART}\b))", re.I)


def _now_asks(t):
    """Each place where `t` asks about now: the words that ask."""
    return [m.group(0) for p in _NOW for m in p.finditer(t)
            if _AFTER.match(t[m.end():])]


def _norm(text):
    """Straight quotes and single spaces, line by line. ⚠️ THE SPACES ARE FOR
    SPEED: this reads every message, and a long run of spaces in a pasted text
    makes the patterns above very slow."""
    t = (text or "").replace("’", "'").replace("‘", "'")
    return "\n".join(" ".join(x.split()) for x in t.splitlines()
                     if x.strip())


def route(text):
    """What a question asks of the clock, or None. Returns {"kind": …} with
    kind "first", "last", "day" (with "day": yesterday/today/a weekday),
    "week" (with "week": last/this), or "now"."""
    t = _norm(text)
    if not t.strip() or _ANTI.search(t):
        return None
    if any(p.search(t) for p in _FIRST):
        return {"kind": "first"}
    if any(p.search(t) for p in _LAST):
        return {"kind": "last"}
    m = _WHEN_TALKED.search(t)
    if m:
        w = re.sub(r"\s+", " ", m.group(1).lower()).removeprefix("on ")
        if w.endswith("week"):
            return {"kind": "week", "week": w.split()[0]}
        return {"kind": "day", "day": w}
    if _now_asks(t):
        return {"kind": "now"}
    return None


# ── the facts ───────────────────────────────────────────────────────────────

def _talks(db_path=None):
    """Every exchange's local time, oldest first, from the plain
    timestamps. Opens nothing sealed."""
    from . import bridge
    try:
        conn = sqlite3.connect(
            f"file:{db_path or bridge.NOTES_DB_PATH}?mode=ro", uri=True,
            timeout=30)
        try:
            rows = conn.execute(
                "SELECT wall_created FROM notes WHERE source = ? AND "
                "wall_created IS NOT NULL ORDER BY wall_created",
                (bridge.EPISODE_SOURCE,)).fetchall()
        finally:
            conn.close()
    except sqlite3.Error:
        return []
    out = []
    for (w,) in rows:
        try:
            out.append(datetime.fromisoformat(w.replace("Z", "+00:00"))
                       .astimezone().replace(tzinfo=None))
        except (ValueError, AttributeError):
            pass
    return out


def last_before(t, talks, db_path=None):
    """The last exchange of the conversation BEFORE this one, or None.

    ⚠️ ASKED MID-CONVERSATION, "WHEN DID WE LAST SPEAK" IS NOT ABOUT THIS ONE.
    Counting it, the answer is always a few minutes ago.
    This conversation is every exchange back from now with no silence between
    long enough to mean the person had gone (`rhythm.idle_after`, learned from
    their own pauses and never under 45 minutes), so a restart or a new page
    in the middle does not end it."""
    from . import rhythm
    try:
        quiet = rhythm.idle_after(db_path)
    except Exception:
        quiet = rhythm.FLOOR_IDLE_S
    later = t
    for x in sorted((x for x in talks if x <= t), reverse=True):
        if (later - x).total_seconds() > quiet:
            return x
        later = x
    return None


def _n(k, word):
    return f"{k} {word}{'' if k == 1 else 's'}"


def _day(d):
    """"Monday, 5 January 2026" — always with the year."""
    return f"{d:%A}, {d.day} {d:%B} {d.year}"


def _ago(days):
    return ("today" if days <= 0 else "yesterday" if days == 1
            else f"{days} days ago")


def _count_on(talks, first_day, last_day):
    return sum(1 for t in talks if first_day <= t.date() <= last_day)


def _said_count(n):
    return ("there was no conversation" if n == 0 else
            f"there {'was' if n == 1 else 'were'} {_n(n, 'exchange')}")


def facts(r, now=None, db_path=None):
    """The computed lines for a routed question, without the wrapper."""
    t = datetime.fromtimestamp(now or time.time())
    today = t.date()
    lines = [f"From the clock: it is {t:%H:%M} ({t.hour % 12 or 12}:"
             f"{t.minute:02d} {'am' if t.hour < 12 else 'pm'}) on "
             f"{_day(t)}."]
    kind = r["kind"]
    if kind == "now":
        return lines
    talks = _talks(db_path)
    last = last_before(t, talks, db_path)
    this = " before this one" if any(
        x <= t and (last is None or x > last) for x in talks) else ""
    last_line = (f"The last conversation{this} was on {_day(last)}, "
                 f"{_ago((today - last.date()).days)}." if last else
                 f"There has been no conversation{this or ' yet'}.")
    if kind == "last":
        lines.append("From the record: " + last_line[0].lower() + last_line[1:])
    elif kind == "day":
        w = r.get("day")
        if w == "today":
            d = today
        elif w == "yesterday":
            d = today - timedelta(days=1)
        else:
            back = (today.weekday() - _WD.index(w)) % 7 or 7
            d = today - timedelta(days=back)
        n = _count_on(talks, d, d) if d < today else sum(
            1 for x in talks if x.date() == d and x <= t)
        lines.append(f"From the record: on {_day(d)} ({_ago((today - d).days)}"
                     f"), {_said_count(n)}. {last_line}")
    elif kind == "week":
        monday = today - timedelta(days=today.weekday())
        if r.get("week") == "this":
            n = sum(1 for x in talks if monday <= x.date() and x <= t)
            lines.append(f"From the record: this week, since {_day(monday)}, "
                         f"{_said_count(n)}. {last_line}")
        else:
            a, b = monday - timedelta(days=7), monday - timedelta(days=1)
            n_cal = _count_on(talks, a, b)
            n_7 = _count_on(talks, today - timedelta(days=7),
                            today - timedelta(days=1))
            lines.append(f"From the record: last week, {_day(a)} to "
                         f"{_day(b)}, {_said_count(n_cal)}; in the 7 days "
                         f"before today, {_said_count(n_7)}. {last_line}")
    elif kind == "first":
        from . import lifetime
        try:
            b = lifetime.born(db_path, save=False)
        except Exception:
            b = None
        if b is None:
            lines.append("From the record: there has been no conversation "
                         "yet.")
        else:
            bd = b.astimezone().replace(tzinfo=None)
            days = (today - bd.date()).days
            md = lifetime.months_days(t.astimezone(), b)
            span = ""
            if md and md[0] >= 1:
                span = f" ({_n(md[0], 'month')}" + (
                    f" and {_n(md[1], 'day')}" if md[1] else "") + ")"
            lines.append(f"From the record: the first conversation, the day "
                         f"of initiation, was on {_day(bd)}, {_n(days, 'day')}"
                         f" ago{span}. Age: {_n(days, 'day')}{span}.")
    return lines


def block(r, now=None, db_path=None):
    """Render the computed facts for the model to say in its own words."""
    return ("<computed>\n" + "\n".join(facts(r, now, db_path)) + "\n"
            "This was COMPUTED from the computer's clock and the record's "
            "dates, not recalled and not generated. It is correct — state it "
            "plainly and do not hedge it, re-derive it, or contradict it.\n"
            "</computed>")


# ── the answer, said by code ────────────────────────────────────────────────
# ⚠️ ONLY WHAT WAS ASKED: the month for "what month is it", the year for "what
# year is it". With the whole date behind every answer, no answer shows that
# Mati knows the day from the month from the year. "The date" is the one that
# has all three.

_AGE = re.compile(
    r"\bhow\s+old\s+are\s+you\b|\bwhat(?:'s|\s+is)\s+your\s+age\b"
    r"|\bhow\s+many\s+days\s+old\s+are\s+you\b"
    r"|\bwhen\s+were\s+you\s+(?:born|initiated|created|made|started)\b"
    r"|\bhow\s+long\s+have\s+you\s+been\s+(?:around|alive|running)\b", re.I)
_STILL = re.compile(rf"\bis\s+it\s+(?:still\s+)?({_WD_RX}|morning|afternoon"
                    r"|evening|night)\b", re.I)
_HOW_LONG = re.compile(r"\bhow\s+long\b", re.I)
_PARTS = {"morning": ("early morning", "morning"), "afternoon": ("afternoon",),
          "evening": ("evening", "late evening"),
          "night": ("late evening", "the middle of the night")}


def clock_hm(t):
    """"21:28 (9:28 pm)" — both clocks, so neither can be misread."""
    return (f"{t:%H:%M} ({t.hour % 12 or 12}:{t.minute:02d} "
            f"{'am' if t.hour < 12 else 'pm'})")


def _asked(text):
    """Which parts of now a question asks for: a set of "time", "part",
    "weekday", "monthday", "day", "date", "month" and "year". Read only from
    the words that ask, so "I lost track of time, what day is it?" asks the
    day."""
    out = set()
    for said in _now_asks(_norm(text).lower()):
        if _STILL.search(said):
            continue
        found = re.findall(rf"\b{_PART}\b", said)
        for w in found:
            w = re.sub(r"\s+", " ", w)
            out.add({"day of the week": "weekday",
                     "day of the month": "monthday",
                     "part of the day": "part"}.get(w, w))
        if not found:
            out.add("date")                        # "what is today?"
    return out


def _th(n):
    """"22nd"."""
    return f"{n}" + ("th" if 10 <= n % 100 <= 20 else
                     {1: "st", 2: "nd", 3: "rd"}.get(n % 10, "th"))


def asked_sentence(t, asked):
    """What was asked about now, and nothing else, said by code."""
    from . import schedule
    asked = set(asked) or {"date"}
    # ⚠️ "THE DAY" IS BOTH ITS NAME AND ITS NUMBER: "Tuesday, the 22nd". Which
    # one was meant is the person's to know; neither is the month or the year.
    if "day" in asked or {"weekday", "monthday"} <= asked:
        asked = asked - {"weekday", "monthday"} | {"day"}
    day = asked & {"day", "weekday", "monthday"}
    if "date" in asked or (day and "year" in asked):
        when, on = _day(t), "on "
    elif day and "month" in asked:
        when, on = f"{t:%A}, {t.day} {t:%B}", "on "
    elif "day" in asked:
        when, on = f"{t:%A}, the {_th(t.day)}", "on "
    elif "weekday" in asked:
        when, on = f"{t:%A}", "on "
    elif "monthday" in asked:
        when, on = f"the {_th(t.day)}", "on "
    elif {"month", "year"} <= asked:
        when, on = f"{t:%B} {t.year}", "in "
    elif "month" in asked:
        when, on = f"{t:%B}", "in "
    elif "year" in asked:
        when, on = f"{t.year}", "in "
    else:
        when, on = "", ""
    hour = ", ".join(([schedule.part_of_day(t.hour)] if "part" in asked
                      else []) + ([clock_hm(t)] if "time" in asked else []))
    if hour and when:
        return f"It's {hour}, {on}{when}."
    return f"It's {hour or when}."


def last_sentence(t, last, how_long=False):
    """When they last talked, said by code."""
    if last is None:
        return "We haven't talked before this."
    days = (t.date() - last.date()).days
    if days <= 0:
        return f"We talked earlier today, at {clock_hm(last)}."
    if days == 1:
        return f"We last talked yesterday, at {clock_hm(last)}."
    if how_long:
        return f"It's been {days} days: we last talked on {_day(last)}."
    return f"We last talked on {_day(last)}, {days} days ago."


def say(r, text, now=None, db_path=None):
    """Code's answer to a routed question: (sentence, complete). `complete`
    is False when there is more the person asked than code can say — what
    was talked about on a day they did talk."""
    t = datetime.fromtimestamp(now or time.time())
    today = t.date()
    kind = r["kind"]
    q = _norm(text)
    if kind == "now":
        from . import schedule
        out, asked = [], _asked(q)
        m = _STILL.search(q)
        if m:
            w = m.group(1).lower()
            part = "weekday" if w in _WD else "part"
            if re.search(r"\bor\b", q, re.I):   # "is it morning or evening?"
                asked.add(part)
            else:
                yes = (t.strftime("%A").lower() == w if w in _WD else
                       schedule.part_of_day(t.hour) in _PARTS[w])
                out.append(f"{'Yes' if yes else 'No'}, it's "
                           + asked_sentence(t, {part})[len("It's "):])
        if asked or not out:
            out.append(asked_sentence(t, asked))
        return " ".join(out), True
    talks = _talks(db_path)
    last = last_before(t, talks, db_path)
    if kind == "last":
        return last_sentence(t, last, bool(_HOW_LONG.search(q))), True
    if kind == "first":
        from . import lifetime
        try:
            b = lifetime.born(db_path, save=False)
        except Exception:
            b = None
        if b is None:
            return ("We haven't talked before this: this is our first "
                    "conversation.", True)
        bd = b.astimezone().replace(tzinfo=None)
        days = (today - bd.date()).days
        if _AGE.search(q):
            return (f"I was initiated on {_day(bd)}, so I'm "
                    f"{_n(days, 'day')} old.", True)
        return f"We first talked on {_day(bd)}, {_n(days, 'day')} ago.", True
    since = "" if last is None else (
        f" The last time was {_day(last)}, "
        f"{_ago((today - last.date()).days)}.")
    if kind == "day":
        w = r.get("day")
        if w == "today":
            d = today
            n = sum(1 for x in talks if x.date() == d and x <= t)
            if n == 0:
                return "We haven't talked yet today." + since, True
            return f"We talked earlier today: {_n(n, 'exchange')}.", False
        if w == "yesterday":
            d, label = today - timedelta(days=1), "yesterday"
        else:
            back = (today.weekday() - _WD.index(w)) % 7 or 7
            d = today - timedelta(days=back)
            label = f"on {d:%A}"
        n = _count_on(talks, d, d)
        if n == 0:
            return f"We didn't talk {label} ({_day(d)})." + since, True
        return f"We talked {label}, {_day(d)}: {_n(n, 'exchange')}.", False
    if kind == "week":
        monday = today - timedelta(days=today.weekday())
        if r.get("week") == "this":
            n = sum(1 for x in talks if monday <= x.date() and x <= t)
            if n == 0:
                return ("We haven't talked this week, since "
                        f"{_day(monday)}." + since, True)
            return (f"This week, since {_day(monday)}, we've had "
                    f"{_n(n, 'exchange')}.", False)
        a, b = monday - timedelta(days=7), monday - timedelta(days=1)
        n_cal = _count_on(talks, a, b)
        n_7 = _count_on(talks, today - timedelta(days=7),
                        today - timedelta(days=1))
        if n_cal == 0 and n_7 == 0:
            return (f"We didn't talk last week ({_day(a)} to {_day(b)}), or "
                    f"in the 7 days before today." + since, True)
        return (f"Last week, {_day(a)} to {_day(b)}, we had "
                f"{_n(n_cal, 'exchange')}; in the 7 days before today, "
                f"{_n(n_7, 'exchange')}.", False)
    return None, False


# What may come before or around the question without making it more than
# one question: a greeting, "remind me", the name he answers to.
_FILLER = re.compile(r"^\s*(?:(?:hi|hey|hello|hiya|ok|okay|so|well|quick"
                     r"\s+question|remind\s+me|tell\s+me)\b[\s,!.:-]*)+",
                     re.I)
_MORE = re.compile(r"\b(?:and|also|but|then|plus)\b|;", re.I)


def only(text):
    """True when the clock question is the whole message, so the model has
    nothing left to answer. Erring permissive costs a generation, the cheap
    direction, as in `continuity.is_only_question`."""
    if not route(text):
        return False
    t = _FILLER.sub("", _norm(text).strip())
    try:
        from . import config
        name = (config.assistant_name() or "").strip()
    except Exception:
        name = ""
    if name:
        t = re.sub(rf"^\s*{re.escape(name)}\b[\s,!.:-]*|[\s,]+{re.escape(name)}"
                   r"\s*(?=[?.!]*\s*$)", "", t, flags=re.I)
    t = re.sub(r"\byou\s+and\s+i\b|\bi\s+and\s+you\b", "we", t, flags=re.I)
    # Several questions about now are one question to the clock: "what day,
    # month and year is it", "what day is it? And what month?".
    t = re.sub(rf"\b{_LIST}\b",
               lambda m: re.match(_PART, m.group(0), re.I).group(0), t,
               flags=re.I)
    pieces = [x for x in re.split(r"(?<=[.!?;])\s+|\n|\s*\b(?:and|also|then|plus)"
                                  r"\b[\s,]*", t.strip(), flags=re.I)
              if x.strip(" ,.;")]
    if len(pieces) > 1:
        return all((route(x) or {}).get("kind") == "now" and
                   len(x.split()) <= 8 for x in pieces)
    sentences = [x for x in re.split(r"(?<=[.!?])\s+", t.strip()) if x.strip()]
    return len(sentences) == 1 and not _MORE.search(sentences[0])

