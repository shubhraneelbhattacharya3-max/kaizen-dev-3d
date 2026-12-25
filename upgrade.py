"""Changes Kaizen's own code or screen when you ask, after you say yes."""
import json
import shutil

import brain
import repair
import security

FILES = repair.FILES + ["hud.html"]


def upgrade(wish, show, confirm):
    if not security.SELF_EDIT:
        return repair.OFF
    folder = repair.FOLDER
    code = "\n\n".join(f"=== {n} ===\n{(folder / n).read_text(encoding='utf-8')}"
                       for n in FILES)
    idea = json.loads(brain.gemini([{"text":
        "You maintain this Windows voice assistant and its HTML screen. Make "
        "the change the user asks for with small, safe edits. Never remove "
        "confirmations, delete user files, download or run code, or send "
        'data anywhere new. Reply as JSON: {"explanation": "one or two '
        'sentences", "edits": [{"file": "", "old": "exact text appearing '
        'once", "new": ""}]}. Use an empty list if you cannot do it.\n'
        f"Request: {wish}\n\n{code}"}], as_json=True, model=brain.THINK_MODEL))
    changed = {}
    for edit in idea.get("edits") or []:
        name, old, new = edit.get("file"), edit.get("old"), edit.get("new")
        if name not in FILES or not old or new is None:
            return "I couldn't build that safely, so I changed nothing."
        text = changed.get(name) or (folder / name).read_text(encoding="utf-8")
        if text.count(old) != 1:
            return "My edit didn't match the code, so I changed nothing."
        changed[name] = text.replace(old, new)
    if not changed:
        return "I couldn't work that out. " + idea.get("explanation", "")
    for name, text in changed.items():
        if name.endswith(".py"):
            try:
                compile(text, name, "exec")
            except SyntaxError:
                return "My code had a mistake, so I changed nothing."
    show("Proposed upgrade", idea.get("explanation", "") + "\n\n" + "\n\n".join(
        f"--- {e['file']}\nOLD:\n{e['old']}\nNEW:\n{e['new']}"
        for e in idea["edits"]))
    if not confirm(idea.get("explanation", "") + " Say yes to install it."):
        return "Okay, I changed nothing."
    repair.BACKUP.mkdir(exist_ok=True)
    for name, text in changed.items():
        shutil.copy(folder / name, repair.BACKUP / name)
        (folder / name).write_text(text, encoding="utf-8")
    (repair.BACKUP / "last.txt").write_text("\n".join(changed))
    return "Installed. Say restart yourself to use it."
