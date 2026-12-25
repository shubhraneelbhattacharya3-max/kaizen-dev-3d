"""Gaming mode: opens OMEN Gaming Hub and clicks the performance buttons."""
import ctypes
import time
from ctypes import wintypes

import apps

# Positions as fractions of the maximised window (from your screenshot)
PERFORMANCE_TAB = (0.067, 0.104)
BALANCED = (0.565, 0.513)
PERFORMANCE = (0.615, 0.513)


def click(spot, area):
    x = area.left + int(spot[0] * (area.right - area.left))
    y = area.top + int(spot[1] * (area.bottom - area.top))
    user32 = ctypes.windll.user32
    user32.SetCursorPos(x, y)
    time.sleep(0.1)
    user32.mouse_event(0x0002, 0, 0, 0, 0)
    user32.mouse_event(0x0004, 0, 0, 0, 0)


def set_mode(button):
    user32 = ctypes.windll.user32
    user32.SetProcessDPIAware()
    user32.FindWindowW.restype = wintypes.HWND
    user32.GetForegroundWindow.restype = wintypes.HWND
    app_id = next((i for n, i in apps.start_menu().items()
                   if "omen" in n and "hub" in n), None)
    if not app_id:
        print("OMEN Gaming Hub not found.")
        return False
    already_open = bool(user32.FindWindowW(None, "OMEN Gaming Hub"))
    apps.launch(app_id)
    for _ in range(75):  # wait up to 15 seconds for the window
        time.sleep(0.2)
        window = user32.FindWindowW(None, "OMEN Gaming Hub")
        if window:
            break
    else:
        print("Gaming Hub window did not appear.")
        return False
    user32.ShowWindow(wintypes.HWND(window), 3)  # maximise
    user32.SetForegroundWindow(wintypes.HWND(window))
    time.sleep(1 if already_open else 3.5)  # let it finish loading
    area = wintypes.RECT()
    user32.SystemParametersInfoW(0x30, 0, ctypes.byref(area), 0)
    for spot in (PERFORMANCE_TAB, button):
        # never click unless Gaming Hub is really in front
        if user32.GetForegroundWindow() != window:
            print("Gaming Hub is not in front, so I did not click.")
            return False
        click(spot, area)
        time.sleep(1)
    return True
