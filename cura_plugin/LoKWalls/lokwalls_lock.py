# Required Notice: Copyright Matthew Armstrong (https://github.com/The-Dorkknight)
# Licensed under the PolyForm Noncommercial License 1.0.0. No warranty.
#
# WORK IN PROGRESS: MANY FEATURES MAY BE BROKEN.
"""The Shift-LoK lock.

Shift-LoK (half-layer staggered walls) is a way of printing that ADDMAN holds
patents on. It stays locked until ADDMAN agrees to it being used for
non-commercial hobby printing. ADDMAN would then publish one five-digit code on
its own website: no account, no email address, the same code for everybody.
Entering it once unlocks Shift-LoK on that computer for good.

How it works, plainly:
  * Only a SHA-256 fingerprint of the code is in this file, not the code itself.
  * Unlocking writes unlock.json into the LoK Walls settings folder (and into
    the installed Cura plug-in and engine folders, so they can see it too).
  * Nothing is sent anywhere. Nothing is checked online.

This is a courtesy lock, not copy protection. The source code is public, so
anyone determined can get past it; that is accepted. Its job is to make the
default, for everyone who downloads the app, "Shift-LoK is off until ADDMAN
says yes".

This file is self-contained (Python 3.8+, standard library only): the
installer copies it next to the engines as lokwalls_lock.py, and into the Cura
plug-in.
"""
from __future__ import annotations

import hashlib
import json
import os
import time

# ---------------------------------------------------------------------------
# The code. Change it with:  python3 tools/set_unlock_code.py 12345
# (that keeps the old fingerprints, so computers already unlocked stay unlocked)
# ---------------------------------------------------------------------------
SALT = "lokwalls-shiftlok-v1:"
ACCEPTED = (
    "3e0016b301fe8ae4490eced5db50eb1fa0e4b3feafd2365dc626ab863669b527",
)
DIGITS = 5

# True only once ADDMAN has agreed to the wording below. While it is False every
# screen that shows the thank-you text also says it is a proposal.
ADDMAN_APPROVED = False
ADDMAN_URL = "[ADDMAN web address]"

STATE_FILE = "unlock.json"

# ---------------------------------------------------------------------------
# Words shown to the user (the installer window, the terminal and Cura use these)
# ---------------------------------------------------------------------------
LOCKED_TITLE = "Shift-LoK is locked"
LOCKED_TEXT = ("Shift-LoK prints every other inner wall half a layer higher, like brickwork. "
               "ADDMAN holds patents on this way of printing, so Shift-LoK stays switched off "
               "until ADDMAN gives permission.")
CODE_TEXT = ("Enter the five-digit code from ADDMAN's website. Free, no account, no email "
             "address. Enter it once and Shift-LoK stays unlocked on this computer.")
GET_CODE_TEXT = "Get a free code at %s" % ADDMAN_URL

SPLASH_TITLE = "Shift-LoK is unlocked, thanks to ADDMAN"
SPLASH_PARAGRAPHS = (
    "Printing inner walls staggered by half a layer is a way of printing that ADDMAN holds "
    "patents on, including US 11,813,789. A European application, EP 21175830.5, is pending.",
    "ADDMAN has given free permission for Shift-LoK to be used for non-commercial hobby "
    "printing. Using this technique in a business needs a licence from ADDMAN: %s." % ADDMAN_URL,
)
SPLASH_SMALL = ("Shift-LoK is made by Matthew Armstrong and is not an ADDMAN product. "
                "Free for non-commercial use, no warranty.")
SPLASH_BUTTON = "Thanks!"
PROPOSAL_NOTE = ("TEST BUILD. This wording is a proposal: ADDMAN has NOT given permission yet. "
                 "Do not share this build.")


class WrongCode(Exception):
    """The code entered does not unlock Shift-LoK."""


# ---------------------------------------------------------------------------

def data_dir(env=None):
    """The LoK Walls settings folder: ~/.lokwalls (LOKWALLS_HOME changes it)."""
    env = os.environ if env is None else env
    if env.get("LOKWALLS_HOME"):
        return env["LOKWALLS_HOME"]
    home = env.get("LOKWALLS_FAKE_HOME") or os.path.expanduser("~")
    return os.path.join(home, ".lokwalls")


def _beside():
    """The folder this file is in, but only for an installed copy (lokwalls_lock.py):
    a Cura plug-in or a Flatpak slicer may not be able to see ~/.lokwalls."""
    here = os.path.abspath(__file__)
    if os.path.basename(here).startswith("lokwalls_lock"):
        return os.path.dirname(here)
    return None


def normalise(code):
    """'1 2-3 45' -> '12345'. Returns None unless exactly five digits are left."""
    text = "".join(ch for ch in str(code or "") if not ch.isspace() and ch not in "-_.")
    if len(text) != DIGITS or not all(ch in "0123456789" for ch in text):
        return None
    return text


def fingerprint(code):
    return hashlib.sha256((SALT + code).encode("ascii")).hexdigest()


def check(code):
    """Does this code unlock Shift-LoK?"""
    code = normalise(code)
    return code is not None and fingerprint(code) in ACCEPTED


def _valid(state):
    return isinstance(state, dict) and state.get("unlocked") is True and state.get("proof") in ACCEPTED


def read_state(folder):
    try:
        with open(os.path.join(folder, STATE_FILE), "r", encoding="utf-8") as fh:
            state = json.load(fh)
    except (OSError, ValueError):
        return None
    return state if isinstance(state, dict) else None


def _folders(extra=(), env=None):
    out = []
    for folder in [_beside(), data_dir(env)] + list(extra or ()):
        if folder and folder not in out:
            out.append(folder)
    return out


def is_unlocked(extra=(), env=None):
    """True if any unlock.json we can see holds a valid unlock."""
    return any(_valid(read_state(folder)) for folder in _folders(extra, env))


def current_state(extra=(), env=None):
    for folder in _folders(extra, env):
        state = read_state(folder)
        if _valid(state):
            return state
    return None


def _write(folder, state):
    os.makedirs(folder, exist_ok=True)
    path = os.path.join(folder, STATE_FILE)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(state, fh, indent=2)
        fh.write("\n")
    os.replace(tmp, path)
    return path


def unlock(code, folders=(), env=None):
    """Unlock for good. Writes unlock.json into the settings folder and into every
    folder in `folders`. Returns the paths written. Raises WrongCode."""
    clean = normalise(code)
    if clean is None:
        raise WrongCode("The code has %d digits." % DIGITS)
    if fingerprint(clean) not in ACCEPTED:
        raise WrongCode("That code does not unlock Shift-LoK. Check it on %s." % ADDMAN_URL)
    old = current_state(env=env) or {}
    state = {
        "unlocked": True,
        "proof": fingerprint(clean),
        "unlocked_at": old.get("unlocked_at") or time.strftime("%Y-%m-%d %H:%M:%S"),
        "splash_seen": bool(old.get("splash_seen")),
        "note": "Shift-LoK unlock. Delete this file to lock Shift-LoK again.",
    }
    return [_write(folder, state) for folder in [data_dir(env)] + [f for f in folders if f]]


def copy_state(folder, env=None):
    """Put the unlock into another folder (an installed Cura plug-in or engine copy).
    Returns True if there was an unlock to copy."""
    state = current_state(env=env)
    if state is None:
        return False
    _write(folder, state)
    return True


def splash_seen(env=None):
    state = read_state(data_dir(env))
    return bool(state and state.get("splash_seen"))


def mark_splash_seen(env=None):
    folder = data_dir(env)
    state = read_state(folder)
    if _valid(state) and not state.get("splash_seen"):
        state["splash_seen"] = True
        _write(folder, state)


def splash_text():
    """The thank-you text as plain lines (the terminal and Cura show this)."""
    lines = []
    if not ADDMAN_APPROVED:
        lines += [PROPOSAL_NOTE, ""]
    lines += [SPLASH_TITLE, ""]
    for para in SPLASH_PARAGRAPHS:
        lines += [para, ""]
    lines.append(SPLASH_SMALL)
    return "\n".join(lines)
