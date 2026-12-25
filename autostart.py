"""Run once: makes Kaizen start by itself when you sign in to Windows."""
import sys
from pathlib import Path

import win32com.client

if Path(__file__).parent.name.lower() != "kaizen":
    sys.exit("This is a development copy, so auto-start was left unchanged.")

shell = win32com.client.Dispatch("WScript.Shell")
startup = Path(shell.SpecialFolders("Startup"))
pythonw = Path(sys.executable).with_name("pythonw.exe")  # no black window
script = Path(__file__).with_name("kaizen.py")
link = shell.CreateShortcut(str(startup / "Kaizen.lnk"))
link.TargetPath = str(pythonw)
link.Arguments = f'"{script}"'
link.WorkingDirectory = str(script.parent)
link.Save()
desktop = shell.CreateShortcut(
    str(Path(shell.SpecialFolders("Desktop")) / "Kaizen.lnk"))
desktop.TargetPath, desktop.Arguments = str(pythonw), f'"{script}"'
desktop.WorkingDirectory = str(script.parent)
desktop.Save()
print("Done. Kaizen will now start when you sign in.")
