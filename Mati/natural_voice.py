from __future__ import annotations

import argparse
import hashlib
import json
import os
import platform
import re
import struct
import subprocess
import sys
import tarfile
import threading
import time

PREFIX = "natural:"
MINE = PREFIX + "mine:"
DEFAULT_NAME = "Ximena"
DEFAULT_ID = PREFIX + DEFAULT_NAME

VERSION = "0.8.1"
_RELEASES = "https://github.com/gradium-ai/xn-ptts/releases/download/v" + VERSION + "/"
_ARCHIVE = {
    "x86_64": ("ptts-0.8.1-x86_64-apple-darwin", 8856987,
               "2a7fee997a4745a6d711dcd0979480ae3023a4cd6baf17a9d77adae522a3c192"),
    "arm64": ("ptts-0.8.1-aarch64-apple-darwin", 8583072,
              "7cfd86abbbc3cdf18499a087fe35d088b03a29ef84bd3fc8849732ec19d38bb9"),
}
_HUB = "https://huggingface.co/{repo}/resolve/{rev}/{path}"
_MODEL_REPO = "gradium/phonon-31m-en"
_MODEL_REV = "92741c5b07d085ff840e26fea8ce43110b87852f"
_MODEL_FILES = (
    ("config.json", 4634,
     "b5d0f88353638370d94035b7d73d7d6577c0554d78f8d7ecfd40490aae39ae85"),
    ("tokenizer.json", 277967,
     "691a00068fa7b989f2f3e5ae5daa2d1a5bb319f2d5360deafcfb19a8bb6e7936"),
    ("model.q8.gguf", 64512352,
     "a7d9aad2cd6dc66473f24a08bc6d2939030ef4d751ef82349361fbef3272dbae"),
    ("default-voice.safetensors", 256136,
     "dc537478eaadc1a5257fcda2e3501ab81e14c111a5d95a5838f350db2afd0f1a"),
)
_VOICE_REPO = "gradium/phonon-voices"
_VOICE_REV = "da6c9ec0d47be8df5c87c730a3aa97187f3229c3"
BUILT_IN = (
    ("Ximena", "voices/VDwnGxAo68C8U8vC.safetensors", 256136,
     "ccb1b88e3899db1cb7ba71007d08ed56dd743882214f0495b67feab89850ffe0"),
    ("Leonel", "voices/BkuASiOJRrJEB5qA.safetensors", 256136,
     "d32ad93e71b8c726a8f1aac62f276db82346fc1a74a02cfc18ce2b867cf20a07"),
)
DOWNLOAD_MB = 75

THREADS = 2

_PACE = ((150, 0.4), (175, 0.15), (210, 0.0), (250, -0.3))

MAX_VOICE_BYTES = 8 * 1024 * 1024
_SYNTH_TIMEOUT = 60

_lock = threading.Lock()
_fetch = {"thread": None, "error": None, "auto_tried": False, "done": 0, "total": 0}
_support = {}


def _dir(*parts):
    from . import config as C
    return os.path.join(C.CACHE_DIR, "voice", *parts)


def _sysctl(key):
    try:
        return subprocess.run(["/usr/sbin/sysctl", "-n", key], capture_output=True,
                              text=True, timeout=5).stdout.strip()
    except Exception:
        return ""


def _arch():
    if _sysctl("hw.optional.arm64") == "1":
        return "arm64"
    m = platform.machine()
    return m if m in _ARCHIVE else None


def supported():
    if "ok" in _support:
        return _support["ok"], _support["why"]
    ok, why = True, ""
    if sys.platform != "darwin":
        ok, why = False, "they run only on a Mac"
    else:
        try:
            major = int((platform.mac_ver()[0] or "0").split(".")[0])
        except ValueError:
            major = 0
        arch = _arch()
        if major < 15:
            ok, why = False, "they need macOS 15 or later"
        elif arch is None:
            ok, why = False, "this Mac's processor is not one they are built for"
        elif arch == "x86_64" and not all(
                _sysctl(k) == "1" for k in ("hw.optional.avx2_0", "hw.optional.fma",
                                            "hw.optional.f16c")):
            ok, why = False, "this Mac's processor is too old for them"
    _support.update(ok=ok, why=why)
    return ok, why


def binary():
    return _dir("ptts-" + VERSION, "ptts")


def model_dir():
    return _dir("model")


def _built_in_file(name):
    return _dir("voices", name + ".safetensors")


def ready():
    try:
        if not os.access(binary(), os.X_OK):
            return False
        for name, size, _h in _MODEL_FILES:
            if os.path.getsize(os.path.join(model_dir(), name)) != size:
                return False
        for name, _p, size, _h in BUILT_IN:
            if os.path.getsize(_built_in_file(name)) != size:
                return False
        return True
    except OSError:
        return False


def state():
    if not supported()[0]:
        return "unsupported"
    t = _fetch["thread"]
    if t is not None and t.is_alive():
        return "fetching"
    if ready():
        return "ready"
    return "failed" if _fetch["error"] else "missing"


def describe():
    st = state()
    if st == "unsupported":
        return f"Not available on this Mac: {supported()[1]}."
    if st == "fetching":
        done, total = _fetch["done"], _fetch["total"] or DOWNLOAD_MB * 1e6
        return (f"Downloading, once: {done / 1e6:.0f} of {total / 1e6:.0f} MB. "
                "This Mac's voice speaks meanwhile.")
    if st == "failed":
        return (f"The download failed ({_fetch['error']}). This Mac's voice "
                "speaks meanwhile; choose one to try again.")
    if st == "missing":
        return (f"Made on this Mac. Choosing one downloads them once, about "
                f"{DOWNLOAD_MB} MB.")
    return "Made on this Mac; nothing you hear leaves it."


def _download(url, size, sha, dest):
    import urllib.request
    from . import config as C
    tmp = dest + ".part"
    os.makedirs(os.path.dirname(dest), exist_ok=True)
    h = hashlib.sha256()
    got = 0
    try:
        req = urllib.request.Request(url, headers={"User-Agent": C.USER_AGENT})
        with urllib.request.urlopen(req, timeout=60) as r, open(tmp, "wb") as fh:
            while True:
                chunk = r.read(1 << 20)
                if not chunk:
                    break
                got += len(chunk)
                if got > size:
                    raise ValueError("a file was larger than it should be")
                h.update(chunk)
                fh.write(chunk)
                with _lock:
                    _fetch["done"] += len(chunk)
        if got != size or h.hexdigest() != sha:
            raise ValueError("a file did not match its checksum")
        os.replace(tmp, dest)
    finally:
        if os.path.exists(tmp):
            try:
                os.remove(tmp)
            except OSError:
                pass


def _unpack(archive, stem):
    want = {f"{stem}/ptts": "ptts", f"{stem}/LICENSE-MIT": "LICENSE-MIT",
            f"{stem}/LICENSE-APACHE": "LICENSE-APACHE"}
    out_dir = os.path.dirname(binary())
    os.makedirs(out_dir, exist_ok=True)
    found = set()
    with tarfile.open(archive, "r:gz") as tar:
        for m in tar.getmembers():
            name = want.get(m.name)
            if not name or not m.isfile() or m.size > 128 * 1024 * 1024:
                continue
            data = tar.extractfile(m).read()
            dest = os.path.join(out_dir, name)
            tmp = dest + ".part"
            with open(tmp, "wb") as fh:
                fh.write(data)
            os.chmod(tmp, 0o755 if name == "ptts" else 0o644)
            os.replace(tmp, dest)
            found.add(name)
    if "ptts" not in found:
        raise ValueError("the program was not in the download")


def _credits():
    with open(_dir("CREDITS.txt"), "w") as fh:
        fh.write(
            "Natural voices\n\n"
            f"ptts {VERSION} - Gradium, MIT OR Apache-2.0 "
            "(LICENSE-MIT, LICENSE-APACHE beside the program)\n"
            "  https://github.com/gradium-ai/xn-ptts\n"
            f"Phonon 31m (English) - Gradium, Apache-2.0, commit {_MODEL_REV}\n"
            "  https://huggingface.co/gradium/phonon-31m-en\n"
            "  built on Pocket TTS and the Mimi codec by Kyutai\n"
            f"Voices Ximena and Leonel - Gradium, Apache-2.0, commit {_VOICE_REV}\n"
            "  https://huggingface.co/gradium/phonon-voices\n")


def _install():
    ok, why = supported()
    if not ok:
        return False, why
    stem, size, sha = _ARCHIVE[_arch()]
    total = size + sum(s for _n, s, _h in _MODEL_FILES) + sum(b[2] for b in BUILT_IN)
    with _lock:
        _fetch.update(done=0, total=total, error=None)
    try:
        if not os.access(binary(), os.X_OK):
            archive = _dir("tmp", stem + ".tar.gz")
            _download(_RELEASES + stem + ".tar.gz", size, sha, archive)
            try:
                _unpack(archive, stem)
            finally:
                os.remove(archive)
        for name, fsize, fsha in _MODEL_FILES:
            dest = os.path.join(model_dir(), name)
            if not (os.path.exists(dest) and os.path.getsize(dest) == fsize):
                _download(_HUB.format(repo=_MODEL_REPO, rev=_MODEL_REV, path=name),
                          fsize, fsha, dest)
        for name, path, fsize, fsha in BUILT_IN:
            dest = _built_in_file(name)
            if not (os.path.exists(dest) and os.path.getsize(dest) == fsize):
                _download(_HUB.format(repo=_VOICE_REPO, rev=_VOICE_REV, path=path),
                          fsize, fsha, dest)
        _credits()
    except Exception as e:
        why = str(e) if isinstance(e, ValueError) else type(e).__name__
        with _lock:
            _fetch["error"] = why
        return False, why
    return ready(), ""


def install_async(explicit=True):
    if state() in ("ready", "fetching", "unsupported"):
        return False
    with _lock:
        if not explicit:
            if _fetch["auto_tried"]:
                return False
            _fetch["auto_tried"] = True
        t = _fetch["thread"]
        if t is not None and t.is_alive():
            return False
        t = threading.Thread(target=_install, daemon=True)
        _fetch["thread"] = t
        t.start()
    return True


def _index_path():
    return _dir("mine", "voices.json")


def _mine():
    try:
        with open(_index_path()) as fh:
            rows = json.load(fh)
        return [r for r in rows if isinstance(r, dict) and r.get("id") and r.get("file")]
    except (OSError, ValueError):
        return []


def _save_mine(rows):
    os.makedirs(_dir("mine"), exist_ok=True)
    tmp = _index_path() + ".part"
    with open(tmp, "w") as fh:
        json.dump(rows, fh, indent=1)
    os.replace(tmp, _index_path())


def voices():
    out = [{"id": PREFIX + n, "name": n, "kind": "built-in"} for n, *_r in BUILT_IN]
    for r in _mine():
        out.append({"id": r["id"], "name": r.get("name") or "My voice", "kind": "yours"})
    return out


def voice_file(choice):
    if not choice or not str(choice).startswith(PREFIX) or not ready():
        return None
    choice = str(choice)
    if choice.startswith(MINE):
        row = next((r for r in _mine() if r["id"] == choice), None)
        path = _dir("mine", os.path.basename(row["file"])) if row else None
    else:
        name = choice[len(PREFIX):]
        path = _built_in_file(name) if any(n == name for n, *_r in BUILT_IN) else None
    return path if path and os.path.isfile(path) else None


def display_name(choice):
    return next((v["name"] for v in voices() if v["id"] == choice), None)


_SOUND_MAGIC = (b"RIFF", b"ID3", b"fLaC", b"OggS", b"FORM", b"\xff\xfb", b"\xff\xf3")


def check_voice_bytes(data):
    if not data:
        return "That file is empty."
    if len(data) > MAX_VOICE_BYTES:
        return "That file is far larger than a voice file."
    if any(data.startswith(m) for m in _SOUND_MAGIC) or data[4:8] == b"ftyp":
        return ("That is a recording, not a voice file. This model cannot make "
                "a voice from a recording on this Mac; it takes a .safetensors "
                "voice file.")
    if len(data) < 8:
        return "That is not a voice file."
    n = struct.unpack("<Q", data[:8])[0]
    if n < 2 or n > 64 * 1024 or 8 + n > len(data):
        return "That is not a voice file (a .safetensors file)."
    try:
        head = json.loads(data[8:8 + n].decode("utf-8"))
    except (UnicodeDecodeError, ValueError):
        return "That is not a voice file (a .safetensors file)."
    if not isinstance(head, dict):
        return "That is not a voice file."
    size_of = {"F32": 4, "F16": 2, "BF16": 2}
    body = len(data) - 8 - n
    tensors = {k: v for k, v in head.items() if k != "__metadata__"}
    if not tensors:
        return "That file holds no voice."
    end = 0
    for name, t in tensors.items():
        if not isinstance(t, dict) or t.get("dtype") not in size_of:
            return "That file holds something other than a voice."
        shape, offs = t.get("shape"), t.get("data_offsets")
        if (not isinstance(shape, list) or not all(isinstance(d, int) and d > 0 for d in shape)
                or not isinstance(offs, list) or len(offs) != 2
                or not all(isinstance(o, int) for o in offs)):
            return "That file is damaged."
        count = 1
        for d in shape:
            count *= d
        if not (0 <= offs[0] <= offs[1] <= body) or offs[1] - offs[0] != count * size_of[t["dtype"]]:
            return "That file is damaged."
        end = max(end, offs[1])
    if end != body:
        return "That file is damaged."
    return None


def _clean_name(name):
    name = re.sub(r"\.safetensors$", "", str(name or "").strip(), flags=re.I)
    name = re.sub(r"[^\w '\-.]", " ", name)
    name = re.sub(r"\s+", " ", name).strip(" .-'")[:40]
    return name


def command(text, voice_path, out_path, rate=None):
    return [binary(), "--model", model_dir(), "--lang", "en", "--quant", "q8",
            "--threads", str(THREADS), "--voice", voice_path,
            "--condition", f"duration_delta={delta_for(rate)}",
            "-o", out_path, "--", text]


def env():
    return {"PATH": "/usr/bin:/bin", "HOME": _dir(), "TMPDIR": _dir("tmp"),
            "HF_HUB_OFFLINE": "1", "HF_HOME": _dir("tmp", "hub"), "NO_COLOR": "1"}


def delta_for(rate):
    try:
        r = int(rate)
    except (TypeError, ValueError):
        r = 175
    return min(_PACE, key=lambda p: abs(p[0] - r))[1]


def wav_path(tag):
    os.makedirs(_dir("tmp"), exist_ok=True)
    return _dir("tmp", f"say-{os.getpid()}-{tag}.wav")


def start(text, voice_path, tag, rate=None):
    out = wav_path(tag)
    p = subprocess.Popen(command(text, voice_path, out, rate), env=env(), cwd=_dir("tmp"),
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    return p, out


def finish(proc, out):
    try:
        rc = proc.wait(timeout=_SYNTH_TIMEOUT)
    except Exception:
        try:
            proc.kill()
        except Exception:
            pass
        return False
    try:
        return rc == 0 and os.path.getsize(out) > 44
    except OSError:
        return False


def add_voice(name, data):
    why = check_voice_bytes(data)
    if why:
        return False, why, None
    if not ready():
        install_async()
        return False, ("The natural voices are not on this Mac yet, so the file "
                       "cannot be tried. They are downloading now; add it again "
                       "in a minute."), None
    name = _clean_name(name) or "My voice"
    taken = {v["name"].lower() for v in voices()}
    if name.lower() in taken:
        return False, f"There is already a voice called {name}. Rename the file and add it again.", None
    digest = hashlib.sha256(data).hexdigest()
    if any(r.get("sha256") == digest for r in _mine()):
        return False, "That voice is already here.", None
    slug = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")[:24] or "voice"
    fname = f"{slug}-{digest[:8]}.safetensors"
    os.makedirs(_dir("mine"), exist_ok=True)
    trial = _dir("tmp", "trial-" + fname)
    os.makedirs(_dir("tmp"), exist_ok=True)
    with open(trial, "wb") as fh:
        fh.write(data)
    try:
        p, out = start("Hello.", trial, "trial")
        good = finish(p, out)
        try:
            os.remove(out)
        except OSError:
            pass
        if not good:
            return False, "That file is not a voice this model can use.", None
        os.replace(trial, _dir("mine", fname))
    finally:
        if os.path.exists(trial):
            os.remove(trial)
    vid = MINE + digest[:12]
    rows = _mine()
    rows.append({"id": vid, "name": name, "file": fname, "sha256": digest,
                 "added": time.strftime("%Y-%m-%d")})
    _save_mine(rows)
    return True, f"Added {name}.", vid


def remove_voice(choice):
    rows = _mine()
    row = next((r for r in rows if r["id"] == choice), None)
    if row is None:
        return False, "That is not one of the voices you added."
    try:
        os.remove(_dir("mine", os.path.basename(row["file"])))
    except OSError:
        pass
    _save_mine([r for r in rows if r["id"] != choice])
    return True, f"Removed {row.get('name') or 'that voice'}."


def _main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("text", nargs="*")
    ap.add_argument("--state", action="store_true")
    ap.add_argument("--fetch", action="store_true")
    ap.add_argument("--voice", default=DEFAULT_ID)
    a = ap.parse_args(argv)
    if a.fetch:
        ok, why = _install()
        print("  ready" if ok else f"  not ready: {why}")
        return 0 if ok else 1
    if a.state or not a.text:
        print(f"  {state()}: {describe()}")
        for v in voices():
            print(f"    {v['id']}  ({v['kind']})")
        return 0
    path = voice_file(a.voice)
    if not path:
        print(f"  {a.voice} is not ready here: {describe()}")
        return 1
    p, out = start(" ".join(a.text), path, "cli")
    if not finish(p, out):
        print("  the sentence could not be made")
        return 1
    subprocess.run(["/usr/bin/afplay", out])
    os.remove(out)
    return 0


if __name__ == "__main__":
    sys.exit(_main())
