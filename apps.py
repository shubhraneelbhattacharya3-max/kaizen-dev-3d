"""Lets Kaizen open any app in the Windows Start menu."""
import json
import re
import subprocess
import webbrowser


def start_menu():
    try:
        out = subprocess.run(
            ["powershell", "-NoProfile", "-Command",
             "[Console]::OutputEncoding=[Text.Encoding]::UTF8; "
             "Get-StartApps | ConvertTo-Json"],
            capture_output=True, encoding="utf-8", errors="replace", timeout=10,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)).stdout
        parsed = json.loads(out or "[]")
    except (subprocess.TimeoutExpired, OSError, json.JSONDecodeError) as error:
        print("Start menu scan error:", type(error).__name__)
        return {}
    if isinstance(parsed, dict):
        parsed = [parsed]
    if not isinstance(parsed, list):
        return {}
    apps = {}
    for app in parsed:
        if not isinstance(app, dict):
            continue
        raw_name = str(app.get("Name") or "")
        app_id = app.get("AppID")
        if not app_id:
            continue
        name = " ".join(re.sub(r"[^a-z0-9]+", " ", raw_name.lower()).split())
        if name and "uninstall" not in name:
            apps[name] = app_id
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
