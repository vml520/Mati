from __future__ import annotations

import json
import os
import re
import shutil
import urllib.request

from . import config as C

_NAME = re.compile(r"^[a-z0-9][a-z0-9._-]*(?:/[a-z0-9][a-z0-9._-]*){0,2}"
                   r"(?::[A-Za-z0-9][A-Za-z0-9._-]*)?$")
_DIGEST = re.compile(r"^sha256[:-][0-9a-f]{64}$")
DEFAULT_HOST, DEFAULT_NAMESPACE, DEFAULT_TAG = (
    "registry.ollama.ai", "library", "latest")
STAGING = ".to-trash"


def models_dir():
    return os.path.realpath(os.environ.get("OLLAMA_MODELS")
                            or os.path.expanduser("~/.ollama/models"))


def _parts(name):
    name = (name or "").strip()
    if not _NAME.match(name):
        return None
    path, _, tag = name.partition(":")
    bits = path.split("/")
    if len(bits) == 1:
        host, ns, model = DEFAULT_HOST, DEFAULT_NAMESPACE, bits[0]
    elif len(bits) == 2:
        host, (ns, model) = DEFAULT_HOST, bits
    else:
        host, ns, model = bits
    if any(b in ("", ".", "..") for b in (host, ns, model)):
        return None
    return host, ns, model, tag or DEFAULT_TAG


def _manifest_path(root, parts):
    p = os.path.realpath(os.path.join(root, "manifests", *parts))
    inside = os.path.join(os.path.realpath(root), "manifests") + os.sep
    return p if p.startswith(inside) else None


def _digests(manifest_file):
    with open(manifest_file, encoding="utf-8") as f:
        m = json.load(f)
    out = [m.get("config", {}).get("digest")]
    out += [layer.get("digest") for layer in m.get("layers") or []]
    return {d for d in out if isinstance(d, str) and _DIGEST.match(d)}


def _blob(root, digest):
    return os.path.join(root, "blobs", digest.replace(":", "-"))


def _others(root, skip):
    seen = set()
    base = os.path.join(root, "manifests")
    for d, _dirs, files in os.walk(base):
        if os.path.basename(d) == STAGING:
            continue
        for f in files:
            p = os.path.join(d, f)
            if os.path.realpath(p) == skip or f.startswith("."):
                continue
            try:
                seen |= _digests(p)
            except (OSError, ValueError):
                continue
    return seen


def _trash_macos(path):
    from Foundation import NSFileManager, NSURL
    ok, url, err = NSFileManager.defaultManager() \
        .trashItemAtURL_resultingItemURL_error_(
            NSURL.fileURLWithPath_(path), None, None)
    if not ok:
        raise OSError(str(err) if err else "the Trash refused it")
    return str(url.path()) if url is not None else None


def _loaded(name):
    try:
        with urllib.request.urlopen(
                C.OLLAMA_URL.rstrip("/") + "/api/ps", timeout=5) as r:
            running = json.load(r).get("models") or []
    except Exception:
        return False
    return any(_same(m.get("name") or m.get("model") or "", name)
               for m in running)


def _unload(name):
    if not _loaded(name):
        return
    try:
        req = urllib.request.Request(
            C.OLLAMA_URL.rstrip("/") + "/api/generate",
            data=json.dumps({"model": name, "keep_alive": 0}).encode(),
            headers={"Content-Type": "application/json"}, method="POST")
        urllib.request.urlopen(req, timeout=30).read()
    except Exception:
        pass


def in_use():
    try:
        ch = C.model_choice()
    except Exception:
        return None
    return ch.get("model") if ch.get("kind") == "local" else None


def _same(a, b):
    pa, pb = _parts(a), _parts(b)
    return pa is not None and pa == pb


def plan(name, root=None):
    root = os.path.realpath(root or models_dir())
    parts = _parts(name)
    if not parts:
        return {"error": "That is not a model name."}
    mf = _manifest_path(root, parts)
    if not mf or not os.path.isfile(mf):
        return {"error": f"{name} is not in Ollama on this Mac."}
    try:
        mine = _digests(mf)
    except (OSError, ValueError):
        return {"error": f"{name}'s list of files could not be read."}
    others = _others(root, os.path.realpath(mf))
    own = sorted(d for d in mine - others
                 if os.path.isfile(_blob(root, d)))
    size = sum(os.path.getsize(_blob(root, d)) for d in own)
    return {"manifest": mf, "blobs": own, "shared": sorted(mine & others),
            "bytes": size, "parts": parts}


def trash(name, root=None, current=None, trash_fn=None, unload=True):
    root = os.path.realpath(root or models_dir())
    current = in_use() if current is None else current
    if current and _same(name, current):
        return (False, f"{name} is the model in use. Choose another model "
                       "first, then move this one to the Trash.", 0)
    p = plan(name, root)
    if "error" in p:
        return False, p["error"], 0
    host, ns, model, tag = p["parts"]
    label = f"{name.replace(':', ' ').replace('/', ' ')} (Ollama model)"
    stage = os.path.join(root, STAGING)
    folder = os.path.join(stage, label)
    if os.path.exists(folder):
        try:
            os.rmdir(folder)
        except OSError:
            return False, ("An earlier move of this model did not finish; "
                           f"its files are in {folder}."), 0
    if unload:
        _unload(name)
    moved = []
    try:
        dest_mf = os.path.join(folder, "manifests", host, ns, model, tag)
        os.makedirs(os.path.dirname(dest_mf))
        os.makedirs(os.path.join(folder, "blobs"))
        os.rename(p["manifest"], dest_mf)
        moved.append((p["manifest"], dest_mf))
        for d in p["blobs"]:
            src = _blob(root, d)
            dst = os.path.join(folder, "blobs", os.path.basename(src))
            os.rename(src, dst)
            moved.append((src, dst))
        with open(os.path.join(folder, "README.txt"), "w") as f:
            f.write(
                f"{name}, an Ollama model, moved to the Trash.\n\n"
                f"To put it back, move the contents of this folder's blobs "
                f"folder into\n  {os.path.join(root, 'blobs')}\nand its "
                f"manifest into\n  {os.path.dirname(p['manifest'])}\n\n"
                f"Or download it again: ollama pull {name}\n")
        (trash_fn or _trash_macos)(folder)
    except Exception as e:
        stuck = []
        for src, dst in reversed(moved):
            try:
                os.makedirs(os.path.dirname(src), exist_ok=True)
                os.rename(dst, src)
            except OSError:
                stuck.append(dst)
        if stuck:
            return (False, f"{name} could not be moved to the Trash ({e}), "
                           f"and some of its files could not be put back; "
                           f"they are in {folder}.", 0)
        shutil.rmtree(folder, ignore_errors=True)
        try:
            os.rmdir(stage)
        except OSError:
            pass
        return False, f"{name} could not be moved to the Trash: {e}", 0
    d = os.path.dirname(p["manifest"])
    top = os.path.join(root, "manifests")
    while d.startswith(top + os.sep) and d != top:
        try:
            os.rmdir(d)
        except OSError:
            break
        d = os.path.dirname(d)
    try:
        os.rmdir(stage)
    except OSError:
        pass
    gb = p["bytes"] / 1e9
    return (True, f"Moved {name} to the Trash ({gb:.1f} GB). The space comes "
                  "back when you empty the Trash.", p["bytes"])
