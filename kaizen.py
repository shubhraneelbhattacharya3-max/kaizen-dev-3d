"""Kaizen starter for Windows. Say "kaizen wake up" to begin."""
import array
import collections
import ctypes
import datetime
import difflib
import json
import os
import queue
import re
import subprocess
import sys
import traceback
import tempfile
import threading
import time
import urllib.parse
import urllib.request
import webbrowser
import winsound
from pathlib import Path

import numpy as np
import sounddevice as sd
from faster_whisper import WhisperModel

import analyst
import apps
import brain
import control
import gaming
import repair
import panel
import scan
import security
import upgrade
import voice

HUD = (Path(__file__).parent / "hud.html").resolve().as_uri()
# Your city's coordinates (Kolkata)
LATITUDE, LONGITUDE = 22.57, 88.36
WEATHER = ["what is the weather", "what is the weather outside",
           "what's the weather", "what's the weather outside",
           "how is the weather", "how is the weather outside"]
ASK = ["research", "i have a question"]
EDGE_PATHS = [
    r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
    r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
]

# Add your own commands here: "what you say": what it does
COMMANDS = {
    "open youtube": lambda: webbrowser.open("https://youtube.com"),
    "open google": lambda: webbrowser.open("https://google.com"),
    "open notepad": lambda: subprocess.Popen("notepad.exe"),
    "open calculator": lambda: subprocess.Popen("calc.exe"),
    "open files": lambda: os.startfile(os.path.expanduser("~")),
    "volume up": lambda: press(0xAF, 5),
    "volume down": lambda: press(0xAE, 5),
    "mute": lambda: press(0xAD),
    "play music": lambda: press(0xB3),
    "pause music": lambda: press(0xB3),
    "turn on gaming mode": lambda: gaming.set_mode(gaming.PERFORMANCE),
    "gaming mode on": lambda: gaming.set_mode(gaming.PERFORMANCE),
    "turn off gaming mode": lambda: gaming.set_mode(gaming.BALANCED),
    "gaming mode off": lambda: gaming.set_mode(gaming.BALANCED),
    "lock laptop": lambda: ctypes.windll.user32.LockWorkStation(),
}
WAKE = ["kaizen wake up", "kai zen wake up"]
PHRASES = list(COMMANDS) + WAKE + WEATHER + ASK + ["what time is it",
                            "go to sleep", "shut down kaizen",
                                   "shut down kai zen", "[unk]"]

audio = queue.Queue()
heard_levels = collections.deque(maxlen=40)
hud_process = None
last_report = None
last_scan = None
awake_until = 0  # 0 means asleep
hud_state = {"mode": "ONLINE", "log": [], "question": "", "answer": "", "level": 0,
             "history": [], "task": None, "muted": False}
state_lock = threading.Lock()


def update(mode=None, event=None, question=None, answer=None, level=0):
    """Tell the HUD what is happening right now."""
    with state_lock:
        if mode:
            hud_state["mode"] = mode
        if event:
            hud_state["log"] = (hud_state["log"] + [event])[-10:]
        if question is not None:
            hud_state["question"] = question
        if answer is not None:
            hud_state["answer"] = answer
        hud_state["level"] = level
        if hud_process and hud_process.poll() is not None:
            hud_state["hud"] = False  # you closed the dashboard yourself
        payload = json.dumps(hud_state)
    try:
        temp = Path(__file__).parent / "state.tmp"
        temp.write_text(f"apply({payload})", encoding="utf-8")
        os.replace(temp, temp.with_name("state.js"))
    except OSError:
        pass  # the HUD was reading it; the next update will land


def remember_line(who, text):
    """The conversation shown on the dashboard (not saved to disk)."""
    if text:
        hud_state["history"] = (hud_state["history"] + [[who, text]])[-12:]


def rest():
    """Back to the quiet look once a request is finished."""
    update("ONLINE" if awake_until else "ASLEEP")


def set_mic(text):
    """The dashboard's microphone button."""
    if text not in ("mic off", "mic on"):
        return False
    hud_state["muted"] = text == "mic off"
    update(event="microphone paused" if hud_state["muted"] else "microphone on")
    return True


def show_task(steps, done=0, failed=False):
    """Live progress for the steps of a request."""
    if not steps:
        return
    rows = []
    for i, step in enumerate(steps):
        status = "done" if i < done else "waiting"
        if i == done:
            status = "failed" if failed else "running"
        name = f"{step.get('do', '')} {str(step.get('value', ''))[:28]}"
        rows.append({"name": name.replace("_", " "), "status": status})
    hud_state["task"] = {"steps": rows}
    update()


def press(key, times=1):
    for _ in range(times):
        ctypes.windll.user32.keybd_event(key, 0, 0, 0)
        ctypes.windll.user32.keybd_event(key, 0, 2, 0)


def stop_listener():
    """Returns a check that is true once you say stop or press Esc."""
    heard, state = collections.deque(maxlen=8), {"checked": time.time()}

    def check(speaking):
        if ctypes.windll.user32.GetAsyncKeyState(0x1B) & 0x8000:
            return True
        if not panel.typed.empty() and panel.typed.queue[0].lower() == "stop":
            panel.typed.get()
            return True
        while not audio.empty():
            heard.append(audio.get())
        # don't let him stop himself when his own sentence says "stop"
        if whisper is None or "stop" in speaking.lower() or len(heard) < 3 \
                or time.time() - state["checked"] < 0.4:
            return False
        state["checked"] = time.time()
        if "stop" in transcribe(whisper, b"".join(heard)).split():
            heard.clear()
            return True
        return False

    return check


def say(text):
    security.private("Kaizen:", text)
    synced = bool(text) and hud_state["answer"] == text
    if synced:  # hold the text back until the voice is ready
        update(answer="")
    hud_state["speaking"] = True
    update()
    finished = voice.speak(
        text, (lambda shown: update(answer=shown)) if synced else None,
        stop_listener())
    hud_state["speaking"] = False
    remember_line("kaizen", text)
    update()
    if finished is False:
        print("Stopped.")
        update(event="stopped")
    while not audio.empty():  # so Kaizen doesn't hear itself
        audio.get()


def show_panel(name, text="", **details):
    """Shows a report inside Kaizen's own screen."""
    if hud_process is None:
        show_hud()
    hud_state["scan"] = {"name": name, "text": text, "stage": "done", **details}
    update()


def greeting():
    hour = datetime.datetime.now().hour
    part = "morning" if 4 <= hour < 12 else "afternoon" if hour < 17 else "evening"
    return f"Good {part}, boss. All systems online. What's the plan?"


def weather():
    url = ("https://api.open-meteo.com/v1/forecast"
           f"?latitude={LATITUDE}&longitude={LONGITUDE}"
           "&current=temperature_2m,apparent_temperature,precipitation")
    try:
        with urllib.request.urlopen(url, timeout=8) as r:
            now = json.load(r)["current"]
    except Exception as e:
        print("Weather error:", type(e).__name__)
        return "I couldn't get the weather. Check the internet."
    rain = "It's raining." if now["precipitation"] > 0 else "No rain right now."
    return (f"It's {round(now['temperature_2m'])} degrees, feels like "
            f"{round(now['apparent_temperature'])}. {rain}")


def go_quiet():
    """Stops acting on speech until you call Kaizen again."""
    global awake_until
    awake_until = 0
    update("ASLEEP", "say kaizen to continue")


def stay_awake():
    global awake_until
    awake_until = time.time() + security.AWAKE_SECONDS


def listen(start_wait=None, keyboard=False):
    """Waits for speech, returns it once you pause. None if nobody speaks."""
    chunks, quiet, waited, previous = [], 0, 0, b""
    while True:  # each chunk is a quarter second
        if keyboard and not chunks and not panel.typed.empty():
            return None  # something was typed in the HUD
        if awake_until and time.time() > awake_until and not chunks:
            go_quiet()
        chunk = audio.get(timeout=5)  # no audio means the mic dropped
        samples = array.array("h", chunk)
        volume = (sum(x * x for x in samples) / len(samples)) ** 0.5
        heard_levels.append(volume)
        # background level, so a playing video does not count as your voice
        floor = sorted(heard_levels)[len(heard_levels) // 5]
        loud = volume > max(300, floor * 2.5)
        update(level=min(volume / 4000, 1))
        if not chunks and not loud:
            previous = chunk
            waited += 1
            if start_wait and waited >= start_wait * 4:
                return None
            continue
        if not chunks:
            if awake_until and not hud_state["muted"]:
                update("LISTENING")
            chunks.append(previous)  # keep the first syllable
        chunks.append(chunk)
        quiet = 0 if loud else quiet + 1
        if quiet >= 2 or len(chunks) >= 40:
            return b"".join(chunks)


def transcribe(model, pcm):
    sound = np.frombuffer(pcm, np.int16).astype(np.float32) / 32768
    parts, _ = model.transcribe(
        sound, language="en", beam_size=1, vad_filter=True,
        condition_on_previous_text=False,
        initial_prompt="Kaizen, wake up. Open WhatsApp. Turn on gaming mode.")
    text = " ".join(p.text for p in parts).lower()
    return " ".join(re.sub(r"[^a-z0-9' ]+", " ", text).split())


def is_wake(text):
    words = text.split()
    joined = words + [a + b for a, b in zip(words, words[1:])]
    named = any(difflib.SequenceMatcher(None, w, "kaizen").ratio() >= 0.6
                for w in joined)
    return named and "wake" in text


def save_report(question, answer, results):
    global last_report
    last_report = brain.save_report(question, answer, results)
    update(event="report saved. say: open report")


def research(recording=None):
    global last_report
    if hud_process is None:
        show_hud()
    if recording is None:
        update("READY", question="", answer="")
        say("Yes?")
        update("LISTENING", "microphone open")
        recording = listen(start_wait=5)
    if recording is None:
        update("ONLINE", "no question heard")
        say("I didn't hear a question.")
        return
    start = time.time()
    try:
        question, answer, results = brain.ask(
            recording, lambda mode, event, question=None:
            update(mode, event, question))
    except Exception as error:
        print("Research error:", type(error).__name__)
        update("ERROR", type(error).__name__[:60])
        say("Research failed. Check the window.")
        return
    seconds = f"answered in {time.time() - start:.1f}s"
    security.private(seconds, "|", question, "|", answer)
    print(seconds)
    update("ANSWER", seconds, question, answer)
    last_report = None
    threading.Thread(target=save_report, args=(question, answer, results),
                     daemon=True).start()
    say(answer)


def show_hud():
    global hud_process
    if hud_process and hud_process.poll() is None:
        return
    hud_state["hud"], hud_state["photo"] = True, ""
    update("ONLINE", "system online", "", "")
    # A tiny mouse move dismisses the black screensaver
    ctypes.windll.user32.mouse_event(0x0001, 20, 20, 0, 0)
    edge = next((p for p in EDGE_PATHS if os.path.exists(p)), None)
    if edge is None:
        webbrowser.open(HUD)
        return
    profile = os.path.join(tempfile.gettempdir(), "kaizen-edge")
    hud_process = subprocess.Popen([
        edge, f"--app={HUD}", "--start-fullscreen", "--no-first-run",
        f"--user-data-dir={profile}"])


def hide_hud():
    global hud_process
    if hud_process:
        hud_process.terminate()
        hud_process = None
    hud_state["hud"] = False  # the corner orb takes over
    update()


def load_model(name, **options):
    """Uses the downloaded copy first, so it starts even before Wi-Fi does."""
    try:
        return WhisperModel(name, local_files_only=True, **options)
    except Exception:
        return WhisperModel(name, **options)


def load_whisper():
    """Uses the NVIDIA graphics card when possible, which is much faster."""
    for folder in Path(np.__file__).parent.parent.glob("nvidia/*/bin"):
        os.add_dll_directory(str(folder))
        os.environ["PATH"] = str(folder) + os.pathsep + os.environ["PATH"]
    try:
        model = load_model("large-v3-turbo", device="cuda",
                           compute_type="int8_float16")
        list(model.transcribe(np.zeros(16000, np.float32))[0])  # test run
        print("Whisper is running on the graphics card.")
    except Exception as error:
        print("Graphics card not used, using the faster small model:", error)
        model = load_model("base.en", device="cpu", compute_type="int8")
    return model


def confirm(question):
    """Only a clear, fresh answer counts. Silence or anything else is no."""
    while not panel.typed.empty():
        panel.typed.get()  # nothing typed earlier can answer this
    stay_awake()  # don't doze off while waiting for your answer
    update(answer=question)
    say(question)
    if hud_state["muted"]:  # paused mic: only a typed answer counts
        deadline = time.time() + 20
        while panel.typed.empty() and time.time() < deadline:
            time.sleep(0.1)
        if panel.typed.empty():
            return False
        return panel.typed.get().lower().strip(" .!") in security.TYPED_YES
    reply = listen(start_wait=6, keyboard=True)
    if reply is None:  # typed, or nobody spoke
        if panel.typed.empty():
            return False
        return panel.typed.get().lower().strip(" .!") in security.TYPED_YES
    return transcribe(whisper, reply) in security.YES


def use_chrome():
    """Makes every link open in Chrome instead of the default browser."""
    for variable in ("ProgramFiles", "ProgramFiles(x86)", "LOCALAPPDATA"):
        path = os.path.join(os.environ.get(variable, ""),
                            r"Google\Chrome\Application\chrome.exe")
        if os.path.exists(path):
            webbrowser.register("chrome", None,
                                webbrowser.BackgroundBrowser(path),
                                preferred=True)
            return
    print("Chrome not found; using the default browser.")


def tidy(text):
    """Drops filler such as 'can you' and 'on chrome'."""
    text = re.sub(r"^(can you |could you |please )+", "", text)
    return re.sub(r"( on (this |my )?(google )?chrome( dev| tab| browser)?"
                  r"| for me| please)+$", "", text)


def tap(*keys):
    hide_hud()
    time.sleep(0.2)
    control.press(*keys)


def quick(text):
    """Common requests handled on the laptop, with no AI delay."""
    if re.fullmatch(r"(go )?back( to)?( my| the)? ?(previous|last)? ?"
                    r"(screen|window|app)", text):
        if hud_process:
            hide_hud()  # your previous window is right underneath
        else:
            control.press(0x12, 0x09)  # alt tab
    elif re.fullmatch(r"(pause|resume)( the| this)?( video| music)?|stop( the| this)? (video|music)|"
                      r"play( the| this)? (video|music)", text):
        tap(0xB3)
    elif re.fullmatch(r"scroll (down|up)", text):
        tap(0x22 if "down" in text else 0x21)
    elif re.fullmatch(r"close( this| the)? tab", text):
        tap(0x11, 0x57)
    elif re.fullmatch(r"(open )?(a )?new tab", text):
        tap(0x11, 0x54)
    elif re.fullmatch(r"(turn on |switch to |enable )?(the )?performance mode",
                      text):
        hide_hud()
        gaming.set_mode(gaming.PERFORMANCE)
    else:
        found = re.fullmatch(r"search (for )?(.+) on youtube", text)
        if not found:
            return False
        hide_hud()
        control.run({"do": "youtube", "value": found[2]}, confirm)
    winsound.Beep(900, 80)
    return True


def web_answer(question):
    start = time.time()
    if hud_process is None:
        show_hud()
    hud_state["scan"] = None
    update("SEARCHING", "searching: " + question[:35], question, "")
    say("On it, boss.")
    answer, results = brain.ask_text(question, control.history[-4:])
    if answer is None:  # no screenshot unless you ask for one
        hide_hud()
        control.run({"do": "google", "value": question}, confirm)
        say("My search came up empty, so I opened it in your browser.")
        return
    update("ANSWER", f"answered in {time.time() - start:.1f}s", question, answer)
    threading.Thread(target=save_report, args=(question, answer, results),
                     daemon=True).start()
    if results:  # show the sources on Kaizen's own screen
        show_panel(question, answer + "\n\nSOURCES\n" + "\n".join(
            f"[{i}] {r['title']} - {r['href']}"
            for i, r in enumerate(results, 1)))
        update("ANSWER", answer=answer)
    say(answer)


class Log:
    """Copies everything printed into kaizen.log, for self-repair."""
    def __init__(self, screen_output):
        self.screen_output = screen_output
        path = Path(__file__).parent / "kaizen.log"
        security.rotate(path)
        self.file = open(path, "a", encoding="utf-8")

    def write(self, text):
        if self.screen_output:
            self.screen_output.write(text)
        self.file.write(security.redact(text))
        self.file.flush()

    def flush(self):
        self.file.flush()


def think(question):
    update("THINKING", "thinking hard about it", question, "")
    say("Let me think.")
    answer, report = brain.think(question, control.history[-4:])
    update("ANSWER", "full answer saved", question, answer)
    show_panel(question, report.read_text(encoding="utf-8"))
    say(answer)


def extra(text):
    """Memory, self-repair and newly installed apps."""
    global last_report
    if text.startswith("remember "):  # first, so nothing else grabs a note
        with open(brain.FOLDER / "memory.txt", "a", encoding="utf-8") as notes:
            notes.write(text[9:] + "\n")
        say("Saved.")
        return True
    if family(text):
        return True
    link = re.fullmatch(r"open link (\d+)", text)
    if link and last_scan and 0 < int(link[1]) <= len(last_scan["prices"]):
        url = str(last_scan["prices"][int(link[1]) - 1].get("url", ""))
        if not url.startswith(("https://", "http://")):
            return False
        hide_hud()
        webbrowser.open(url)
        return True
    if re.fullmatch(r"(close|hide)( the| this)? (report|scan|panel)", text):
        hud_state["scan"] = None
        update()
        return True
    if re.fullmatch(r"(open|show)( me)?( the| that)? report", text):
        if last_report is None:
            say("No report yet, boss.")
        elif last_report.name.startswith("scan-") and last_scan:
            show_panel(**last_scan)
        else:
            show_panel("Report", last_report.read_text(encoding="utf-8"))
        return True
    wish = re.match(r"(upgrade|update) (yourself|your ui|your interface|your screen)(.*)",
                    text)
    if wish:
        if not wish[3].strip():
            say("Tell me what to change, boss. Say upgrade yourself, then "
                "the change.")
        else:
            say("Let me work on it.")
            say(upgrade.upgrade(text, show_panel, confirm))
    elif text == "restart yourself":
        restart()
    elif re.match(r"(i want you to |now |quickly )?(scan\b|do a scan)", text):
        scan_item(text)
    elif re.match(r"(analy[sz]e|research|compare) |.*\b(trend|trends|past \w+ years|"
                  r"your opinion|what do you think about)\b", text):
        analyse(text)
    elif text == "next voice" or re.fullmatch(r"switch to (\w+)", text) \
            and text.split()[-1] in voice.VOICES:
        names = list(voice.VOICES)
        voice.chosen = names[(names.index(voice.chosen) + 1) % len(names)] \
            if text == "next voice" else text.split()[-1]
        say(f"This is the {voice.chosen} voice, boss. How do I sound?")
    elif text in ("test popup", "show a popup", "pop up"):
        hide_hud()
        hud_state["poke"] = time.time()
        update()
    elif text in ("stop popups", "quiet mode", "start popups"):
        hud_state["quiet"] = text != "start popups"
        update()
        say("Done, boss.")
    elif re.search(r"\b(news|headlines|stock|share price|latest)\b", text) \
            and not text.startswith(("open ", "fix ", "think ", "ask claude ")):
        web_answer(text)
    elif text.startswith("ask claude "):
        hide_hud()
        webbrowser.open("https://claude.ai/new?q=" +
                        urllib.parse.quote(text[11:]))
    elif re.match(r"(fix|repair|debug) (yourself|that|the problem|this)", text):
        say("Checking my code.")
        hide_hud()
        say(repair.fix(f"{text}. Recent requests: {control.history[-4:]}",
                       confirm))
    elif text in ("undo the fix", "undo the last fix", "undo fix"):
        say(repair.undo())
    elif text.startswith("think "):
        think(text[6:])
    elif text.startswith("open ") and text not in COMMANDS:
        COMMANDS.update({k: v for k, v in apps.commands().items()
                         if k not in COMMANDS})  # look for new apps
        if text not in COMMANDS:
            return False
        hide_hud()
        COMMANDS[text]()
        winsound.Beep(900, 80)
    else:
        return False
    return True


def scan_item(request):
    global last_report, last_scan
    if hud_process is None:
        show_hud()
    hud_state["scan"] = {"stage": "camera"}
    update("LISTENING", "camera on", request, "")
    say("Line it up, boss.")

    def live(left):
        hud_state["scan"] = {"stage": "aim", "count": left,
                             "photo": f"preview.jpg?{time.time()}"}
        update()

    path = scan.capture(live)
    photo = f"scan.jpg?{time.time()}"
    hud_state["scan"] = {"stage": "analysing", "photo": photo}
    update("THINKING", "analysing the picture")
    start = time.time()
    try:
        result = scan.analyse(path, request)
    except Exception:
        hud_state["scan"] = None
        update("ERROR", "scan failed")
        raise
    last_report = result.pop("report")
    last_scan = {**result, "photo": photo}
    show_panel(**{**last_scan, "name": result["name"]})
    update("ANSWER", f"scanned in {time.time() - start:.1f}s", result["name"],
           result["spoken"])
    say(result["spoken"])


def analyse(question):
    global last_report, last_scan
    if hud_process is None:
        show_hud()
    hud_state["scan"] = None
    update("SEARCHING", "deep research", question, "")
    say("On it, boss. Give me a few seconds.")
    report, last_report = analyst.analyse(
        question, lambda event: update("SEARCHING", event))
    spoken = report.pop("spoken")
    show_panel(**report)
    update("ANSWER", "report ready", question, spoken)
    say(spoken)


def restart():
    say("Restarting, boss.")
    hide_hud()
    # the new copy waits a moment so this one can close first
    subprocess.Popen([sys.executable, str(Path(__file__)), "--restart"])
    os._exit(0)


def family(text):
    """Greeting your parents, and switching language."""
    people = r"(dad|mom|mum|parents|father|mother|baba|maa|family)"
    if re.match(r"(i want you to |now )?((this is|these are) (my )?" + people +
                r"|(meet|introduce( yourself)?( to)?|say (hi|hello|namaste) to)"
                r"\b.*\b" + people + r")\b", text):
        brain.language = "bengali"
        greeting = ("নমস্কার কাকু, নমস্কার কাকিমা! আমার নাম কাইজেন। আমি "
                    "শুভ্রনীলের বানানো ডিজিটাল সহকারী, আর ওর বন্ধুও। "
                    "পড়াশোনা, খবর, রিসার্চ, ল্যাপটপের কাজ, সবেতেই আমি ওকে "
                    "সাহায্য করি। আপনাদের সাথে আলাপ হয়ে খুব ভালো লাগলো। "
                    "কেমন আছেন আপনারা?")
    elif re.search(r"(talk|speak|switch)( to me)?( in| to)? english", text):
        brain.language = "english"
        greeting = "Sure thing. Back to English."
    elif re.search(r"(talk|speak|switch)( to me)?( in| to)? (bengali|bangla)", text):
        brain.language = "bengali"
        greeting = "ঠিক আছে, এবার বাংলায় কথা বলি।"
    else:
        return False
    if hud_process is None:
        show_hud()
    update("ANSWER", "greeting", text, greeting)
    say(greeting)
    return True


def smart(request, recording):
    update("THINKING", "working out: " + request[:35], request, "")
    try:
        plan = control.plan(request)
        steps = plan.get("steps") or []
        for step in steps:
            if step.get("do") == "think":
                think(str(step.get("value") or request))
                return True
            if step.get("do") == "research":
                web_answer(str(step.get("value") or request))
                return True
        # only speak the AI's reply when there is nothing left to do,
        # so it never claims something happened before it has
        reply = "" if steps else plan.get("say", "")
        update("ANSWER" if reply else "ONLINE", answer=reply)
        if reply:
            say(reply)
        if steps:
            hide_hud()
            time.sleep(0.4)
        for i, step in enumerate(steps[:5]):
            security.private("Doing:", step)
            update("EXECUTING", f"running: {step.get('do', '')}")
            show_task(steps[:5], i)
            problem = control.run(step, confirm)
            if problem:
                show_task(steps[:5], i, failed=True)
                update("ERROR")
                say(problem)
                break
        else:
            show_task(steps[:5], len(steps[:5]))
        acted = bool(reply or steps)
    except Exception as error:
        print("Command error:", type(error).__name__)
        update("ERROR")
        say("That didn't work. Check the window.")
        acted = True
    while not audio.empty():
        audio.get()
    return acted


def on_audio(data, frames, time, status):
    audio.put(bytes(data))


def only_one_copy():
    """Stops a second Kaizen from starting and talking over the first."""
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.CreateMutexW(None, False, "KaizenAssistant")
    return ctypes.get_last_error() != 183


whisper = None


def main():
    global whisper
    found = apps.commands()
    added = [p for p in found if p not in COMMANDS]
    for phrase in added:
        COMMANDS[phrase] = found[phrase]
    ctypes.windll.user32.SetProcessDPIAware()
    use_chrome()
    global HUD
    if "#" not in HUD:
        HUD += panel.start(hud_state, state_lock)
        subprocess.Popen([sys.executable,
                          str(Path(__file__).parent / "orb.py"),
                          str(os.getpid())])
    print("Loading Whisper...")
    whisper = model = whisper or load_whisper()
    global awake_until
    awake_until = 0
    hide_hud()
    with sd.RawInputStream(samplerate=16000, blocksize=4000, dtype="int16",
                           channels=1, callback=on_audio):
        print('Ready. Say "kaizen wake up".')
        say("Kaizen ready, boss.")
        while True:
            rest()
            recording = listen(keyboard=True)
            start = time.time()
            if recording is None:  # typed
                heard = panel.typed.get().lower().rstrip("?.! ")
                if set_mic(heard):
                    continue
                if is_wake(heard):
                    set_mic("mic on")
                stay_awake()
            else:
                heard = transcribe(model, recording)
                if hud_state["muted"]:  # only the wake phrase gets through
                    if not is_wake(heard):
                        continue
                    set_mic("mic on")
            if heard:
                security.private(f"Heard ({time.time() - start:.1f}s):", heard)

            if is_wake(heard):
                stay_awake()
                # "kaizen wake up, open youtube" does both in one go
                heard = heard.partition("wake up")[2].strip()
                if not heard:
                    show_hud()
                    text = greeting() if brain.language == "english" else "Yes?"
                    update("ANSWER", answer=text)
                    say(text)
                    stay_awake()
                    continue
            if re.match(r"((hey|ok|okay) )?(kaizen|kai zen) .", heard):
                stay_awake()  # calling him by name works while asleep
            if not awake_until:
                continue
            heard = re.sub(r"^((hey|ok|okay) )?(kaizen|kai zen) ", "", heard)
            heard = tidy(heard)
            if not heard or heard in ("stop", "stop it", "kaizen stop"):
                continue
            remember_line("you", heard)
            try:
                if quick(heard) or extra(heard):
                    stay_awake()
                    continue
            except Exception:
                traceback.print_exc()
                update("ERROR")
                say("That failed. Check the window.")
                continue
            if heard == "go to sleep":
                say("Going to sleep.")
                hide_hud()
                go_quiet()
                continue
            elif heard in ("shut down kaizen", "shut down kai zen"):
                say("Goodbye.")
                hide_hud()
                break
            elif heard in ASK:
                research()
            elif heard in WEATHER:
                say(weather())
            elif heard == "what time is it":
                say(datetime.datetime.now().strftime("It's %I:%M %p"))
            elif heard in COMMANDS:
                winsound.Beep(900, 80)  # quick, instead of talking first
                update("EXECUTING", "running: " + heard[:30])
                hide_hud()  # get the animation out of the way
                try:
                    COMMANDS[heard]()
                except Exception:
                    traceback.print_exc()
                    say("That failed. Check the window.")
            elif not smart(heard, recording):
                continue  # background talk does not keep him awake
            stay_awake()  # the quiet period starts after he has finished


if __name__ == "__main__":
    if "--restart" in sys.argv:
        time.sleep(3)
    sys.stdout = Log(sys.stdout)
    sys.stderr = Log(sys.stderr)
    if not only_one_copy():
        sys.exit()
    delay = 3
    while True:
        started = time.time()
        try:
            main()
            break
        except Exception as error:  # mic not ready, or lost after sleep
            print("Main loop error:", type(error).__name__)
            traceback.print_exc()
            delay = 3 if time.time() - started > 30 else min(delay * 2, 30)
            time.sleep(delay)
