"""Read-only health diagnostics for MARK-LVIII / JARVIS."""

from __future__ import annotations

import importlib.util
import json
import json
import platform
import shutil
import sys
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent

_MODULES = {
    "psutil": "system telemetry and process inspection",
    "PySide6": "desktop HUD",
    "pyautogui": "desktop mouse and keyboard control",
    "pyperclip": "clipboard integration",
    "pyaudio": "microphone and speaker audio",
    "sounddevice": "alternative audio device access",
    "google.genai": "Gemini Live API",
    "cryptography": "secure remote dashboard TLS",
    "playwright": "browser automation",
    "comtypes": "Windows audio endpoint integration",
    "pycaw": "Windows master-volume control",
    "win32gui": "native Windows window management",
}


def _module_available(name: str) -> bool:
    try:
        return importlib.util.find_spec(name) is not None
    except (ImportError, ValueError, ModuleNotFoundError):
        return False


def _windows_version() -> dict:
    if platform.system() != "Windows":
        return {"family": platform.system(), "supported_target": False}
    try:
        build = int(sys.getwindowsversion().build)
        family = "Windows 11" if build >= 22000 else "Windows 10" if build >= 10240 else "Older Windows"
        return {
            "family": family,
            "build": build,
            "supported_target": build >= 10240,
        }
    except Exception:
        return {
            "family": platform.release(),
            "supported_target": False,
            "note": "Could not verify the Windows build number.",
        }


_COMPROMISED_TLS_SHA256 = {
    "60cf6eb16c2f234041d03b85e8315d521486463facbbe824b7e0d985a3f1b654",
}


def _tls_status(cert_dir: Path, crypto_available: bool) -> dict:
    key_path = cert_dir / "jarvis.key"
    cert_path = cert_dir / "jarvis.crt"
    present = key_path.is_file() and cert_path.is_file()
    result = {"present": present, "valid": False, "fingerprint": None, "compromised": False}
    if not present or not crypto_available:
        return result
    try:
        from cryptography import x509
        from cryptography.hazmat.primitives import hashes, serialization
        cert = x509.load_pem_x509_certificate(cert_path.read_bytes())
        key = serialization.load_pem_private_key(key_path.read_bytes(), password=None)
        if cert.public_key().public_numbers() != key.public_key().public_numbers():
            return result
        fingerprint = cert.fingerprint(hashes.SHA256()).hex()
        result["fingerprint"] = ":".join(
            fingerprint[i:i + 2].upper() for i in range(0, len(fingerprint), 2)
        )
        result["compromised"] = fingerprint in _COMPROMISED_TLS_SHA256
        result["valid"] = not result["compromised"]
    except Exception:
        pass
    return result


def run_diagnostics() -> dict:
    """Collect a read-only snapshot; never prints or returns secret values."""
    modules = {name: _module_available(name) for name in _MODULES}
    commands = {
        name: shutil.which(name) is not None
        for name in ("ffmpeg", "ffprobe", "yt-dlp", "code", "powershell", "pwsh")
    }

    api_path = BASE_DIR / "config" / "api_keys.json"
    cert_dir = BASE_DIR / "config" / "certs"
    tls = _tls_status(cert_dir, modules["cryptography"])
    try:
        api_config_present = api_path.is_file() and api_path.stat().st_size > 0
    except OSError:
        api_config_present = False

    python_ok = sys.version_info >= (3, 11)
    windows = _windows_version()
    audio_available = modules["pyaudio"] or modules["sounddevice"]

    warnings = []
    if not python_ok:
        warnings.append("Python 3.11 or newer is recommended.")
    if not modules["PySide6"]:
        warnings.append("PySide6 is missing; the desktop HUD cannot start.")
    if not modules["psutil"]:
        warnings.append("psutil is missing; system telemetry and process inspection are limited.")
    if not modules["pyautogui"]:
        warnings.append("pyautogui is missing; direct desktop control is unavailable.")
    if not audio_available:
        warnings.append("No supported audio backend (PyAudio or sounddevice) was detected.")
    if not modules["cryptography"]:
        warnings.append("cryptography is missing; secure remote dashboard TLS cannot be generated.")
    if tls["compromised"]:
        warnings.append("The known historically published TLS certificate was detected; restart MARK to rotate it.")
    elif tls["present"] and not tls["valid"]:
        warnings.append("The local TLS certificate pair is invalid or does not match; remote control should remain disabled.")
    if platform.system() == "Windows" and not windows["supported_target"]:
        warnings.append("This Windows build is outside the verified Windows 10/11 target.")
    if not api_config_present:
        warnings.append("The local API-key configuration file was not found; no key value was inspected.")

    return {
        "application": "MARK-LVIII",
        "python": {
            "version": platform.python_version(),
            "compatible": python_ok,
            "executable_architecture": (
                platform.architecture()[0] if platform.architecture() else "unknown"
            ),
        },
        "operating_system": {
            "platform": platform.platform(),
            "windows": windows,
        },
        "capabilities": {
            "modules": modules,
            "commands": commands,
            "audio_backend_available": audio_available,
            "api_config_present": api_config_present,
            "remote_tls_pair_present": tls["present"],
            "remote_tls_pair_valid": tls["valid"],
            "remote_tls_fingerprint": tls["fingerprint"],
            "remote_tls_pair_compromised": tls["compromised"],
        },
        "readiness": {
            "desktop_hud": modules["PySide6"],
            "desktop_control": modules["pyautogui"],
            "system_telemetry": modules["psutil"],
            "voice_io": audio_available,
            "browser_automation": modules["playwright"],
            "remote_dashboard_tls": modules["cryptography"] and tls["valid"],
        },
        "warnings": warnings,
    }


def diagnostics(parameters: dict, player=None, speak=None) -> str:
    report = run_diagnostics()
    return json.dumps(report, ensure_ascii=False, indent=2)


TOOL = {
    "name": "diagnostics",
    "description": (
        "Run a read-only MARK-LVIII health check. Reports Windows version/build, "
        "Python compatibility, required/optional modules, audio backends, browser "
        "automation, command-line tools, API-config presence and remote TLS readiness. "
        "Never reveals API keys or modifies the computer."
    ),
    "parameters": {
        "type": "OBJECT",
        "properties": {},
    },
    "handler": diagnostics,
    "tier": "core",
    "brief": "Read-only app, OS, dependency and feature readiness diagnostics.",
}
