"""Natural voice that starts after the first sentence, not the whole reply."""
import asyncio
import ctypes
import hashlib
import os
import random
import re
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor

import edge_tts
import win32com.client

VOICES = {"andrew": "en-US-AndrewMultilingualNeural",  # most human, smooth
          "brian": "en-US-BrianMultilingualNeural",    # relaxed
          "ryan": "en-GB-RyanNeural",                  # British male
          "thomas": "en-GB-ThomasNeural",              # British, calm
          "friday": "en-IE-EmilyNeural"}               # Irish female
BENGALI = "bn-IN-BashkarNeural"
chosen = "andrew"
LINES = {
    "Yes?": ["Yeah boss?", "Go on, boss.", "I'm all ears, boss."],
    "Let me think.": ["Hmm, gimme a sec.", "Good one. Let me cook."],
    "Saved.": ["Got it, locked in.", "Noted, boss."],
    "Goodbye.": ["Later, boss.", "Catch you soon."],
    "Going to sleep.": ["Alright, I'm gonna nap.", "Cool, wake me if you need me."],
}
backup = win32com.client.Dispatch("SAPI.SpVoice")
maker = ThreadPoolExecutor(max_workers=2)


def make(text):
    """Creates (or reuses) the audio file for one sentence."""
    bengali = any("\u0980" <= ch <= "\u09ff" for ch in text)
    voice = BENGALI if bengali else VOICES[chosen]
    name = hashlib.md5(f"{voice}|{text}".encode()).hexdigest()
    path = os.path.join(tempfile.gettempdir(), f"kz-{name}.mp3")
    if not os.path.exists(path):
        talk = edge_tts.Communicate(text, voice, rate="+3%")
        asyncio.run(asyncio.wait_for(talk.save(path + ".part"), 8))
        os.replace(path + ".part", path)
    return path


def play(path, interrupted=None):
    """Plays a clip. Returns False if you told him to stop."""
    send = ctypes.windll.winmm.mciSendStringW
    send("close kv", None, 0, None)
    if send(f'open "{path}" type mpegvideo alias kv', None, 0, None):
        raise RuntimeError("could not play audio")
    send("play kv", None, 0, None)
    mode = ctypes.create_unicode_buffer(32)
    finished = True
    while True:
        send("status kv mode", mode, 32, None)
        if mode.value != "playing":
            break
        if interrupted and interrupted(current):
            finished = False
            break
        time.sleep(0.05)
    send("close kv", None, 0, None)
    return finished


def speak(text, on_sentence=None, interrupted=None):
    global current
    text = random.choice(LINES.get(text, [text]))
    parts = [p for p in re.split(r"(?<=[.!?।])\s+", text.strip()) if p]
    if len(parts) > 2:  # first sentence fast, the rest in one natural flow
        parts = [parts[0], " ".join(parts[1:])]
    jobs = [maker.submit(make, part) for part in parts]
    for i, job in enumerate(jobs):
        current = parts[i]
        if on_sentence:
            shown = " ".join(parts[:i + 1])
        try:
            path = job.result()
            if on_sentence:  # text appears exactly as the voice starts
                on_sentence(shown)
            if not play(path, interrupted):
                return False
        except Exception as error:
            print("Natural voice failed:", error)
            if on_sentence:
                on_sentence(shown)
            backup.Speak(parts[i])
    return True


current = ""
