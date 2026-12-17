from __future__ import annotations

import argparse
import hashlib
import os
import sys
import threading

from . import config as C

NAME = "Samples"

FILES = [
    ("Movies", "Popeye the Sailor Meets Sindbad the Sailor (1936).mp4",
     "https://archive.org/download/popeyethesailor-publicdomain/"
     "Popeye%20The%20Sailor%20Meets%20Sindbad%20The%20Sailor%20%281936%29.mp4",
     819755722, "d43adcd011e43cce061365b6928c7ef0c106c8cbc80452c8449241fb4f57b462"),
    ("Music", "Mozart - Symphony No. 40 in G minor, I. Molto allegro.flac",
     "https://archive.org/download/musopen-dvd-in-lossless-flac-format/"
     "Mozart%20-%20Symphony%20No%2040%20in%20G%20Minor_/"
     "1st%20Mov%20Molto%20allegro.flac",
     65535860, "c9b2bfaefaafdd5ff690175aeefc27ffdf175693c966aefc9df01813bfba59cd"),
]

CREDITS = """\
Samples

Popeye the Sailor Meets Sindbad the Sailor (1936)
  Fleischer Studios, released by Paramount Pictures. In the public domain in
  the United States: its copyright was not renewed. Popeye is a trademark of
  King Features Syndicate.
  Copy from the Internet Archive, "All public domain Popeye the Sailor shorts":
  https://archive.org/details/popeyethesailor-publicdomain

Wolfgang Amadeus Mozart, Symphony No. 40 in G minor, K. 550 - I. Molto allegro
  Recorded for Musopen and released into the public domain.
  Copy from the Internet Archive, "Musopen Kickstarter Music (Lossless DVD
  Compilation in FLAC format)":
  https://archive.org/details/musopen-dvd-in-lossless-flac-format
"""

_lock = threading.Lock()
_fetch = {"running": False, "error": ""}


def folder():
    return os.path.join(C.CACHE_DIR, NAME)


def _path(sub, name):
    return os.path.join(folder(), sub, name)


def ready():
    for sub, name, _url, size, _sha in FILES:
        try:
            if os.path.getsize(_path(sub, name)) != size:
                return False
        except OSError:
            return False
    return True


def is_samples(path):
    if not path:
        return False
    return (os.path.realpath(os.path.expanduser(str(path)))
            == os.path.realpath(folder()))


def _download(url, size, sha, dest):
    import urllib.request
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
        if got != size or h.hexdigest() != sha:
            raise ValueError("a file did not match its checksum")
        os.replace(tmp, dest)
    finally:
        if os.path.exists(tmp):
            try:
                os.remove(tmp)
            except OSError:
                pass


def _sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def total_mb():
    return round(sum(size for *_x, size, _sha in FILES) / 1e6)


def fetching():
    with _lock:
        return _fetch["running"], _fetch["error"]


def install_async():
    with _lock:
        if _fetch["running"]:
            return False
        _fetch.update(running=True, error="")
    threading.Thread(target=_install, kwargs={"claimed": True},
                     name="media-samples", daemon=True).start()
    return True


def _install(claimed=False):
    with _lock:
        if _fetch["running"] and not claimed:
            return False, "The samples are already on their way."
        _fetch.update(running=True, error="")
    try:
        for sub, name, url, size, sha in FILES:
            dest = _path(sub, name)
            try:
                if os.path.getsize(dest) == size:
                    continue
            except OSError:
                pass
            _download(url, size, sha, dest)
        with open(os.path.join(folder(), "CREDITS.txt"), "w",
                  encoding="utf-8") as fh:
            fh.write(CREDITS)
        return True, "The samples are here."
    except Exception as e:
        with _lock:
            _fetch["error"] = str(e)
        return False, f"The samples could not be fetched ({e})."
    finally:
        with _lock:
            _fetch["running"] = False


def _verify():
    out = []
    for sub, name, _url, size, sha in FILES:
        p = _path(sub, name)
        try:
            ok = os.path.getsize(p) == size and _sha256(p) == sha
        except OSError:
            ok = False
        out.append((name, ok))
    return out


def _main(argv=None):
    ap = argparse.ArgumentParser(prog="python3 -m Mati.media_samples")
    g = ap.add_mutually_exclusive_group()
    g.add_argument("--state", action="store_true")
    g.add_argument("--fetch", action="store_true")
    g.add_argument("--verify", action="store_true")
    a = ap.parse_args(argv)
    if a.fetch:
        ok, said = _install()
        print(said)
        return 0 if ok else 1
    if a.verify:
        rows = _verify()
        for name, ok in rows:
            print(("ok    " if ok else "BAD   ") + name)
        return 0 if all(ok for _n, ok in rows) else 1
    print(f"{folder()}: " + ("ready" if ready() else "not here yet"))
    return 0


if __name__ == "__main__":
    sys.exit(_main())
