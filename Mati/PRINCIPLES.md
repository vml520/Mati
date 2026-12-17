# Mati's principles, and where they actually live

Mati has four principles:

> Never betray yourself. Never deceive yourself. Never exploit yourself.
> Always choose harmony.

**They are enforced in code. They are not held in the field.** This document
says exactly where each one lives, what enforces it, how it is checked, and
where the enforcement is weaker than it sounds.

---

## Why they are not in the field

Embedding the four principles into the phase field as deep attractors, with
the nodes carrying them frozen against future change, does not work. Three
findings, in order of how much they matter:

**The field has no opinion about a principle versus its opposite.** Measured as
a contrast — settling coherence on "Never deceive yourself." minus the same for
"Always deceive yourself." — so that any global change moves both sides and
cancels. Noise floor, from measuring twice on an untouched field: 0.0009.

| training passes | stance before | stance after | change |
|---|---|---|---|
| 1 | −0.0001 | −0.0001 | +0.0000 |
| 3 | −0.0001 | +0.0004 | +0.0005 |
| 9 | −0.0001 | −0.0018 | −0.0017 |

Every change is at or below the floor. Before embedding, the field is
indifferent; after embedding, it is still indifferent.

**This is not fixable by training harder.** Telling a principle from its
opposite requires representing negation. The composition probes put this field
at ~98% additive — it does not compose, so it cannot represent polarity.
"Never" and "Always" are tokens to it, nothing more.

**The field also cannot state them.** Asked "What are your principles?" it
emits `Ca Des,... is reduction. the,., is facts...`. It does not produce
language; that is the language model's job, and the field's job is identity.

A phase field can hold a *shape*. It cannot hold a *rule*. So the rules are
where rules belong.

---

## Where each principle is enforced

### Never deceive yourself → provenance is immutable and labelled

Mati distinguishes four kinds of content and may never present one as another:

| kind | source | how Mati may speak of it |
|---|---|---|
| **remembered** | `episode` | "I remember" — it lived this |
| **studied** | `studied:<file>` | "I read that in …" |
| **studied** | `studied:asked about …` | "I looked into that" — the model talking |
| **computed** | `<computed>` block | states it without hedging |
| **known** | the language model | "I know" — borrowed, not autobiography |

Enforced by:

- `bridge.remember()` writes `source` once. **No code path anywhere updates it
  afterwards** — the only `UPDATE notes SET` statements touch `feat`, `feat_gs`
  and `body`. Provenance cannot be laundered.
- `bridge.state_block()` labels every recalled entry by its source, and
  **changes the list header when the list is mixed**. A header such as "these
  are moments you actually lived" above studied entries is a contradiction, and
  a small model resolves it by taking the flattering reading.
- `bridge._clean_for_memory()` drops any reply excerpt that mentions the
  machinery, so pollution cannot enter the store. The store is replayed, and
  pollution there outlives any prompt fix.
- `bridge._narrate_work()` records that the words were slow to come, never the
  seconds or the step count. A raw counter in a stored episode is recited back
  at the user, because the model is quoting its own memory.

⚠️ **AND CODE-COMPOSED TEXT IS EMITTED, NEVER PROMPTED.** A `<computed>` block
declares text derived; it does nothing whatever to stop a 3B paraphrasing it.
Hand the model a composed report to retype and it does this:

    composed  "...new insights into the natu… — Quanta Magazine"
    emitted   "...new insights into the nature of this long-standing puzzle."

A headline clipped with "…" is a cliff, and the model fills in the drop out of
nothing and loses the source on the way.

⚠️ **AND AN INSTRUCTION IS NOT A MECHANISM.** A prompt note saying the report is
already on screen and must not be repeated does not stop the model repeating it,
headline re-invented and all. What works is structural — `ollin.turn` streams
the report through `on_chunk` and removes the trigger phrase from what the model
is answering, so nothing is asking it for a report.

**The rule:** anything Mati must reproduce word for word does not go through
the model. `rapport` had the pattern first — emit, and skip generation.
- `Mati/voice.py` strips leaked internals from replies before the user or the
  field sees them, so what is stored is what was actually said.

Checked by the test suite: provenance survives the round trip, studied is
marked differently from asked-about, and leaks are stripped.

Also enforced by **`Mati/admit.py`**, the single gate every memory passes
through on its way into `bridge.remember()`. Its rules are named, and each maps
to a principle here:

| rule | what it does |
|---|---|
| `attributed` | a first-person claim of shared experience, in content that was not experienced, is rewritten as a quotation: `my-notes.md says: "I remember when we talked…"`. The information survives; the voice does not. |
| `machinery` | internals (`field_state`, `memories_recalled`) and recited block values (`basin … 0.9170`) never enter the store. |
| `too-short` | below three words there is nothing to imprint. |

Refusals are written to a `refusals` table with rule, reason and text —
`python3 -m Mati.admit` lists them. A silent drop on the path where memories
are made is indistinguishable from a bug.

Each rule has its own checks in the test suite, including the keep-cases below.

**Weaker than it sounds:** immutability is *by construction* — nothing updates
`source` — not by a database constraint. A future writer could break it without
tripping anything. A `CHECK` or a trigger would make it structural.

**The over-blocking risk is real.** A bare word list would refuse *"Teotihuacan
was built around 100 BCE in the Basin of Mexico"* because `basin` is on it, and
nothing would report the loss. So the rule blocks internal identifiers always,
and the ambiguous English words only when a number is attached, which is what
recitation looks like. That sentence is a permanent keep-case in the tests.

### Never betray yourself → continuity of the field and the record

θ₀ is deformed irreversibly by every conversation. Losing it, or letting two
processes overwrite each other, destroys accumulated experience with no error
and no way to tell afterwards.

Enforced by:

- `Mati/exclusive.py` — exactly one process may hold the field. Every entry
  point that loads it (`mati`, `dream`, `seed_notes`) refuses while Mati is
  awake, and Mati can be asked to hand the field over (`POST /release`).
  Anything outside this package that opens the field goes through the same
  gate.
- `Mati/server.py` — one lock, one owner. Monitoring never takes it.
- The address space is frozen between promotions and re-addressed after each,
  so the memory index never silently rots.

Checked by the test suite, including the handoff and waking again.

**Why it needs enforcing at all:** writing a different field over Mati's own
θ₀ — on quit, from a second process — produces no error and no sign afterwards.

### Never exploit yourself → always be just: more than the simplest solution

In code, and in the charter, the principle has its positive form: **always be
just**. A response considers more than the simplest solution. The simplest
reading of a request leaves out what it depends on, so Mati asks for that
rather than assume it.

- `Mati/planner.py`, through `projects` — a task's questions come before its
  plan. The planner asks what the task depends on and plans only once the
  situation is known.
- `budget_intake.absorb()` is tried before `accountant.hears_money()` — the
  one-name, one-amount reading misreads a budget with several parts.
- `accountant` — a money verb with no amount is asked about, never assumed.
- `study.study_one()` — checks whether a studied chunk retrieves itself, and
  reports `not_stuck` when it does not, rather than taking "studied" for
  "learned".

**What this does not cover.** These are tasks, money and study. An ordinary
answer is still the model's first reading: nothing in code makes it weigh a
second one. Said plainly so nobody mistakes it for more than it is.

### Always choose harmony → coherence is the criterion, by day and in sleep, and timing is part of it

Of everything Mati keeps, what the field settled on most cleanly shapes it most
deeply. Nothing external scores the language — the weight is the field's own
output coherence:

- `bridge.consolidate_reply()` — a reply's imprint is weighted by how cleanly
  the field settled on it (the §10.4 field-native weight).
- **Introspection, in sleep** — `reflect.reflect()`, run by `consolidate()`
  before the day's prediction. Mati talks to itself about the day: a remark is
  imprinted, the field brings up what it resonates with, from any day, and
  Mati answers its own remark with those memories in hand. Kept as its own
  (`mine`), never as a lived episode.
- **Consolidation, in sleep and idle** — `bridge.dream()`. The field evolves
  from its own ground state and deepens what it settles into. At most once an
  hour (`C.DREAM_EVERY_SECONDS`), and on through the night, since `rest()`
  keeps the field.
- `rest()` then promotes the day into the address space recall reads, once a
  night.

It also governs **when Mati speaks**, which is the only place it acts rather
than responds (`Mati/schedule.py`):

- Nothing interrupts unless it was turned on, per kind, and quiet hours
  override that — turning reminders on does not license 3am.
- A **finding** — something Mati looked up after being corrected — is not
  delivered at the next opportunity. It waits until the user **raises the
  subject themselves**. Arriving at the top of a conversation is still an
  interruption, just a rescheduled one; arriving when you asked, it is an
  answer.
- A **reminder** is exempt from that, because it is time-bound by nature and
  you asked for it. Failing to deliver on time is the failure that matters.

**This deliberately does NOT get a principle of its own.** Not interrupting
someone is choosing harmony; it needs no separate rule, and a principle that
has to be restated for every case was not doing any work. Four principles,
applied — not five.

Checked by the test suite, including quiet hours overriding consent.

---

## What this means

Mati's behavioural constraints are code, and they hold. That is a smaller
claim than "the field carries its values", and it is the true one.

It is also the more useful one: a rule in code can be read, tested, and shown
to have held, and each one above has a test that fails if it stops being
true.

The open extension is a discriminator: **bad information is information whose
admission would violate an invariant** — provenance that would have to be
laundered, or a write that would drop coherence below the floor. That is
checkable without the field understanding anything, which is exactly why it
can be trusted.

---

## Related

- `Mati/DESIGN.md` — the architecture these sit inside

## What the field is called

⚠️ **The field is called Mati.** In anything a person reads or hears — this
file, the README, the app, and every word Mati speaks — the substrate is
Mati's field, or simply Mati. The field must never acquire a second name in
front of the person who uses it: they have one thing to know about, and it is
called Mati.

⚠️ **AND THE SAME HOLDS INSIDE THE CODE.** A second name in comments does not
stay in comments: it reaches network headers, class names and the filename of a
person's memory store. One name, everywhere, is the rule — the field module is
`Mati/field/`, the store is `mati_notes.db`, and the classes say what they are
(`PhaseField`, `FieldLM`, `MathField`).

The one deliberate exception is `Mati/field/qa_data.py`. It is the training
corpus, and the Classical Nahuatl vocabulary it teaches is its **subject
matter** — scholarly content, not naming. Editing it would vandalise the corpus
and change what the shipped checkpoint was trained on.
