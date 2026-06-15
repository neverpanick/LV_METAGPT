"""KeystoreManager — creates and reuses Android signing keystores.

A Play Store app MUST be signed with the same keystore for every update, so a
keystore is created once per ``app_id`` and stored in ``config.KEYSTORE_DIR`` plus
the ``keystores`` DB table. Subsequent builds of the same app reuse it.

The keystore is generated with the JDK ``keytool`` resolved in config.py. If keytool
is unavailable the build can still proceed with Flutter's default debug signing —
callers decide how to degrade.
"""
from __future__ import annotations

import asyncio
import logging
import re
from pathlib import Path
from typing import Optional

from config import KEYSTORE_DIR, KEYTOOL_PATH
from db.models import Keystore

logger = logging.getLogger(__name__)

# Fixed, documented passwords. AgentForge keystores are convenience-signing for
# the user's own apps; the user is told to back the file up. Keep them simple and
# predictable so the user can always re-sign manually if needed.
_STORE_PASSWORD = "agentforge123"
_KEY_PASSWORD = "agentforge123"


def _safe_alias(app_id: str) -> str:
    """Derive a keytool-safe alias from the app id (letters/digits/_ only)."""
    alias = re.sub(r"[^A-Za-z0-9_]", "_", app_id or "app").strip("_")
    if not alias or not alias[0].isalpha():
        alias = "key_" + alias
    return alias[:48]


def _safe_dname_part(value: str, fallback: str) -> str:
    """Return a value safe inside a keytool -dname RDN. Java's X500Name treats
    , + = " \\ < > ; and newlines as special (a stray `+` joins multi-valued RDNs
    and crashes the parser), so we whitelist to letters/digits/space/.-() only."""
    cleaned = re.sub(r"[^A-Za-z0-9 .\-()]", " ", value or "")
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    return cleaned[:64] or fallback


class KeystoreInfo:
    """Plain container returned to callers — never holds an ORM session."""

    def __init__(self, app_id: str, app_name: str, keystore_path: str,
                 alias: str, store_password: str, key_password: str,
                 created: bool) -> None:
        self.app_id = app_id
        self.app_name = app_name
        self.keystore_path = keystore_path
        self.alias = alias
        self.store_password = store_password
        self.key_password = key_password
        self.created = created  # True if freshly generated this call

    def to_dict(self) -> dict:
        return {
            "app_id": self.app_id,
            "app_name": self.app_name,
            "keystore_path": self.keystore_path,
            "alias": self.alias,
            "created": self.created,
        }

    def key_properties(self) -> str:
        """Contents for android/key.properties consumed by build.gradle.

        ``storeFile`` is written as an absolute path with forward slashes so Gradle
        on Windows resolves it without backslash-escaping headaches.
        """
        store_file = str(Path(self.keystore_path)).replace("\\", "/")
        return (
            f"storePassword={self.store_password}\n"
            f"keyPassword={self.key_password}\n"
            f"keyAlias={self.alias}\n"
            f"storeFile={store_file}\n"
        )


class KeystoreManager:
    def __init__(self, db) -> None:
        self.db = db

    # ── public API ─────────────────────────────────────────────────────────---

    async def get_or_create_keystore(
        self,
        app_id: str,
        app_name: str,
    ) -> KeystoreInfo:
        """Return existing keystore info for ``app_id`` or create a brand-new one."""
        app_id = (app_id or "com.agentforge.app").strip()
        app_name = (app_name or "AgentForge App").strip()

        existing = self.db.query(Keystore).filter(Keystore.app_id == app_id).first()
        if existing and Path(existing.keystore_path).exists():
            return KeystoreInfo(
                app_id=existing.app_id,
                app_name=existing.app_name or app_name,
                keystore_path=existing.keystore_path,
                alias=existing.alias,
                store_password=existing.store_password,
                key_password=existing.key_password,
                created=False,
            )

        # No usable keystore on disk — (re)create it.
        alias = _safe_alias(app_id)
        keystore_path = KEYSTORE_DIR / f"{_safe_alias(app_id)}.jks"
        KEYSTORE_DIR.mkdir(parents=True, exist_ok=True)
        # If a stale DB row exists but file is gone, drop it so we can rewrite.
        if existing:
            self.db.delete(existing)
            self.db.commit()
        if keystore_path.exists():
            keystore_path.unlink()

        await self._run_keytool(keystore_path, alias, app_name)

        if not keystore_path.exists():
            raise RuntimeError(
                "Keystore generation failed — keytool did not produce a .jks file. "
                "Check that a JDK is installed and KEYTOOL_PATH is correct."
            )

        row = Keystore(
            app_id=app_id,
            app_name=app_name,
            keystore_path=str(keystore_path),
            alias=alias,
            store_password=_STORE_PASSWORD,
            key_password=_KEY_PASSWORD,
        )
        self.db.add(row)
        self.db.commit()

        return KeystoreInfo(
            app_id=app_id,
            app_name=app_name,
            keystore_path=str(keystore_path),
            alias=alias,
            store_password=_STORE_PASSWORD,
            key_password=_KEY_PASSWORD,
            created=True,
        )

    @staticmethod
    def get_key_properties(info: KeystoreInfo) -> str:
        return info.key_properties()

    # ── keytool invocation ───────────────────────────────────────────────────

    async def _run_keytool(self, keystore_path: Path, alias: str, app_name: str) -> None:
        if not KEYTOOL_PATH:
            raise RuntimeError(
                "keytool was not found on this machine. Install a JDK (or set "
                "JAVA_HOME / KEYTOOL_PATH) so AgentForge can sign release builds."
            )

        cn = _safe_dname_part(app_name, "AgentForge App")
        dname = f"CN={cn}, OU=AgentForge, O=AgentForge, L=City, S=State, C=US"
        cmd = [
            KEYTOOL_PATH,
            "-genkeypair", "-v",
            "-keystore", str(keystore_path),
            "-keyalg", "RSA",
            "-keysize", "2048",
            "-validity", "10000",
            "-alias", alias,
            "-dname", dname,
            "-storepass", _STORE_PASSWORD,
            "-keypass", _KEY_PASSWORD,
        ]
        logger.info("Generating keystore for alias=%s at %s", alias, keystore_path)
        proc = await asyncio.create_subprocess_exec(
            *cmd,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.STDOUT,
        )
        try:
            stdout, _ = await asyncio.wait_for(proc.communicate(), timeout=60.0)
        except asyncio.TimeoutError:
            proc.kill()
            raise RuntimeError("keytool timed out while generating the keystore.")
        if proc.returncode != 0:
            tail = (stdout or b"").decode("utf-8", errors="replace")[-400:]
            raise RuntimeError(f"keytool failed (exit {proc.returncode}): {tail}")
