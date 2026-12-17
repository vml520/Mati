from __future__ import annotations

import os
import random
import re
import secrets
import threading
import time
import urllib.parse

from . import config as C

SETTING = "media_folders"

SOUND = {".mp3", ".m4a", ".m4b", ".aac", ".wav", ".aif", ".aiff", ".caf",
         ".flac"}
VIDEO = {".mp4", ".m4v", ".mov", ".webm"}
OTHER = {".mkv", ".avi", ".wmv", ".flv", ".mpg", ".mpeg", ".3gp", ".ts",
         ".vob", ".ogv", ".ogg", ".opus", ".wma"}

_TYPES = {".mp4": "video/mp4", ".m4v": "video/mp4", ".mov": "video/quicktime",
          ".webm": "video/webm"}

MAX_FILES = 20000
MAX_DEPTH = 8
TTL = 120

_PACKAGES = {".app", ".photoslibrary", ".photolibrary", ".musiclibrary",
             ".tvlibrary", ".imovielibrary", ".fcpbundle", ".bundle",
             ".framework", ".plugin", ".lrdata", ".aplibrary", ".band",
             ".logicx", ".rtfd", ".pages", ".numbers", ".key"}

_lock = threading.Lock()
_read = {"key": None, "at": 0.0, "items": [], "notes": [], "capped": False}
_id_of = {}
_path_of = {}


def folders():
    s = C._settings()
    if SETTING not in s:
        from . import media_samples
        return ([os.path.realpath(media_samples.folder())]
                if media_samples.ready() else [])
    v = s.get(SETTING)
    if isinstance(v, str):
        v = [v]
    return [str(p) for p in (v or []) if p]


def _label(path):
    name = os.path.basename(os.path.normpath(path)) or path
    return name[:-len(".localized")] if name.endswith(".localized") else name


def _volume(path):
    parts = os.path.normpath(path).split(os.sep)
    if len(parts) > 2 and parts[1] == "Volumes":
        return parts[2]
    return None


def _state(path):
    if os.path.isdir(path):
        try:
            os.listdir(path)
        except PermissionError:
            return "refused", (f"macOS has not let me open {_label(path)}. "
                               f"It can be allowed in System Settings → "
                               f"Privacy & Security → Files and Folders.")
        except OSError as e:
            return "refused", f"{_label(path)} would not open ({e.strerror})."
        return "ok", ""
    vol = _volume(path)
    if vol and not os.path.isdir(os.path.join("/Volumes", vol)):
        return "away", f"{_label(path)} is on “{vol}”, which is not connected."
    return "missing", f"{_label(path)} is not there any more."


def _clean(path):
    p = (path or "").strip().strip("“”\"'").strip()
    p = re.sub(r"[.,;!?]+$", "", p).strip()
    if not p:
        return ""
    return os.path.realpath(os.path.expanduser(p))


def add_folder(path):
    p = _clean(path)
    if not p:
        return False, "Which folder? Give its path, like ~/Movies."
    if p == os.sep:
        return False, ("Not the whole disk — choose the folder your media is "
                       "in, like Movies or Music.")
    if not os.path.isdir(p):
        return False, f"I cannot find a folder at {path.strip()}."
    st, why = _state(p)
    if st != "ok":
        return False, why
    have = folders()
    if p in have:
        return True, f"{_label(p)} is already one of your media folders."
    C.save_settings(**{SETTING: have + [p]})
    _forget_reading()
    return True, f"Added {_label(p)}. {_summary_sentence()}"


def remove_folder(path):
    p = _clean(path)
    have = folders()
    keep = [f for f in have if f != p]
    if len(keep) == len(have):
        named = [f for f in have
                 if _label(f).lower() == (path or "").strip().lower()]
        if len(named) == 1:
            keep = [f for f in have if f != named[0]]
            p = named[0]
        else:
            return False, f"{(path or '').strip()} is not one of your media folders."
    C.save_settings(**{SETTING: keep})
    _forget_reading()
    return True, (f"I will not read {_label(p)} any more. Nothing in it was "
                  f"touched.")


def replace_folder(old, new):
    p = _clean(new)
    if not p:
        return False, "Which folder? Give its path, like ~/Movies."
    if p == os.sep:
        return False, ("Not the whole disk — choose the folder your media is "
                       "in, like Movies or Music.")
    if not os.path.isdir(p):
        return False, f"I cannot find a folder at {new.strip()}."
    st, why = _state(p)
    if st != "ok":
        return False, why
    have = folders()
    was = _clean(old)
    if was not in have:
        return add_folder(new)
    keep = []
    for f in have:
        if f == was:
            f = p
        if f not in keep:
            keep.append(f)
    C.save_settings(**{SETTING: keep})
    _forget_reading()
    return True, f"Now reading {_label(p)} instead. {_summary_sentence()}"


def set_folder(path):
    from . import media_samples
    for f in folders():
        if media_samples.is_samples(f):
            return replace_folder(f, path)
    return add_folder(path)


def samples_offer():
    from . import media_samples
    if SETTING in C._settings() or media_samples.ready():
        return None
    going, error = media_samples.fetching()
    return {"mb": media_samples.total_mb(), "fetching": going,
            "error": error}


def only_samples():
    from . import media_samples
    have = folders()
    return len(have) == 1 and media_samples.is_samples(have[0])


def forget_folders():
    had = folders()
    C.save_settings(**{SETTING: []})
    _forget_reading()
    return bool(had)


def choose_folder(timeout=300):
    import subprocess
    script = ['tell me to activate',
              'POSIX path of (choose folder with prompt '
              '"Choose a folder of films, music or recordings")']
    args = ["osascript"]
    for line in script:
        args += ["-e", line]
    try:
        r = subprocess.run(args, capture_output=True, text=True,
                           timeout=timeout)
    except (OSError, subprocess.TimeoutExpired):
        return None, "the folder chooser did not open"
    if r.returncode != 0:
        if "-128" in (r.stderr or ""):
            return None, "cancelled"
        return None, "the folder chooser did not open"
    return (r.stdout or "").strip() or None, ""


def _forget_reading():
    with _lock:
        _read.update(key=None, at=0.0, items=[], notes=[], capped=False)


def _id_for(real):
    fid = _id_of.get(real)
    if fid is None:
        fid = secrets.token_urlsafe(12)
        _id_of[real] = fid
        _path_of[fid] = real
    return fid


def _title(name):
    stem = os.path.splitext(name)[0]
    stem = re.sub(r"[_.]+", " ", stem)
    return " ".join(stem.split()) or name


def _kind(ext):
    if ext in SOUND:
        return "sound"
    if ext in VIDEO:
        return "video"
    if ext in OTHER:
        return "other"
    return None


def _walk(root, budget):
    items = []
    root_depth = root.rstrip(os.sep).count(os.sep)
    for here, dirs, files in os.walk(root, followlinks=False):
        if here.count(os.sep) - root_depth >= MAX_DEPTH:
            dirs[:] = []
        dirs[:] = sorted(d for d in dirs
                         if not d.startswith(".")
                         and os.path.splitext(d)[1].lower() not in _PACKAGES)
        for name in sorted(files):
            if name.startswith("."):
                continue
            ext = os.path.splitext(name)[1].lower()
            kind = _kind(ext)
            if not kind:
                continue
            full = os.path.join(here, name)
            real = os.path.realpath(full)
            if not real.startswith(root + os.sep) or not os.path.isfile(real):
                continue
            try:
                size = os.path.getsize(real)
            except OSError:
                continue
            rel = os.path.relpath(here, root)
            items.append({"id": _id_for(real), "path": real,
                          "title": _title(name), "file": name,
                          "where": "" if rel == "." else rel,
                          "root": root, "folder": _label(root),
                          "kind": kind, "ext": ext,
                          "mb": round(size / 1e6, 1)})
            if len(items) >= budget:
                return items, True
    return items, False


def reading(refresh=False):
    roots = folders()
    key = tuple(roots)
    with _lock:
        if (not refresh and _read["key"] == key
                and time.time() - _read["at"] < TTL):
            return dict(_read)
    items, notes, capped = [], [], False
    seen = set()
    for root in roots:
        st, why = _state(root)
        real_root = os.path.realpath(root)
        if st != "ok":
            notes.append({"folder": root, "root": real_root,
                          "label": _label(root), "state": st, "why": why})
            continue
        got, cut = _walk(real_root, MAX_FILES - len(items))
        got = [it for it in got if it["path"] not in seen]
        seen.update(it["path"] for it in got)
        items += got
        notes.append({"folder": root, "root": real_root,
                      "label": _label(root), "state": "ok", "why": ""})
        if cut:
            capped = True
            break
    with _lock:
        _read.update(key=key, at=time.time(), items=items, notes=notes,
                     capped=capped)
        return dict(_read)


def summary():
    from . import media_samples
    r = reading()
    out = []
    by_folder = {}
    for it in r["items"]:
        by_folder.setdefault(it["root"], {"sound": 0, "video": 0,
                                          "other": 0})[it["kind"]] += 1
    for n in r["notes"]:
        row = {"path": n["folder"], "label": n["label"], "state": n["state"],
               "why": n["why"], "samples": media_samples.is_samples(n["folder"])}
        if n["state"] == "ok":
            row.update(by_folder.get(n["root"],
                                     {"sound": 0, "video": 0, "other": 0}))
        out.append(row)
    return {"folders": out, "capped": r["capped"], "offer": samples_offer()}


def _plural(n, one, many):
    return f"{n} {one if n == 1 else many}"


def _summary_sentence():
    s = summary()
    if not s["folders"]:
        return "No media folder is chosen yet."
    parts, away = [], []
    for f in s["folders"]:
        if f["state"] != "ok":
            away.append(f["why"])
            continue
        bits = []
        if f["sound"]:
            bits.append(_plural(f["sound"], "sound file", "sound files"))
        if f["video"]:
            bits.append(_plural(f["video"], "video", "videos"))
        if f["other"]:
            bits.append(f"{f['other']} I cannot play here")
        parts.append(f"{f['label']}: " + (", ".join(bits) if bits
                                           else "nothing I can play"))
    said = "; ".join(parts) + "." if parts else ""
    if s["capped"]:
        said += f" I stopped reading at {MAX_FILES} files."
    if away:
        said += " " + " ".join(away)
    return said.strip()


def describe():
    if not folders():
        return ("No media folder is chosen yet. Add one in Settings → Media "
                "folders, or say “add ~/Movies to my media folders”.")
    r = reading(refresh=True)
    said = _summary_sentence()
    sample = [it["title"] for it in r["items"]
              if it["kind"] in ("sound", "video")][:5]
    if sample:
        said += " For example: " + "; ".join(sample) + "."
    if only_samples():
        said += (" These are the samples; choose a folder of your own in "
                 "Settings → Media folders.")
    return said


def listing(q=None, limit=300):
    items = reading()["items"]
    if q:
        scored = [(s, it) for it in items for s in [_score(q, it)] if s > 0]
        scored.sort(key=lambda x: (-x[0], x[1]["title"].lower()))
        items = [it for _, it in scored]
    return [{"id": it["id"], "title": it["title"], "where": it["where"],
             "folder": it["folder"], "kind": it["kind"], "mb": it["mb"]}
            for it in items[:limit]]


_FILLER = {"a", "an", "the", "of", "my", "me", "some", "please", "and", "to",
           "in", "on", "by", "for", "from", "with", "song", "songs", "track",
           "tracks", "music", "video", "videos", "movie", "movies", "film",
           "films", "file", "files", "folder", "folders", "media", "own",
           "one", "something", "anything", "album", "recording", "recordings"}


def _words(text):
    return [w for w in re.findall(r"[\w']+", (text or "").lower())
            if w not in _FILLER and len(w) > 1]


def _score(want, it):
    w = set(_words(want))
    if not w:
        return 0
    title = set(_words(it["title"]))
    where = set(_words(it["where"] + " " + it["folder"]))
    hit_t, hit_w = w & title, (w - title) & where
    if not (hit_t or hit_w):
        return 0
    return (2 * len(hit_t) + len(hit_w)) / (2 * len(w))


def find(want, kind=None, strict=False):
    best, best_s = None, 0.0
    w = set(_words(want))
    for it in reading()["items"]:
        if kind and it["kind"] != kind and it["kind"] != "other":
            continue
        if strict and not (w and w <= set(_words(it["title"]))):
            continue
        s = _score(want, it)
        if s > best_s:
            best, best_s = it, s
    return best


def any_of(kind):
    pool = [it for it in reading()["items"] if it["kind"] == kind]
    return random.choice(pool) if pool else None


def _inside(real):
    for root in folders():
        r = os.path.realpath(root)
        if real.startswith(r + os.sep):
            return True
    return False


def allows(path):
    real = os.path.realpath(path or "")
    ext = os.path.splitext(real)[1].lower()
    return (ext in SOUND or ext in VIDEO) and _inside(real) \
        and os.path.isfile(real)


def path_for(fid):
    real = _path_of.get(fid or "")
    if not real:
        return None
    ext = os.path.splitext(real)[1].lower()
    if ext not in VIDEO or not allows(real):
        return None
    return real


def content_type(path):
    return _TYPES.get(os.path.splitext(path)[1].lower(),
                      "application/octet-stream")


def file_url(path):
    return "file://" + urllib.parse.quote(path)


def play(it, db_path=None, note=""):
    from . import radio, dj
    if it["kind"] == "other":
        return (f"I found {it['title']} in {it['folder']}, but it is "
                f"{it['ext'][1:].upper()}, which I cannot play here. An app "
                f"like IINA or VLC can.")
    if it["kind"] == "video":
        radio.stop()
        try:
            dj.remember_play(kind="video", name=it["title"], db_path=db_path)
        except Exception:
            pass
        return {"say": f"{it['title']}, from {it['folder']}.{note}",
                "play_video": {"url": f"/media/file/{it['id']}",
                               "title": it["title"], "licence": None,
                               "from": it["folder"],
                               "megabytes": round(it["mb"])}}
    ok, msg = radio.play({"name": it["title"], "url": file_url(it["path"]),
                          "kind": "music"})
    if not ok:
        return f"{it['title']} would not play — {msg}."
    try:
        dj.remember_play(kind="file", name=it["title"],
                         detail=file_url(it["path"]), db_path=db_path)
    except Exception:
        pass
    return f"{it['title']}, from {it['folder']}.{note}"


def play_id(fid, db_path=None):
    for it in reading()["items"]:
        if it["id"] == fid:
            return play(it, db_path=db_path)
    return "That file is not in your media folders any more."
