from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import subprocess
import tempfile
import threading

from . import config as C

HERE = os.path.dirname(os.path.abspath(__file__))
SRC_DIR = os.path.join(HERE, "hearing")
SOURCES = ("Listening.swift", "Info.plist")
APP = os.path.abspath(os.path.join(C.CACHE_DIR, "Listening.app"))
EXE = os.path.join(APP, "Contents", "MacOS", "Listening")

MAX_BYTES = 8 * 1024 * 1024
WAIT_S = 150

_LOCALE = re.compile(r"[a-z]{2,3}(?:[-_][A-Z]{2})?")
_build_lock = threading.Lock()
_one_at_a_time = threading.Lock()


def _stamp():
    h = hashlib.sha256()
    for name in SOURCES:
        with open(os.path.join(SRC_DIR, name), "rb") as f:
            h.update(name.encode() + b"\0" + f.read())
    return h.hexdigest()


def _stamp_path(app=None):
    return os.path.join(app or APP, "Contents", "Resources", "source.sha256")


def built():
    try:
        with open(_stamp_path()) as f:
            same = f.read().strip() == _stamp()
    except OSError:
        return False
    return same and os.access(EXE, os.X_OK)


def build():
    with _build_lock:
        if built():
            return True, "ready"
        swiftc = shutil.which("swiftc")
        if not swiftc:
            return False, ("Dictation needs Apple's Command Line Tools: "
                           "run xcode-select --install in Terminal.")
        tmp = APP + ".building"
        shutil.rmtree(tmp, ignore_errors=True)
        os.makedirs(os.path.join(tmp, "Contents", "MacOS"))
        os.makedirs(os.path.join(tmp, "Contents", "Resources"))
        shutil.copyfile(os.path.join(SRC_DIR, "Info.plist"),
                        os.path.join(tmp, "Contents", "Info.plist"))
        try:
            out = subprocess.run(
                [swiftc, "-O", "-framework", "Speech", "-o",
                 os.path.join(tmp, "Contents", "MacOS", "Listening"),
                 os.path.join(SRC_DIR, "Listening.swift")],
                capture_output=True, text=True, timeout=600)
        except subprocess.TimeoutExpired:
            shutil.rmtree(tmp, ignore_errors=True)
            return False, "Building the recognizer took too long."
        if out.returncode:
            shutil.rmtree(tmp, ignore_errors=True)
            last = (out.stderr.strip().splitlines() or ["no reason given"])[-1]
            return False, f"The recognizer did not build: {last}"
        with open(_stamp_path(tmp), "w") as f:
            f.write(_stamp() + "\n")
        sign = subprocess.run(["codesign", "--force", "--sign", "-", tmp],
                              capture_output=True, text=True, timeout=120)
        if sign.returncode:
            shutil.rmtree(tmp, ignore_errors=True)
            last = (sign.stderr.strip().splitlines() or ["no reason given"])[-1]
            return False, f"The recognizer could not be signed: {last}"
        shutil.rmtree(APP, ignore_errors=True)
        os.rename(tmp, APP)
        return True, "built"


def kind_of(audio):
    if not isinstance(audio, (bytes, bytearray)) or len(audio) < 12:
        return None
    if audio[:4] == b"RIFF" and audio[8:12] == b"WAVE":
        return "wav"
    if audio[4:8] == b"ftyp":
        return "m4a"
    return None


def transcribe(audio, locale="en-US"):
    ext = kind_of(audio)
    if ext is None:
        return {"error": "That was not a recording.", "code": "format"}
    if len(audio) > MAX_BYTES:
        return {"error": "That recording is longer than two minutes.",
                "code": "long"}
    locale = locale if isinstance(locale, str) and _LOCALE.fullmatch(locale) \
        else "en-US"
    ok, said = build()
    if not ok:
        return {"error": said, "code": "build"}
    with _one_at_a_time:
        work = tempfile.mkdtemp(prefix="listening-")
        try:
            wav = os.path.join(work, "said." + ext)
            heard = os.path.join(work, "heard.json")
            with open(wav, "wb") as f:
                f.write(audio)
            try:
                subprocess.run(["open", "-W", "-g", "-n", "-a", APP,
                                "--args", wav, heard, locale],
                               capture_output=True, timeout=WAIT_S)
            except subprocess.TimeoutExpired:
                return {"error": "No answer from the recognizer.",
                        "code": "timeout"}
            try:
                with open(heard) as f:
                    got = json.load(f)
            except (OSError, ValueError):
                return {"error": "The recognizer stopped without an answer.",
                        "code": "crashed"}
        finally:
            shutil.rmtree(work, ignore_errors=True)
    if "text" in got:
        return {"text": " ".join(str(got["text"]).split())}
    return {"error": str(got.get("error") or "Not recognised."),
            "code": str(got.get("code") or "recognizer")}
