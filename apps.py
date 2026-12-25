"""Lets Kaizen open any app in the Windows Start menu."""
import json
import re
import subprocess
import webbrowser


def start_menu():
    out = subprocess.run(
        ["powershell", "-NoProfile", "-Command",
         "[Console]::OutputEncoding=[Text.Encoding]::UTF8; "
         "Get-StartApps | ConvertTo-Json"],
        capture_output=True, encoding="utf-8", errors="replace",
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)).stdout
    apps = {}
    for app in json.loads(out or "[]"):
        name = " ".join(re.sub(r"[^a-z0-9]+", " ", app["Name"].lower()).split())
        if name and "uninstall" not in name:
            apps[name] = app["AppID"]
    return apps


def launch(app_id):
    subprocess.Popen(["explorer.exe", "shell:AppsFolder\\" + app_id])


def commands():
    apps = start_menu()
    found = {}
    for name, app_id in apps.items():
        short = re.sub(r"^(google|microsoft) ", "", name)  # "open chrome"
        for spoken in (name, short):
            found[f"open {spoken}"] = lambda i=app_id: launch(i)

    for phrase in ("open mail", "open mails", "open my mails",
                   "open mails for me"):
        found[phrase] = lambda: webbrowser.open("https://mail.google.com")

    omen = next((i for n, i in apps.items() if "omen" in n), None)
    if omen:
        for phrase in ("turn on gaming mode", "gaming mode on"):
            found[phrase] = lambda: launch(omen)
    else:
        print("OMEN Gaming Hub not found in the Start menu.")
    print(f"Found {len(apps)} apps.")
    return found
