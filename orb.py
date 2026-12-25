"""The small living Kaizen orb in the bottom-right corner."""
import ctypes
import json
import math
import os
import random
import sys
import time
import tkinter as tk
from pathlib import Path

STATE = Path(__file__).parent / "state.js"
COLORS = {"LISTENING": "#3cffaa", "THINKING": "#be82ff",
          "SEARCHING": "#4f9dff", "ERROR": "#ff5050", "ANSWER": "#7ce8ff",
          "EXECUTING": "#35ffd0", "ASLEEP": "#1d5f99"}
SIZE, KEY = 170, "#010203"  # KEY is the see-through colour

root = tk.Tk()
root.overrideredirect(True)
root.attributes("-topmost", True)
x = root.winfo_screenwidth() - SIZE - 16
y = root.winfo_screenheight() - SIZE - 64
root.geometry(f"{SIZE}x{SIZE}+{x}+{y}")
canvas = tk.Canvas(root, width=SIZE, height=SIZE, bg=KEY, highlightthickness=0)
canvas.pack()
if os.name == "nt":
    root.attributes("-transparentcolor", KEY)
    root.update_idletasks()
    user32 = ctypes.windll.user32
    window = user32.GetParent(root.winfo_id())
    style = user32.GetWindowLongW(window, -20)
    # click-through, never takes focus, not in the taskbar
    user32.SetWindowLongW(window, -20,
                          style | 0x80000 | 0x20 | 0x8000000 | 0x80)

state, tick, level, angle = {}, 0, 0.0, 0.0

LINES = {
    "code": ["Yo, still coding? Proud of you, boss.",
             "That bug is scared of you. Probably.",
             "Blink, sip water, then ship it."],
    "video": ["Research, right? Sure, boss. I believe you.",
              "One more video, said every human ever."],
    "study": ["Look at you being all studious. Respect.",
              "Big brain hours. I see you, boss."],
    "any": ["Yoo wassup, working a lot huh? Proud of you.",
            "Stretch those shoulders, boss. You're folding like a chair.",
            "Water break? Your brain is mostly water, just saying.",
            "Still here, still your number one fan.",
            "You've been grinding. Five minutes off won't hurt."]}
busy, last_tick, poke, last_line = 0.0, time.time(), 0, ""
next_after = 25 * 60  # first check-in after 25 minutes of real work
bubble = None


def front_window():
    """Title of the window in front, and whether it fills the screen."""
    if os.name != "nt":
        return "", False
    front = user32.GetForegroundWindow()
    title = ctypes.create_unicode_buffer(200)
    user32.GetWindowTextW(front, title, 200)
    box = (ctypes.c_long * 4)()
    user32.GetWindowRect(front, box)
    full = box[0] <= 0 and box[1] <= 0 and box[2] >= root.winfo_screenwidth() \
        and box[3] >= root.winfo_screenheight()
    return title.value.lower(), full


def idle_seconds():
    if os.name != "nt":
        return 0
    info = (ctypes.c_uint * 2)(8, 0)
    user32.GetLastInputInfo(info)
    return (ctypes.windll.kernel32.GetTickCount() - info[1]) / 1000


def popup():
    global bubble, last_line
    title = front_window()[0]
    kind = "code" if "visual studio" in title or ".py" in title else \
        "video" if "youtube" in title else \
        "study" if any(w in title for w in ("pdf", "word", "notes")) else "any"
    line = random.choice([x for x in LINES[kind] + LINES["any"] if x != last_line])
    last_line = line
    if bubble:
        bubble.destroy()
    bubble = tk.Toplevel(root)
    bubble.overrideredirect(True)
    bubble.attributes("-topmost", True)
    tk.Label(bubble, text="KAIZEN\n" + line, bg="#04202f", fg="#d8f6ff",
             font=("Segoe UI", 11), wraplength=270, justify="left",
             padx=16, pady=12, highlightthickness=2,
             highlightbackground="#2bd4ff").pack()
    bubble.update_idletasks()
    bx = root.winfo_screenwidth() - bubble.winfo_reqwidth() - 30
    by = root.winfo_screenheight() - SIZE - 74 - bubble.winfo_reqheight()
    bubble.geometry(f"+{bx}+{by}")
    if os.name == "nt":  # click-through and never steals your typing
        handle = user32.GetParent(bubble.winfo_id())
        old = user32.GetWindowLongW(handle, -20)
        user32.SetWindowLongW(handle, -20,
                              old | 0x80000 | 0x20 | 0x8000000 | 0x80)
        user32.SetLayeredWindowAttributes(handle, 0, 240, 2)
    bubble.after(8000, bubble.destroy)


def check_in():
    global busy, last_tick, next_after, poke
    now = time.time()
    gap, last_tick = now - last_tick, now
    if state.get("poke", 0) != poke:
        poke = state.get("poke", 0)
        if now - poke < 10:
            popup()
    idle = idle_seconds()
    if idle > 300:
        busy = 0  # you took a break
    elif idle < 60:
        busy += min(gap, 5)
    # never over the dashboard, a full-screen game or video, or in quiet mode
    if busy >= next_after and not state.get("quiet") and not state.get("hud") \
            and not front_window()[1]:
        popup()
        busy, next_after = 0, random.uniform(35, 60) * 60



def ring(r, start, extent, width, color):
    c = SIZE / 2
    canvas.create_arc(c - r, c - r, c + r, c + r, start=start, extent=extent,
                      style="arc", outline=color, width=width)


def draw():
    global state, tick, level, angle
    tick += 1
    if tick % 4 == 0:
        try:
            state = json.loads(STATE.read_text(encoding="utf-8")[6:-1])
        except (OSError, ValueError):
            pass
        # stop when Kaizen itself has stopped
        if len(sys.argv) > 1 and tick % 100 == 0 and not alive(int(sys.argv[1])):
            root.destroy()
            return
        root.withdraw() if state.get("hud") else root.deiconify()
    if tick % 30 == 0:
        check_in()
    mode = state.get("mode", "ONLINE")
    color = COLORS.get(mode, "#2bd4ff")
    level += (state.get("level", 0) - level) * 0.3
    angle += 9 if mode in ("THINKING", "SEARCHING") else 2.5
    canvas.delete("all")
    c = SIZE / 2
    core = 20 + 3 * math.sin(tick / 9) + level * 22  # it "breathes"
    canvas.create_oval(c - core, c - core, c + core, c + core,
                       fill="#062536", outline=color, width=2)
    canvas.create_oval(c - core / 2, c - core / 2, c + core / 2, c + core / 2,
                       fill=color, outline="")
    for i in range(3):
        ring(52, angle + i * 120, 75, 5, color)
        ring(63, -angle * 1.6 + i * 120, 40, 2, color)
    for i in range(36):
        ring(74, angle / 3 + i * 10, 3, 3 if i % 6 == 0 else 1, color)
    for i in range(3):  # orbiting particles
        a = math.radians(angle * (1.3 + i * .4) + i * 130)
        px, py = c + math.cos(a) * 41, c + math.sin(a) * 41
        canvas.create_oval(px - 2, py - 2, px + 2, py + 2, fill="white", outline="")
    canvas.create_text(c, SIZE - 5, text="KAIZEN", fill=color,
                       font=("Consolas", 8, "bold"))
    root.after(33, draw)


def alive(pid):
    import psutil
    return psutil.pid_exists(pid)


draw()
root.mainloop()
