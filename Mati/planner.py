from __future__ import annotations

import re
import sys

QUESTIONS_PROMPT = """Before you plan a task for someone, list what you need to know about their
situation: facts only they can tell you, such as where they are, when, who is
involved, what they already have, and what they can spend. Start your reply
with "QUESTIONS:" and use exactly this form, nothing else:
QUESTIONS:
- <a question>
(2 to 5 questions)"""

PLAN_PROMPT = """You help a person plan a task. Start your reply with "TARGET:" and use
exactly this form, nothing else:
TARGET: <the end state, in one sentence>
STEPS:
1. <an action>
2. <an action>
(2 to 7 steps, in order)
UNKNOWNS:
- <something that has to be found out or decided first>
(write "- none" if nothing has to be found out)
Use only what the person has told you. Do not assume anything about their
situation that they have not said; if a step depends on it, put the question
under UNKNOWNS instead. Do not state prices, addresses, dates, phone numbers
or rules as facts unless they told you."""

FIXED_QUESTIONS = [
    "Where will this happen — where are you, and where does it need to be?",
    "When does it need to be done by?",
    "Who else is involved?",
    "What do you already have for it?",
    "What can you spend on it?",
]
MAX_TOKENS = 300


def _client(prompt):
    from . import llm
    return llm.for_choice(prompt)


def _ask(prompt, user, client=None):
    c = client or _client(prompt)
    text, _ = c.reply([{"role": "user", "content": user}],
                      max_tokens=MAX_TOKENS)
    return text or ""


def parse_questions(text):
    m = re.search(r"^\s*[#*]*\s*QUESTIONS\s*\**\s*:?\s*\**\s*$(.*)", text or "",
                  re.M | re.S | re.I)
    qs = [q.strip() for q in re.findall(r"^\s*[-*•]\s+(.+)$", m.group(1), re.M)
          ] if m else []
    return [q for q in qs if q][:5]


def parse_plan(text):
    h = r"^\s*[#*]*\s*{}\s*\**\s*:?\s*\**"
    t = text or ""
    m = re.search(h.format("TARGET") + r"\s*(.+)$", t, re.M | re.I)
    s = re.search(h.format("STEPS") + r"\s*$(.*?)" + h.format("UNKNOWNS")
                  + r"\s*$", t, re.M | re.S | re.I)
    u = re.search(h.format("UNKNOWNS") + r"\s*$(.*)", t, re.M | re.S | re.I)
    if not (m and s and u):
        return None
    steps = [x.strip() for x in re.findall(r"^\s*\d+[.)]\s+(.+)$", s.group(1),
                                           re.M)]
    unknowns = [x.strip() for x in re.findall(r"^\s*[-*•]\s+(.+)$",
                                              u.group(1), re.M)]
    unknowns = [x for x in unknowns if x.lower().strip(". ") != "none"]
    if not m.group(1).strip() or not steps:
        return None
    return {"target": m.group(1).strip(), "steps": steps[:8],
            "unknowns": unknowns[:5]}


_SPECIFIC = re.compile(
    r"\$\s?\d|\b\d{3}[-.\s]\d{3}[-.\s]\d{4}\b|\bForm\s+[A-Z0-9-]{2,}|"
    r"\b[A-Z]{2}-\d{2,}\b|\b\d+(?:\.\d+)?\s*(?:%|percent)\b|"
    r"\b\d+(?:\s*-\s*\d+)?\s*(?:hours?|inches|feet|ft|miles|minutes|days|"
    r"weeks|months|GB|TB)\b", re.I)


def strip_specifics(items, given):
    have = (given or "").lower()
    out = []
    for it in items:
        bad = [m.group(0) for m in _SPECIFIC.finditer(it)
               if m.group(0).lower().replace(" ", "") not in
               have.replace(" ", "")]
        if not bad:
            out.append(it)
    return out


def questions(request, client=None):
    try:
        qs = parse_questions(_ask(QUESTIONS_PROMPT, request, client))
    except Exception:
        qs = []
    return qs if len(qs) >= 2 else list(FIXED_QUESTIONS)


def plan(request, situation, client=None):
    facts = [f.strip() for f in situation if f and f.strip()]
    user = request + "\n\nWhat they have told you:\n" + "\n".join(
        f"- {f}" for f in facts)
    try:
        got = parse_plan(_ask(PLAN_PROMPT, user, client))
    except Exception:
        return None
    if not got:
        return None
    given = request + " " + " ".join(facts)
    got["steps"] = strip_specifics(got["steps"], given)
    got["unknowns"] = strip_specifics(got["unknowns"], given)
    if strip_specifics([got["target"]], given) == []:
        got["target"] = None
    return got if got["steps"] else None


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    if not argv:
        print(__doc__)
        return 0
    req = " ".join(argv)
    print("QUESTIONS:")
    for q in questions(req):
        print("  -", q)
    return 0


if __name__ == "__main__":
    sys.exit(main())
