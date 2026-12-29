"""
Mati out loud. Off by default, and never in the way.

    python3 -m Mati.speech --voices        # what this Mac has
    python3 -m Mati.speech "hello"         # try one

⚠️ `/usr/bin/say` IS THE WHOLE DEPENDENCY. Built into macOS, 177 voices on
this machine, no key, no account, no network — which is the only kind of
service this project will take.

⚠️ OFF UNTIL ASKED FOR, like everything here that can interrupt. The setting
is `voice_on`, written by the app's own settings sheet. A machine that starts
talking because software was installed is the failure this default exists to
prevent.
"""

from __future__ import annotations

import argparse
import itertools
import os
import re
import subprocess
import sys
import threading
import time

_SAY = "/usr/bin/say"
_AFPLAY = "/usr/bin/afplay"
_proc = None

# ── ducking the radio ───────────────────────────────────────────────────────
# ⚠️ WITHOUT THIS THE FEATURE IS UNUSABLE AND NOT MERELY RUDE. The radio plays
# through the same speaker, and `say` has no mixing of its own — a station at
# full volume does not make Mati quieter, it makes Mati inaudible. A voice
# you cannot hear over the music is the same as no voice.

DUCK_TO = 0.22          # fraction of the station's own level, not an absolute
_duck_lock = threading.Lock()
_ducked = None          # (was, set_to) while ducked, else None
_gen = 0                # ⚠️ see `_unduck` — a stale watcher must not restore


def available():
    """Is there a voice on this machine at all?"""
    import os
    return os.path.exists(_SAY)


# ⚠️ BUBBLES BY DEFAULT (the user) — when this Mac has it. macOS ships a
# different set of voices per install, so a default that is not installed
# falls back to the system's own voice rather than to silence.
DEFAULT_VOICE = "Bubbles"

_TABLE = {"at": 0.0, "rows": []}


def _voice_table():
    """[(name, language, demo sentence)] from `say -v ?`, kept for a minute —
    the list changes only when someone installs a voice."""
    import time
    if _TABLE["rows"] and time.time() - _TABLE["at"] < 60:
        return _TABLE["rows"]
    if not available():
        return []
    try:
        out = subprocess.run([_SAY, "-v", "?"], capture_output=True,
                             text=True, timeout=10).stdout
    except Exception:
        return []
    rows = []
    for line in out.splitlines():
        m = re.match(r"(\S+(?: \S+)?)\s+([a-z]{2})_\S*\s*#\s*(.*)$", line)
        if m:
            rows.append((m.group(1), m.group(2), m.group(3).strip()))
    _TABLE.update(at=time.time(), rows=rows)
    return rows


def voices(lang="en"):
    """The installed voices, names only."""
    return [n for n, lg, _d in _voice_table() if not lang or lg == lang]


def _mac_fallback():
    return DEFAULT_VOICE if DEFAULT_VOICE in voices(lang=None) else None


def default_voice():
    # ⚠️ A NATURAL VOICE IS NEVER THE DEFAULT UNTIL IT IS ON THIS MAC. They
    # are a download (about 75 MB), made only when the person picks one in
    # Settings; until then Mati speaks with the Mac's own voices.
    from . import natural_voice as NV
    return NV.DEFAULT_ID if NV.ready() else _mac_fallback()


def voice_name():
    """The voice Mati speaks with: the person's choice, else the natural
    default once it is on this Mac, else Bubbles if this Mac has it, else
    None — which is the system's own voice."""
    try:
        from . import config as C
        chosen = C._settings().get("voice_name")
    except Exception:
        chosen = None
    return chosen or default_voice()


def _engine():
    voice = voice_name()
    from . import natural_voice as NV
    if not (voice and str(voice).startswith(NV.PREFIX)):
        return "say", voice
    path = NV.voice_file(voice)
    if path:
        return "natural", path
    if NV.ready():
        path = NV.voice_file(NV.DEFAULT_ID)
        if path:
            return "natural", path
    NV.install_async(explicit=False)
    return "say", _mac_fallback()


def _rate():
    try:
        from . import config as C
        return C._settings().get("voice_rate")
    except Exception:
        return None


def sample(name):
    """Say this voice's own demo sentence, now. True if it started.

    ⚠️ ON REQUEST ONLY — the person picked the voice in the selector — so it
    plays whether or not replies are spoken; hearing a voice is how it is
    chosen. ⚠️ ONLY AN INSTALLED VOICE, by exact name: the name goes to `say`
    as an argument and nothing else is accepted.
    """
    global _proc
    from . import natural_voice as NV
    if str(name).startswith(NV.PREFIX):
        path = NV.voice_file(name)
        if not path:
            NV.install_async()
            return False
        who = NV.display_name(name) or "this voice"
        line = (f"Hello! This is {who}, the voice you added."
                if str(name).startswith(NV.MINE)
                else f"Hello! I'm {who}. This is how I sound.")
        drain()
        return _queue_put([(line, None, path)])
    row = next((r for r in _voice_table() if r[0] == name), None)
    if row is None:
        return False
    demo = row[2] or f"Hello! My name is {name}."
    try:
        stop()
        gen = _duck()
        _proc = subprocess.Popen([_SAY, "-v", name, "--", demo],
                                 stdout=subprocess.DEVNULL,
                                 stderr=subprocess.DEVNULL)
        threading.Thread(target=_watch, args=(_proc, gen), daemon=True).start()
        return True
    except Exception:
        return False


def _duck():
    """Turn the radio down. Returns True if it did.

    ⚠️ NEVER DUCKS TWICE. A second reply arriving while the first is still
    being spoken would read the ALREADY-DUCKED level as the station's own and
    take another 22% of it — 0.8 → 0.18 → 0.04 — then "restore" to 0.18. Two
    interruptions and the radio is off for good, with nothing to restore from.
    `_ducked` holds the ORIGINAL level until it is given back.
    """
    global _ducked, _gen
    with _duck_lock:
        _gen += 1
        if _ducked is not None:
            return _gen                  # already down; leave the original be
        try:
            from . import radio
            if radio.playing() is None:
                return _gen
            was = radio.volume()
            if was is None or was <= 0.0:
                return _gen
            lvl = radio.volume(was * DUCK_TO)
            if lvl is not None:
                _ducked = (was, lvl)
        except Exception:
            pass
        return _gen


def _unduck(gen=None):
    """Give the radio back its volume.

    ⚠️ A STALE WATCHER MUST NOT RESTORE. When a second reply interrupts the
    first, the first's watcher wakes up and calls this — by which time the new
    speech is under way and the radio should still be down. `gen` is the duck
    this caller is responsible for; anything older is ignored. The level check
    below cannot catch this on its own, because both ducks set the same value.

    ⚠️ ONLY IF IT IS STILL WHERE WE PUT IT. If the person reached for the
    volume while Mati was talking, that is their decision and restoring would
    silently undo it. A duck that can overwrite a deliberate setting is worse
    than one that occasionally leaves the radio quiet — they can turn it up.
    """
    global _ducked
    with _duck_lock:
        if _ducked is None or (gen is not None and gen != _gen):
            return False
        was, set_to = _ducked
        _ducked = None
        try:
            from . import radio
            now = radio.volume()
            if now is None:
                return False
            if abs(now - set_to) > 0.02:
                return False             # they changed it — theirs now
            radio.volume(was)
            return True
        except Exception:
            return False


def _watch(proc, gen):
    """Wait out the speech, then restore. ⚠️ Daemon: never holds a shutdown.

    ⚠️ AND IT HAS A TIMEOUT. `say` on a stuck audio device can hang, and a
    duck with no path back would leave the radio at a fifth of its volume with
    no visible cause. Ten minutes is far past the 220-word ceiling.
    """
    try:
        proc.wait(timeout=600)
    except Exception:
        try:
            proc.terminate()
        except Exception:
            pass
    _unduck(gen)


def stop():
    """Silence whatever is being said. Returns True if something was.

    ⚠️ RESTORES THE RADIO ON THE WAY OUT. `terminate` makes the watcher's
    `wait` return, so it would unduck anyway — but `stop()` is also what the
    app's "be quiet" calls, and leaving the music low until a thread notices
    reads as a bug.
    """
    global _proc
    spoke = False
    if _proc is not None and _proc.poll() is None:
        try:
            _proc.terminate()
        except Exception:
            pass
        spoke = True
    _proc = None
    _unduck()
    return spoke


def speaking():
    return _proc is not None and _proc.poll() is None


def _speakable(text):
    """What is worth saying aloud out of a reply.

    ⚠️ A REPLY IS WRITTEN TO BE READ, and some of it does not survive being
    spoken. The money confirmation and the budget readback are tables of
    figures; a bulleted list read aloud is a wall. This keeps the prose and
    drops the scaffolding rather than narrating punctuation.
    """
    out = []
    fenced = False
    for line in (text or "").splitlines():
        s = line.strip()
        # ⚠️ A FENCE IS A BLOCK, NOT A LINE. Skipping the ``` lines alone
        # would leave the code between them to be read out character by
        # character.
        if s.startswith("```"):
            fenced = not fenced
            continue
        if fenced or not s:
            continue
        # Table and list scaffolding — spoken, these are noise.
        if s.startswith(("|", "---", "===")):
            continue
        s = re.sub(r"^[-*•]\s+", "", s)
        s = re.sub(r"^>\s?", "", s)
        s = re.sub(r"\[([^\]\n]+)\]\([^)\s]+\)", r"\1", s)
        s = s.replace("**", "").replace("__", "").replace("`", "")
        s = re.sub(r"(?<![\w*])\*(?=\S)([^*\n]*\S)\*(?![\w*])", r"\1", s)
        s = re.sub(r"\s{2,}", " ", s)
        out.append(s)
    return " ".join(out).strip()


_NUMBERS = ("zero one two three four five six seven eight nine ten eleven "
            "twelve thirteen fourteen fifteen sixteen seventeen eighteen "
            "nineteen twenty").split()


def count_words(n):
    return _NUMBERS[n] if 0 <= n < len(_NUMBERS) else str(n)


def listed(parts):
    parts = [p for p in parts if p]
    if len(parts) < 2:
        return "".join(parts)
    return ", ".join(parts[:-1]) + " and " + parts[-1]


_FENCE = re.compile(r"[ \t]{0,3}(```|~~~)")
_LIST = re.compile(r"[ \t]*(?:[-*•+]|\d{1,3}[.)])[ \t]")
_HEADING = re.compile(r"[ \t]{0,3}#{1,6}(?:[ \t]|$)")
_RULE = re.compile(r"[ \t]{0,3}([-*_=])(?:[ \t]*\1){2,}[ \t]*$")
_BOLD_LINE = re.compile(r"[ \t]*\*\*[^*\n]+\*\*[ \t]*:?[ \t]*$")
_TABLE_SEP = re.compile(r"[ \t]*\|?(?:[ \t]*:?-{2,}:?[ \t]*\|?)+[ \t]*$")


_SENT_END = re.compile(r"[.!?…][\"'”’)\]]*[ \t]+(?=\S)")
_LEAD_IN = re.compile(r":[*_]*\s*$")
_DOC_KINDS = ("list", "table", "fence", "heading")


class Shape:

    def __init__(self):
        self._line = ""
        self._kind = None
        self._full = ""
        self._fenced = False
        self.spoke = False
        self.items = self.code = self.heads = 0
        self._table_lines = self._table_seps = 0
        self._list_base = None
        self._tail = ""
        self._lead = ""

    def _decide(self, line, ended):
        s = line.lstrip(" \t")
        if self._fenced:
            if _FENCE.match(line):
                return "fence"
            if not ended and s and len(s) < 3 and (
                    "```".startswith(s) or "~~~".startswith(s)):
                return None
            return "code"
        if not s:
            return "blank" if ended else None
        c = s[0]
        if c.isalpha() or c in "\"'“‘([¿¡":
            return "prose"
        if _FENCE.match(line):
            return "fence"
        if c == "|":
            return "table"
        if c == "#":
            if _HEADING.match(line):
                return "heading"
            return "prose" if (ended or len(s) > 1) else None
        if s.startswith("**") and not ended:
            return None
        if s.startswith("**"):
            return "heading" if _BOLD_LINE.match(line) else "prose"
        if c in "-*_=":
            if _RULE.match(line):
                return "rule" if ended else None
            if _LIST.match(line):
                return "list"
            if not ended and len(s) < 3:
                return None
            return "prose"
        if c in "•+":
            if _LIST.match(line):
                return "list"
            return "prose" if (ended or len(s) > 1) else None
        if c.isdigit():
            if _LIST.match(line):
                return "list"
            if not ended and re.fullmatch(r"\d{1,3}[.)]?", s):
                return None
            return "prose"
        if c in "`~":
            if not ended and len(s) < 3:
                return None
            return "prose"
        return "prose"

    def _count(self, kind, line):
        if kind == "fence":
            if not self._fenced:
                self.code += 1
            self._fenced = not self._fenced
        elif kind == "list":
            ind = len(line) - len(line.lstrip(" \t"))
            if self._list_base is None or ind < self._list_base:
                self._list_base = ind
            if ind < self._list_base + 2:
                self.items += 1
        elif kind == "table":
            self._table_lines += 1
            if _TABLE_SEP.match(line):
                self._table_seps += 1
        elif kind == "heading":
            self.heads += 1

    def _settle_lead(self, kind, out):
        if not self._lead or kind in ("blank", "rule", None):
            return
        if kind not in _DOC_KINDS:
            out.append(self._lead)
        self._lead = ""

    def _say_sentences(self, out):
        last = None
        for last in _SENT_END.finditer(self._tail):
            pass
        if last is not None:
            out.append(self._tail[:last.end()])
            self._tail = self._tail[last.end():]

    @property
    def documents(self):
        return bool(self.items or self._table_lines or self.code or self.heads)

    def feed(self, text):
        out = []
        for piece in re.split(r"(\n)", text or ""):
            if piece == "\n":
                self._end_line(out)
            elif not piece:
                continue
            elif self._kind is None:
                self._line += piece
                kind = self._decide(self._line, ended=False)
                if kind is None:
                    continue
                self._kind = kind
                self._settle_lead(kind, out)
                if kind == "prose":
                    self._tail = self._line
                    self._say_sentences(out)
                else:
                    self._full = self._line
                self._line = ""
            elif self._kind == "prose":
                self._tail += piece
                self._say_sentences(out)
            else:
                self._full += piece
        said = "".join(out)
        if re.search(r"\w", said):
            self.spoke = True
        return said

    def _end_line(self, out):
        kind, line = self._kind, self._full
        if kind is None:
            line = self._line
            kind = self._decide(line, ended=True)
            self._settle_lead(kind, out)
            if kind == "prose":
                self._tail = line
        if kind == "prose":
            if _LEAD_IN.search(self._tail):
                self._lead = self._tail + "\n"
            else:
                out.append(self._tail + "\n")
            self._tail = ""
        elif kind not in ("blank", None):
            self._count(kind, line)
        if kind not in ("list", "blank", None):
            self._list_base = None
        self._line, self._full, self._kind = "", "", None

    def flush(self):
        out = []
        if self._kind is not None or self._line:
            self._end_line(out)
        if self._lead:
            out.append(self._lead)
            self._lead = ""
        said = "".join(out)
        if re.search(r"\w", said):
            self.spoke = True
        return said

    def note(self):
        if self.spoke or not self.documents:
            return ""
        bits = []
        if self.items:
            bits.append(f"a list of {count_words(self.items)}")
        rows = self._table_lines - 2 * self._table_seps \
            if self._table_seps else self._table_lines
        if rows > 0:
            bits.append(f"a table with {count_words(rows)} "
                        f"row{'' if rows == 1 else 's'}")
        if self.code:
            bits.append("some code")
        if not bits:
            return "It is on the screen."
        return f"There's {listed(bits)} on the screen."


def spoken(text):
    part = Shape()
    said = _speakable(part.feed(text) + part.flush())
    return said or part.note()


def wanted():
    try:
        from . import config as C
        return bool(C._settings().get("voice_on")) and available()
    except Exception:
        return False


class Reply:

    def __init__(self, stopped=None):
        self._notes = {}
        self._model = None
        # Has this turn been typed over? Nothing more of it is said, then.
        self._stopped = stopped or (lambda: False)

    def record(self, text, note):
        if text and note:
            self._notes[" ".join(text.split())] = note

    def wrap(self, show):
        def shown(piece):
            if show is not None:
                show(piece)
            self.hear(piece)
        return shown

    def hear(self, piece):
        try:
            if not piece:
                return
            note = self._notes.pop(" ".join(piece.split()), None)
            if note is not None:
                return self._speak(note)
            if self._model is not None:
                return self._speak(self._model.feed(piece))
            self._speak(spoken(piece))
        except Exception:
            pass

    def begin_model(self):
        self._model = Shape()

    def end_model(self):
        part, self._model = self._model, None
        if part is None:
            return
        try:
            self._speak(part.flush())
            self._speak(part.note())
        except Exception:
            pass

    def _speak(self, said):
        if said and re.search(r"\w", said) and not self._stopped():
            enqueue(said)


_queue = []
_queue_lock = threading.Lock()
_pump_thread = None
_pumping = False
_pending = None
_current = None
_epoch = 0
_show_lock = threading.Lock()
_tags = itertools.count()


def _sentences(text):
    parts = [p for p in re.split(r"(?<=[.!?…])\s+", text) if p.strip()]
    if not parts:
        return [text]
    return [parts[0]] + _joined(parts[1:])


def _joined(parts):
    out, buf = [], ""
    for p in parts:
        buf = f"{buf} {p}".strip()
        if len(buf.split()) >= 6:
            out.append(buf)
            buf = ""
    if buf:
        if out and len(buf.split()) < 3:
            out[-1] += " " + buf
        else:
            out.append(buf)
    return out


def _say_cmd(voice, said):
    # ⚠️ RATE IS A SETTING because 175 wpm is a default, not a law.
    # Someone reading along wants it faster; someone listening while
    # doing something else wants it slower.
    rate = _rate()
    cmd = [_SAY] + (["-v", str(voice)] if voice else [])
    if rate:
        cmd += ["-r", str(int(rate))]
    # ⚠️ "--" BEFORE THE TEXT. Without it a sentence starting "-f…"
    # is read as `say -f`, which reads a FILE aloud — measured.
    return cmd + ["--", said]


def _prepare(said, on_start, path=None):
    item = {"said": said, "on_start": on_start, "proc": None, "wav": None,
            "voice": None}
    kind, voice = ("natural", path) if path else ("say", None)
    if not path:
        try:
            kind, voice = _engine()
        except Exception:
            kind, voice = "say", None
    if kind == "natural":
        try:
            from . import natural_voice as NV
            item["proc"], item["wav"] = NV.start(said, voice, next(_tags), _rate())
            return item
        except Exception:
            voice = _mac_fallback()
    item["voice"] = voice
    return item


def _sound(item):
    cmd = None
    if item["proc"] is not None:
        from . import natural_voice as NV
        if NV.finish(item["proc"], item["wav"]):
            cmd = [_AFPLAY, item["wav"]]
        else:
            cmd = _say_cmd(_mac_fallback(), item["said"])
    else:
        cmd = _say_cmd(item["voice"], item["said"])
    try:
        return subprocess.Popen(cmd, stdout=subprocess.DEVNULL,
                                stderr=subprocess.DEVNULL)
    except Exception:
        return None


def _show(item):
    # ⚠️ THE TEXT APPEARS WHEN THE VOICE REACHES IT, not when the
    # model produced it. `say` reads at about 175 words a minute and
    # the stream arrives as fast as the model writes, so a screen fed
    # straight from the stream runs ahead and the two drift apart
    # over a reply. Changing the RATE only changes how fast they
    # drift; pacing the display to the speech is what keeps them
    # together.
    with _show_lock:
        if item.get("shown"):
            return
        item["shown"] = True
    cb = item.get("on_start")
    if cb is not None:
        try:
            cb()
        except Exception:
            pass


def _unlink(path):
    if path:
        try:
            os.remove(path)
        except OSError:
            pass


def _discard(item, show=True):
    p = item.get("proc")
    if p is not None and p.poll() is None:
        try:
            p.kill()
            p.wait(timeout=5)
        except Exception:
            pass
    _unlink(item.get("wav"))
    if show:
        _show(item)


def _queue_put(items):
    global _pump_thread, _pumping
    with _queue_lock:
        _queue.extend(items)
        if _pumping:
            return True
        _pumping = True
        _pump_thread = threading.Thread(target=_pump, daemon=True)
        _pump_thread.start()
    return True


def enqueue(text, on_start=None):
    """Speak this after whatever is already speaking. True if queued.

    ⚠️ `say()` INTERRUPTS, WHICH IS RIGHT FOR A WHOLE REPLY AND WRONG FOR A
    SENTENCE. Speaking a streamed reply means several calls in a row, and with
    `say()` each one would cut off the one before — the person would hear the
    first words of every sentence and the whole of none.

    ⚠️ AND THE DUCK SPANS THE WHOLE REPLY, not each sentence. Ducking and
    restoring per sentence would pump the radio volume up and down through an
    answer, which is worse than not ducking at all.
    """
    try:
        from . import config as C
        if not C._settings().get("voice_on") or not available():
            return False
        said = _speakable(text)
        if not said:
            return False
        return _queue_put([(said, on_start, None)])
    except Exception:
        return False


def _take(as_pending=False):
    global _pending, _current
    with _queue_lock:
        if not _queue:
            return None
        head = _queue[0]
        epoch = _epoch
    item = _prepare(*head)
    item["epoch"] = epoch
    with _queue_lock:
        if epoch == _epoch and _queue and _queue[0] is head:
            _queue.pop(0)
            if as_pending:
                _pending = item
                return True
            _current = item
            return item
    _discard(item, show=False)
    return False


def _pump():
    """Speak the queue in order, ducking once for the whole run."""
    global _proc, _pending, _pumping, _current
    gen = _duck()
    clean = False
    mine = None
    try:
        while True:
            with _queue_lock:
                item, _pending = _pending, None
                if item is not None:
                    _current = item
                elif not _queue:
                    _pumping = False
                    clean = True
                    return
            if item is None:
                item = _take()
                if not item:
                    continue
            p = _sound(item)
            with _queue_lock:
                void = item.get("epoch", _epoch) != _epoch
                if not void:
                    _proc = mine = p
            if void:
                if p is not None:
                    try:
                        p.terminate()
                    except Exception:
                        pass
                _discard(item)
                with _queue_lock:
                    _current = None
                continue
            _show(item)
            deadline = time.monotonic() + 600
            while p is not None:
                with _queue_lock:
                    want_next = _pending is None and bool(_queue)
                if want_next:
                    _take(as_pending=True)
                try:
                    p.wait(timeout=0.1)
                    break
                except subprocess.TimeoutExpired:
                    if time.monotonic() > deadline:
                        try:
                            p.terminate()
                        except Exception:
                            pass
                        break
                except Exception:
                    break
            _unlink(item.get("wav"))
            with _queue_lock:
                _current = None
    finally:
        with _queue_lock:
            if not clean:
                _pumping = False
            left, _pending = (_pending, None) if not clean else (None, _pending)
            _current = None
        if left is not None:
            _discard(left)
        if _proc is mine:
            _proc = None
        _unduck(gen)


def drain():
    """Drop anything queued and silence what is speaking. Returns True if
    anything was, between two sentences included."""
    global _pending, _epoch
    # ⚠️ A DRAINED SENTENCE MUST STILL BE SHOWN. Its `on_start` is what puts
    # it on screen, so dropping it silently would lose text the person never
    # saw — turning the voice off would delete the rest of the answer.
    with _queue_lock:
        cur = _current
        pending = list(_queue)
        _queue.clear()
        left, _pending = _pending, None
        _epoch += 1
    if cur is not None:
        _show(cur)
    if left is not None:
        _discard(left)
    for _said, on_start, _path in pending:
        _show({"on_start": on_start})
    waiting = cur is not None or left is not None or bool(pending)
    return stop() or waiting


def say(text, db_path=None):
    """Speak it, if the person asked for that. Returns True if it started.

    ⚠️ NEVER BLOCKS AND NEVER RAISES. This runs on the turn path: a voice that
    can delay a reply, or break one, is worse than no voice. Detached, and
    every failure is silent-by-design rather than silent-by-accident — the
    caller gets False.

    ⚠️ AND IT INTERRUPTS ITSELF. A new reply stops the old one mid-sentence;
    two answers talking over each other is worse than missing the first.
    """
    global _proc
    try:
        from . import config as C
        st = C._settings()
        if not st.get("voice_on") or not available():
            return False
        said = spoken(text)
        if not said:
            return False
        kind, voice = _engine()
        if kind == "natural":
            drain()
            return _queue_put([(s, None, voice) for s in _sentences(said)])
        stop()
        cmd = [_SAY]
        if voice:
            cmd += ["-v", str(voice)]
        gen = _duck()                  # before the first syllable, not after
        _proc = subprocess.Popen(cmd + ["--", said],
                                 stdout=subprocess.DEVNULL,
                                 stderr=subprocess.DEVNULL)
        threading.Thread(target=_watch, args=(_proc, gen),
                         daemon=True).start()
        return True
    except Exception:
        _unduck()                      # ⚠️ never leave the radio down on error
        return False


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("text", nargs="*")
    ap.add_argument("--voices", action="store_true")
    a = ap.parse_args(argv)
    if a.voices:
        from . import natural_voice as NV
        print(f"  natural voices — {NV.state()}: {NV.describe()}")
        for v in NV.voices():
            print(f"    {v['id']}  ({v['kind']})")
        got = voices()
        print(f"  {len(got)} English voices on this Mac")
        for v in got:
            print(f"    {v}")
        return 0
    if not a.text:
        print("  nothing to say")
        return 1
    from . import config as C
    was = C._settings().get("voice_on")
    C.save_settings(voice_on=True)          # a try is an explicit request
    ok = say(" ".join(a.text))
    if was is not None:
        C.save_settings(voice_on=was)
    print("  spoke" if ok else "  silent — no voice, or it failed")
    while ok and (_pumping or speaking()):
        time.sleep(0.1)
    return 0


if __name__ == "__main__":
    sys.exit(main())
