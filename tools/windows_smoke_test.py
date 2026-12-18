"""Read-only smoke test to run on a real Windows 10/11 desktop.

This script does not click, type, record audio, install software or modify files.
It reports availability/counts only and never prints API keys or personal paths.
"""

from __future__ import annotations

import importlib.util
import json
import platform
import sys
from pathlib import Path


def _available(module: str) -> bool:
    try:
        return importlib.util.find_spec(module) is not None
    except (ImportError, ValueError, ModuleNotFoundError):
        return False


def run() -> dict:
    if platform.system() != "Windows":
        return {
            "supported_target": False,
            "platform": platform.platform(),
            "error": "Run this smoke test on a Windows 10 or Windows 11 desktop.",
        }

    build = int(sys.getwindowsversion().build)
    windows_name = "Windows 11" if build >= 22000 else "Windows 10" if build >= 10240 else "Older Windows"

    modules = {
        name: _available(name)
        for name in (
            "PySide6", "psutil", "pyautogui", "pygetwindow",
            "win32gui", "pyaudio", "sounddevice", "cryptography",
        )
    }

    display = None
    if modules["pyautogui"]:
        try:
            import pyautogui
            size = pyautogui.size()
            display = {"width": int(size.width), "height": int(size.height)}
        except Exception:
            display = {"available": False}

    window_count = None
    if modules["pygetwindow"]:
        try:
            import pygetwindow
            window_count = len([title for title in pygetwindow.getAllTitles() if title.strip()])
        except Exception:
            window_count = None

    audio_device_count = None
    if modules["sounddevice"]:
        try:
            import sounddevice
            audio_device_count = len(sounddevice.query_devices())
        except Exception:
            audio_device_count = None
    elif modules["pyaudio"]:
        try:
            import pyaudio
            audio = pyaudio.PyAudio()
            try:
                audio_device_count = int(audio.get_device_count())
            finally:
                audio.terminate()
        except Exception:
            audio_device_count = None

    root = Path(__file__).resolve().parents[1]
    cert_dir = root / "config" / "certs"
    tls_pair_present = (
        (cert_dir / "jarvis.key").is_file()
        and (cert_dir / "jarvis.crt").is_file()
    )

    warnings = []
    if build < 10240:
        warnings.append("Windows 10 or newer is required.")
    if sys.version_info < (3, 11):
        warnings.append("Python 3.11 or newer is recommended.")
    for module, available in modules.items():
        if not available:
            warnings.append(f"Optional/runtime module unavailable: {module}")
    if audio_device_count == 0:
        warnings.append("No audio devices were enumerated.")
    if audio_device_count is None:
        warnings.append("Audio device enumeration was unavailable.")

    return {
        "supported_target": build >= 10240 and sys.version_info >= (3, 11),
        "windows": {"name": windows_name, "build": build},
        "python": platform.python_version(),
        "modules": modules,
        "display": display,
        "visible_window_count": window_count,
        "audio_device_count": audio_device_count,
        "remote_tls_pair_present": tls_pair_present,
        "warnings": warnings,
        "note": "Read-only check only; it does not test real microphone capture, speaker playback or click automation.",
    }


if __name__ == "__main__":
    print(json.dumps(run(), ensure_ascii=False, indent=2))
