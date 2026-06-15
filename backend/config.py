from __future__ import annotations  # PEP 604 (str | None) hints work on Python 3.9

import os
import shutil
from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    anthropic_api_key: str = ""
    database_url: str = "sqlite:///./agentforge.db"
    frontend_url: str = "http://localhost:3000"
    upload_dir: str = "uploads"

    model_config = {
        "env_file": ".env",
        "env_file_encoding": "utf-8",
        "extra": "ignore",
    }


@lru_cache()
def get_settings() -> Settings:
    return Settings()


settings = get_settings()


# ── Day 10 — Mobile build toolchain detection ────────────────────────────────
#
# Resolved once at import time. Each tool is found by, in order:
#   1. an explicit environment variable
#   2. the executable on PATH (`where`/`which`)
#   3. a known default install location on Windows
# Everything degrades to None so the rest of the app can show a friendly
# "tool not found" message instead of crashing.

_IS_WIN = os.name == "nt"


def _first_existing(paths: list[str]) -> str | None:
    for p in paths:
        if p and os.path.exists(p):
            return p
    return None


def find_flutter() -> str | None:
    """Locate the Flutter CLI launcher (flutter.bat on Windows)."""
    env = os.getenv("FLUTTER_PATH") or os.getenv("FLUTTER_SDK")
    if env:
        # Accept either the SDK root or the direct binary path.
        if os.path.isdir(env):
            candidate = os.path.join(env, "bin", "flutter.bat" if _IS_WIN else "flutter")
            if os.path.exists(candidate):
                return candidate
        elif os.path.exists(env):
            return env
    on_path = shutil.which("flutter.bat") or shutil.which("flutter")
    if on_path:
        return on_path
    return _first_existing([
        # macOS — git-clone install and Homebrew (Apple Silicon + Intel)
        os.path.expanduser("~/flutter/bin/flutter"),
        "/opt/homebrew/bin/flutter",
        "/opt/homebrew/Caskroom/flutter/latest/flutter/bin/flutter",
        "/usr/local/bin/flutter",
        # Windows fallbacks
        r"C:\flutter\bin\flutter.bat",
        r"C:\src\flutter\bin\flutter.bat",
        os.path.expanduser(r"~\flutter\bin\flutter.bat"),
    ])


def find_keytool() -> str | None:
    """Locate the JDK keytool used to create signing keystores."""
    env = os.getenv("KEYTOOL_PATH")
    if env and os.path.exists(env):
        return env
    on_path = shutil.which("keytool")
    if on_path:
        return on_path
    java_home = os.getenv("JAVA_HOME")
    candidates: list[str] = []
    if java_home:
        candidates.append(os.path.join(java_home, "bin", "keytool.exe" if _IS_WIN else "keytool"))
    # macOS — ask the system for the active JDK (Temurin etc. register here)
    if not _IS_WIN:
        try:
            import subprocess
            result = subprocess.run(
                ["/usr/libexec/java_home"], capture_output=True, text=True, timeout=5
            )
            mac_java_home = result.stdout.strip()
            if mac_java_home:
                candidates.append(os.path.join(mac_java_home, "bin", "keytool"))
        except Exception:
            pass
        # Android Studio bundles a JBR with keytool
        candidates += [
            "/Applications/Android Studio.app/Contents/jbr/Contents/Home/bin/keytool",
        ]
    candidates += [
        r"C:\Program Files\Java\jdk-17\bin\keytool.exe",
        r"C:\Program Files\Android\Android Studio\jbr\bin\keytool.exe",
        r"C:\Program Files\Android\Android Studio\jre\bin\keytool.exe",
    ]
    return _first_existing(candidates)


def find_android_sdk() -> str | None:
    env = os.getenv("ANDROID_SDK_ROOT") or os.getenv("ANDROID_HOME")
    if env and os.path.isdir(env):
        return env
    return _first_existing([
        os.path.expanduser(r"~\AppData\Local\Android\Sdk"),
        r"C:\Android\Sdk",
        os.path.expanduser("~/Android/Sdk"),
        os.path.expanduser("~/Library/Android/sdk"),
    ])


def find_adb() -> str | None:
    on_path = shutil.which("adb")
    if on_path:
        return on_path
    sdk = find_android_sdk()
    if sdk:
        candidate = os.path.join(sdk, "platform-tools", "adb.exe" if _IS_WIN else "adb")
        if os.path.exists(candidate):
            return candidate
    return None


def find_inno() -> str | None:
    """Locate the Inno Setup compiler (ISCC.exe) for building Windows installers."""
    on_path = shutil.which("iscc") or shutil.which("ISCC")
    if on_path:
        return on_path
    return _first_existing([
        r"C:\Program Files (x86)\Inno Setup 6\ISCC.exe",
        r"C:\Program Files\Inno Setup 6\ISCC.exe",
        # winget installs Inno Setup user-scope here by default
        os.path.expanduser(r"~\AppData\Local\Programs\Inno Setup 6\ISCC.exe"),
        os.path.expanduser(r"~\AppData\Local\Programs\Inno Setup 5\ISCC.exe"),
        r"C:\Program Files (x86)\Inno Setup 5\ISCC.exe",
    ])


def find_makensis() -> str | None:
    on_path = shutil.which("makensis")
    if on_path:
        return on_path
    return _first_existing([
        r"C:\Program Files (x86)\NSIS\makensis.exe",
        r"C:\Program Files\NSIS\makensis.exe",
    ])


# Repo root = parent of backend/
BASE_DIR = Path(__file__).resolve().parent.parent

FLUTTER_PATH: str | None = find_flutter()
KEYTOOL_PATH: str | None = find_keytool()
ANDROID_SDK_PATH: str | None = find_android_sdk()
ADB_PATH: str | None = find_adb()

# Desktop (.exe) build toolchain
INNO_PATH: str | None = find_inno()       # Inno Setup compiler (installer .exe)
MAKENSIS_PATH: str | None = find_makensis()  # NSIS (alternative installer)

# Where compiled mobile projects + artifacts live.
OUTPUT_BASE = Path(os.getenv("AGENTFORGE_OUTPUTS", str(BASE_DIR / "outputs"))).resolve()
KEYSTORE_DIR = Path(os.getenv("AGENTFORGE_KEYSTORES", str(BASE_DIR / "keystores"))).resolve()

OUTPUT_BASE.mkdir(parents=True, exist_ok=True)
KEYSTORE_DIR.mkdir(parents=True, exist_ok=True)
