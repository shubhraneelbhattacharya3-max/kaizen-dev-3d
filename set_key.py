"""Saves your Gemini key in Windows Credential Manager.

    py -3.12 set_key.py C:\\kaizen\\key.txt     (copies it from that file)
    py -3.12 set_key.py                        (asks you to paste it)
"""
import getpass
import sys
from pathlib import Path

import security

if len(sys.argv) > 1:
    key = Path(sys.argv[1]).read_text(encoding="utf-8-sig").strip()
else:
    key = getpass.getpass("Paste your Gemini key (it stays hidden): ").strip()
if not key:
    sys.exit("No key given, so nothing was saved.")
security.save_key(key)
print("Saved in Windows Credential Manager. You don't need key.txt here.")
