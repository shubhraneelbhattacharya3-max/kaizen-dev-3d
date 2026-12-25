"""One place for Kaizen's safety rules, secrets and audit log."""
import ctypes
import datetime
import os
import re
import sys
from ctypes import wintypes
from pathlib import Path

FOLDER = Path(__file__).parent

# Self-repair and self-upgrade stay off until there is a tested update pipeline.
SELF_EDIT = False

# How long Kaizen keeps acting on speech after the last real request.
AWAKE_SECONDS = 45

KEY_NAME = "KAIZEN/gemini"

# Programs that run whatever is typed into them. Kaizen never types here.
# Note: code.exe and explorer.exe remain confirmation-gated until Phase 4
# adds UI Automation focus-element checks (to avoid breaking editor/search typing).
TERMINALS = {
    "windowsterminal.exe", "wt.exe", "openconsole.exe", "conhost.exe",
    "cmd.exe", "powershell.exe", "pwsh.exe", "powershell_ise.exe",
    "wsl.exe", "bash.exe", "git-bash.exe", "sh.exe", "zsh.exe", "fish.exe",
    "mintty.exe", "ubuntu.exe", "busybox.exe", "cygwin.exe",
    "alacritty.exe", "wezterm-gui.exe", "kitty.exe", "hyper.exe",
    "tabby.exe", "cmder.exe", "conemu.exe", "conemu64.exe",
    "putty.exe", "ssh.exe", "scp.exe", "ftp.exe", "telnet.exe",
    "python.exe", "py.exe", "node.exe", "deno.exe",
    "cscript.exe", "wscript.exe", "mshta.exe", "rundll32.exe",
    "regedit.exe", "mmc.exe",
}

YES = {"confirm", "yes confirm", "confirm yes", "kaizen confirm",
       "yes kaizen confirm"}
TYPED_YES = YES | {"yes"}


def api_key():
    """From Windows Credential Manager (or an environment variable)."""
    key = os.environ.get("GEMINI_API_KEY", "").strip()
    if key:
        return key
    try:
        import win32cred
        saved = win32cred.CredRead(KEY_NAME, win32cred.CRED_TYPE_GENERIC)
        return saved["CredentialBlob"].decode("utf-16-le").strip()
    except Exception:
        raise RuntimeError("No Gemini key saved. Run: py -3.12 set_key.py")


def save_key(key):
    import win32cred
    win32cred.CredWrite({"Type": win32cred.CRED_TYPE_GENERIC,
                         "TargetName": KEY_NAME, "CredentialBlob": key,
                         "Persist": win32cred.CRED_PERSIST_LOCAL_MACHINE}, 0)


def redact(text):
    """Hides anything that looks like a key before it reaches a file."""
    text = re.sub(r"AIza[0-9A-Za-z_\-]{10,}", "[key]", text)
    text = re.sub(r"\bsk-[0-9A-Za-z_\-]{16,}", "[key]", text)
    text = re.sub(r"\bgh[pousr]_[0-9A-Za-z]{20,}", "[key]", text)
    text = re.sub(r"(?i)((?:api[_-]?key|token|password|authorization)"
                  r"[\"']?\s*[:=]\s*)(?:Bearer\s+)?[^\s,;&\"']+",
                  r"\1[hidden]", text)
    return re.sub(r"(?i)\b(Bearer\s+)[^\s,;&\"']+", r"\1[hidden]", text)


def rotate(path, limit=1_000_000):
    """Keeps a log and one older copy, instead of growing for ever."""
    try:
        if path.exists() and path.stat().st_size > limit:
            os.replace(path, path.with_suffix(path.suffix + ".old"))
    except OSError:
        pass


def private(*parts):
    """Shows words on the console only. Conversations are not saved to logs."""
    screen = sys.__stdout__
    if screen:
        try:
            print(*parts, file=screen, flush=True)
        except (OSError, UnicodeError):
            pass


def audit(action, outcome):
    """Records what was attempted, never the text that was typed or said."""
    path = FOLDER / "audit.log"
    rotate(path)
    try:
        with open(path, "a", encoding="utf-8") as log:
            log.write(f"{datetime.datetime.now():%Y-%m-%d %H:%M:%S} "
                      f"{action} {outcome}\n")
    except OSError:
        pass


def front_window():
    """(handle, title, program name) of the window in front."""
    user32 = ctypes.windll.user32
    user32.GetForegroundWindow.restype = wintypes.HWND
    handle = user32.GetForegroundWindow()
    title = ctypes.create_unicode_buffer(300)
    user32.GetWindowTextW(handle, title, 300)
    try:
        import psutil
        pid = wintypes.DWORD()
        user32.GetWindowThreadProcessId(handle, ctypes.byref(pid))
        program = psutil.Process(pid.value).name().lower()
    except Exception:
        program = ""  # unknown programs are treated as unsafe to type into
    return handle, title.value, program


def may_type(window):
    """False for terminals, the Run box, and anything we can't identify."""
    _, title, program = window
    return bool(program) and program not in TERMINALS \
        and title.strip().lower() != "run"
