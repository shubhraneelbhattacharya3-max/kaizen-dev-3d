"""Stand-ins for the hardware and online libraries, so tests touch nothing real."""
import ctypes
import sys
from unittest.mock import MagicMock

for name in ["sounddevice", "faster_whisper", "winsound", "win32com",
             "win32com.client", "win32cred", "edge_tts", "psutil", "ddgs",
             "cv2", "PIL", "PIL.ImageGrab", "numpy"]:
    sys.modules[name] = MagicMock()
ctypes.windll = MagicMock()  # no real key presses or clicks during tests
