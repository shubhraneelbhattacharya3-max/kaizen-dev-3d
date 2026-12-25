"""Receives what you type in the HUD, and reads laptop stats."""
import json
import queue
import re
import secrets
import subprocess
import threading
import time
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import psutil
from ddgs import DDGS

typed = queue.Queue()
TOKEN = secrets.token_hex(16)  # so other web pages can't send commands


class Handler(BaseHTTPRequestHandler):
    def do_POST(self):
        raw_len = self.headers.get("Content-Length", "0")
        try:
            length = int(raw_len)
        except (TypeError, ValueError):
            self.send_response(400)
            self.end_headers()
            return
        if length < 0:
            self.send_response(400)
            self.end_headers()
            return
        size = min(length, 2000)
        token, _, text = self.rfile.read(size).decode(
            "utf-8", "replace").partition("\n")
        if secrets.compare_digest(token.encode(), TOKEN.encode()) and text.strip():
            typed.put(text.strip())
        self.send_response(204)
        self.end_headers()

    def log_message(self, *args):
        pass


def run(command):
    return subprocess.run(
        command, capture_output=True, text=True, errors="replace", timeout=4,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)).stdout


def read_gpu():
    """NVIDIA load, temperature and memory. Empty if it can't be read."""
    try:
        line = run(["nvidia-smi", "--format=csv,noheader,nounits",
                    "--query-gpu=utilization.gpu,temperature.gpu,"
                    "memory.used,memory.total"]).strip().splitlines()[0]
        load, temp, used, total = [float(x) for x in line.split(",")]
    except Exception:
        return {}
    return {"gpu": load, "gputemp": round(temp),
            "vram": f"{used / 1024:.1f} / {total / 1024:.1f} GB"}


def read_plan():
    """The Windows power plan (this is not the OMEN Gaming Hub mode)."""
    try:
        found = re.search(r"\((.+)\)", run(["powercfg", "/getactivescheme"]))
        return found[1] if found else ""
    except Exception:
        return ""


def read_weather():
    try:
        with urllib.request.urlopen(
                "https://api.open-meteo.com/v1/forecast?latitude=22.57"
                "&longitude=88.36&current=temperature_2m&timezone=auto",
                timeout=8) as reply:
            now = json.load(reply)["current"]
        return (f"Kolkata {round(now['temperature_2m'])} \u00b0C "
                f"at {now['time'][-5:]}")
    except Exception as error:
        print("Weather error:", type(error).__name__)
        return ""


def start(state, lock=None):
    """Starts the listener and stats; returns the HUD's address suffix."""
    state_lock = lock or threading.Lock()
    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()

    # create the keys first, so later updates never resize the dict mid-save
    with state_lock:
        state.update(stats={}, news=[], weather="")

    def stats():
        last, plan, gpu, count = None, "", {}, 0
        while True:
            try:
                battery = psutil.sensors_battery()
                net, now = psutil.net_io_counters(), time.time()
                speed = "-"
                if last and now > last[2]:
                    down = (net.bytes_recv - last[0]) / (now - last[2]) / 1024
                    up = (net.bytes_sent - last[1]) / (now - last[2]) / 1024
                    speed = f"down {down:,.0f}  up {up:,.0f} KB/s"
                last = (net.bytes_recv, net.bytes_sent, now)
                with state_lock:
                    hud_visible = bool(state.get("hud"))
                if hud_visible:  # only while the dashboard is showing
                    gpu = read_gpu()
                    if count % 5 == 0:
                        plan = read_plan()
                    count += 1
                snapshot = {
                    "cpu": psutil.cpu_percent(),
                    "ram": psutil.virtual_memory().percent,
                    "disk": psutil.disk_usage("C:\\").percent,
                    "battery": battery.percent if battery else None,
                    "charging": bool(battery and battery.power_plugged),
                    "net": speed, "plan": plan, **gpu}
                with state_lock:
                    state["stats"] = snapshot
            except Exception as error:
                print("Stats error:", type(error).__name__)
            time.sleep(2)

    threading.Thread(target=stats, daemon=True).start()

    def weather():
        while True:
            latest = read_weather()
            with state_lock:
                state["weather"] = latest or state["weather"] \
                    or "Weather unavailable"
                ok = "Kolkata" in state["weather"]
            time.sleep(600 if ok else 60)

    threading.Thread(target=weather, daemon=True).start()

    def headlines():
        while True:
            news = []
            for topic in ("world", "stock market India", "gaming", "technology"):
                try:
                    news += [f"{topic.upper()}: {r['title']}" for r in
                             DDGS(timeout=8).news(topic, max_results=2)]
                except Exception as error:
                    print("Headline error:", type(error).__name__)
            with state_lock:
                state["news"] = news
            time.sleep(600)

    threading.Thread(target=headlines, daemon=True).start()
    return f"#{server.server_port}:{TOKEN}"
