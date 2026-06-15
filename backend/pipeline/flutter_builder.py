"""FlutterBuilder — actually compiles a generated Flutter app into real APK/AAB files.

Pipeline per build:
  1. materialise the generated Dart source into outputs/<project_id>/
  2. `flutter create` to scaffold a real android/ (+ web/) shell, then overlay the
     generated lib/ + pubspec.yaml on top (so the project always compiles)
  3. patch android/app/build.gradle.kts (appId, namespace, sdk versions, signing) +
     AndroidManifest.xml (label, INTERNET permission) + write android/key.properties
  4. flutter pub get  →  flutter analyze (with bounded LLM auto-fix)  →  flutter clean
  5. build the requested targets: debug APK, release APK, AAB, flutter web (preview)

Every meaningful line is forwarded to an async `emit(payload)` callback so the UI
watches the real build happen. Fail-soft: a missing Flutter SDK downgrades to a
clear error instead of crashing the pipeline.
"""
from __future__ import annotations

import asyncio
import json
import logging
import os
import re
import shutil
import time
from pathlib import Path
from typing import Awaitable, Callable, List, Optional

from config import FLUTTER_PATH, OUTPUT_BASE
from agents.base_agent import extract_json

logger = logging.getLogger(__name__)

EmitFn = Callable[[dict], Awaitable[None]]

# Generous timeouts — the FIRST android build downloads Gradle + the Android
# Gradle Plugin and can take several minutes on a cold machine.
_PUBGET_TIMEOUT = 300.0
_ANALYZE_TIMEOUT = 180.0
_BUILD_TIMEOUT = 900.0
_WEB_TIMEOUT = 600.0
_CREATE_TIMEOUT = 180.0

_MAX_FIX_ATTEMPTS = 3

# Human-readable progress mapped from raw gradle/flutter output fragments.
_PROGRESS_MARKERS = [
    ("Running Gradle task", "Running Gradle build…", 35),
    ("Running gradle task", "Running Gradle build…", 35),
    ("assembleDebug", "Assembling debug APK…", 55),
    ("assembleRelease", "Assembling release APK…", 55),
    ("bundleRelease", "Bundling release AAB…", 55),
    ("Compiling lib", "Compiling Dart code…", 25),
    ("Building with sound null safety", "Compiling Dart code…", 25),
    ("Built build", "Packaging output…", 90),
    ("✓ Built", "Build complete!", 98),
]


def _human_size(num_bytes: int) -> str:
    if num_bytes <= 0:
        return "0 B"
    units = ["B", "KB", "MB", "GB"]
    size = float(num_bytes)
    for unit in units:
        if size < 1024 or unit == "GB":
            if unit in ("B", "KB"):
                return f"{int(size)} {unit}"
            return f"{size:.1f} {unit}"
        size /= 1024
    return f"{size:.1f} GB"


def _flutter_org_and_name(app_id: str, fallback_name: str) -> tuple[str, str]:
    """Split com.company.appname → ("com.company", "appname"). Project name must be a
    valid lowercase Dart package identifier."""
    parts = [p for p in (app_id or "").split(".") if p]
    if len(parts) >= 2:
        org = ".".join(parts[:-1])
        name = parts[-1]
    else:
        org = "com.agentforge"
        name = (app_id or fallback_name or "app")
    name = re.sub(r"[^a-z0-9_]", "_", name.lower()).strip("_") or "app"
    if not name[0].isalpha():
        name = "app_" + name
    org = re.sub(r"[^A-Za-z0-9._]", "", org) or "com.agentforge"
    return org, name[:40]


class FlutterBuilder:
    BUILD_PATHS = {
        "debug_apk":   "build/app/outputs/flutter-apk/app-debug.apk",
        "release_apk": "build/app/outputs/flutter-apk/app-release.apk",
        "aab":         "build/app/outputs/bundle/release/app-release.aab",
    }

    def __init__(
        self,
        project_id: int,
        app_meta: dict,
        keystore_info=None,
        client=None,
        emit: Optional[EmitFn] = None,
        output_path: Optional[Path] = None,
    ) -> None:
        self.project_id = project_id
        self.app_meta = app_meta or {}
        self.keystore_info = keystore_info
        self.client = client
        self._emit_fn = emit
        self.output_path = Path(output_path) if output_path else (OUTPUT_BASE / str(project_id))
        self.results: dict = {}

    # ── emit helpers ───────────────────────────────────────────────────────────

    async def _emit(self, payload: dict) -> None:
        if self._emit_fn is None:
            return
        try:
            await self._emit_fn(payload)
        except Exception:
            logger.debug("flutter build emit failed", exc_info=True)

    async def _log(self, message: str, level: str = "log") -> None:
        await self._emit({"type": "build_log", "message": message, "level": level})

    async def _progress(self, build_type: str, message: str, percent: Optional[int] = None) -> None:
        await self._emit({
            "type": "build_progress",
            "build_type": build_type,
            "message": message,
            "percent": percent,
        })

    # ── subprocess runner with live streaming + progress parsing ────────────────

    async def _run(
        self,
        cmd: List[str],
        timeout: float,
        *,
        build_type: Optional[str] = None,
        echo: bool = True,
    ) -> tuple[int, str]:
        try:
            proc = await asyncio.create_subprocess_exec(
                *cmd,
                cwd=str(self.output_path),
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.STDOUT,
            )
        except FileNotFoundError as exc:
            await self._log(f"command not found: {exc}", "error")
            return -1, str(exc)
        except Exception as exc:  # noqa: BLE001
            await self._log(f"could not start command: {exc}", "error")
            return -1, str(exc)

        lines: List[str] = []
        emitted_markers: set = set()

        async def _pump() -> None:
            assert proc.stdout is not None
            while True:
                raw = await proc.stdout.readline()
                if not raw:
                    break
                line = raw.decode("utf-8", errors="replace").rstrip("\r\n")
                lines.append(line)
                if echo and line.strip():
                    await self._log(f"  {line}")
                if build_type:
                    for frag, msg, pct in _PROGRESS_MARKERS:
                        if frag in line and msg not in emitted_markers:
                            emitted_markers.add(msg)
                            await self._progress(build_type, msg, pct)
                            break

        try:
            await asyncio.wait_for(_pump(), timeout=timeout)
            await asyncio.wait_for(proc.wait(), timeout=15.0)
        except asyncio.TimeoutError:
            await self._log(f"timed out after {int(timeout)}s — killing build.", "error")
            await self._kill(proc)
            return -2, "\n".join(lines)
        except asyncio.CancelledError:
            await self._kill(proc)
            raise
        return proc.returncode or 0, "\n".join(lines)

    async def _kill(self, proc) -> None:
        try:
            from pipeline.preview_manager import _kill_process_tree
            await asyncio.to_thread(_kill_process_tree, proc.pid)
        except Exception:
            try:
                proc.kill()
            except Exception:
                pass

    # ── public entry ────────────────────────────────────────────────────────---

    async def build(self, files: List[dict], build_types: List[str]) -> dict:
        """Run the full mobile build pipeline. Returns a results dict keyed by build_type."""
        self.results = {"output_path": str(self.output_path), "builds": {}}

        if not FLUTTER_PATH:
            msg = ("Flutter SDK was not found on this machine, so the APK/AAB could not be "
                   "built locally. The generated Flutter source and a GitHub Actions workflow "
                   "(.github/workflows/build-android.yml) have been written to the project — "
                   "download the source and push to GitHub to build the APK/AAB in CI.")
            await self._log(msg, "error")
            # Still emit the source + CI workflow so there is a path to an APK/AAB
            # even without a local Flutter/Android toolchain (Android is buildable
            # on any CI runner; Flutter just isn't installed here).
            try:
                await self._materialise(files)
                wf = self._write_android_workflow()
                await self._log(f"Added Android CI workflow: {wf.relative_to(self.output_path)}")
            except Exception:
                logger.exception("Failed to write Android source / CI workflow")
            for bt in build_types:
                self.results["builds"][bt] = {"status": "failed", "error": msg, "build_type": bt}
            return self.results

        await self._log(f"Using Flutter at {FLUTTER_PATH}")

        try:
            await self._materialise(files)
            self._sanitize_pubspec()        # valid YAML before `flutter create` parses it
            await self._scaffold()
            await self._apply_source(files)
            self._sanitize_pubspec()        # ...and again after the source overlay re-writes it
            await self._patch_android()
            self._write_android_workflow()  # ship the CI workflow inside the project
        except Exception as exc:  # noqa: BLE001
            logger.exception("Flutter project preparation failed")
            await self._log(f"Project preparation failed: {exc}", "error")
            for bt in build_types:
                self.results["builds"][bt] = {"status": "failed", "error": str(exc), "build_type": bt}
            return self.results

        # Dependencies + static analysis. STRICT (fail-fast): an unresolved error
        # here halts the build — we never compile on top of broken deps/code.
        if not await self.get_dependencies():
            msg = "flutter pub get failed — dependencies unresolved. Build halted (fail-fast); resolve dependencies and rebuild."
            await self._log(msg, "error")
            for bt in build_types:
                self.results["builds"][bt] = {"status": "failed", "error": msg, "build_type": bt}
            return self.results

        if not await self.analyze(files):
            msg = "flutter analyze found errors that auto-fix could not resolve. Build halted (fail-fast); fix the code errors and rebuild."
            await self._log(msg, "error")
            for bt in build_types:
                self.results["builds"][bt] = {"status": "failed", "error": msg, "build_type": bt}
            return self.results

        # STRICT signing: a release APK / AAB must be release-signed. If signing is
        # unavailable, FAIL those targets instead of silently debug-signing them.
        if not getattr(self, "_signing_available", False):
            sign_msg = ("Release signing is unavailable (keystore/keytool failed). A release "
                        "artifact must not be debug-signed — fix signing, then rebuild.")
            blocked = [bt for bt in build_types if bt in ("release_apk", "aab")]
            for bt in blocked:
                self.results["builds"][bt] = {"status": "failed", "error": sign_msg, "build_type": bt}
            if blocked:
                await self._log(f"Blocking {', '.join(blocked)} — {sign_msg}", "error")
            build_types = [bt for bt in build_types if bt not in blocked]
            if not build_types:
                return self.results

        # flutter clean prevents stale artifacts between build types
        await self._log("Cleaning previous build artifacts (flutter clean)…")
        await self._run([FLUTTER_PATH, "clean"], 120.0, echo=False)
        # `clean` removes .dart_tool — restore packages before building
        await self._run([FLUTTER_PATH, "pub", "get"], _PUBGET_TIMEOUT, echo=False)

        for bt in build_types:
            if bt == "debug_apk":
                await self.build_debug_apk()
            elif bt == "release_apk":
                await self.build_release_apk()
            elif bt == "aab":
                await self.build_aab()
            elif bt == "web":
                await self.build_flutter_web()

        return self.results

    # ── project preparation ────────────────────────────────────────────────────

    async def _materialise(self, files: List[dict]) -> None:
        """Write generated source into output_path (fresh dir)."""
        if self.output_path.exists():
            # Preserve a previously downloaded gradle cache is not worth it — start clean
            shutil.rmtree(self.output_path, ignore_errors=True)
        self.output_path.mkdir(parents=True, exist_ok=True)
        self._write_files(files)

    # Native Android/Gradle config the agent must NOT own — `flutter create` (and
    # _patch_android for app/build.gradle.kts) generate version-correct files for the
    # installed toolchain. Agent-emitted gradle is usually stale (e.g. references an
    # undefined `kotlin_version`, or a Groovy build.gradle that collides with the
    # scaffold's build.gradle.kts) and breaks the build.
    def _is_scaffold_owned(self, rel: str) -> bool:
        scaffold = {
            "android/build.gradle", "android/build.gradle.kts",
            "android/settings.gradle", "android/settings.gradle.kts",
            "android/app/build.gradle",            # Groovy — collides with the .kts scaffold
            "android/gradle.properties", "android/local.properties",
            "build.gradle", "build.gradle.kts", "settings.gradle", "settings.gradle.kts",
        }
        return rel in scaffold or rel.startswith(("android/gradle/", "android/gradlew"))

    def _write_files(self, files: List[dict]) -> None:
        for f in files:
            rel = (f.get("path") or "").lstrip("/\\").replace("\\", "/")
            # Only Flutter app source belongs in the flutter project root.
            if not rel or rel.startswith(("backend_generated/", "qa/", "frontend/", "docs/")):
                continue
            # Let the scaffold own native Android/Gradle config (avoids build-breaking collisions).
            if self._is_scaffold_owned(rel):
                continue
            target = self.output_path / rel
            try:
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_text(f.get("content") or "", encoding="utf-8")
            except Exception:
                logger.debug("could not write %s", rel, exc_info=True)

    def _write_android_workflow(self) -> Path:
        """Write a GitHub Actions workflow that builds a release APK + AAB on a CI
        runner. Lets users produce Android artifacts without a local Flutter/Android
        toolchain — they push the source to GitHub and download the artifacts."""
        app_id = self.app_meta.get("app_id") or ""
        app_name = self.app_meta.get("app_name") or self.app_meta.get("project_name") or "App"
        org, name = _flutter_org_and_name(app_id, self.app_meta.get("project_name", "app"))
        workflow = f"""# GitHub Actions — build Android APK + AAB for "{app_name}"
# Auto-generated by AgentForge. Flutter/Android are NOT needed locally; this
# builds on a CI runner. Push to GitHub (or run it from the Actions tab), then
# download the .apk / .aab from the run's Artifacts section.
#
# NOTE: release artifacts are signed with Flutter's debug key — fine for testing
# and sideloading. For Play Store upload, add your upload keystore as repo
# secrets and wire up android/app signingConfigs.
name: Build Android APK & AAB

on:
  push:
    branches: [main, master]
  workflow_dispatch:

jobs:
  build-android:
    runs-on: ubuntu-latest
    steps:
      - name: Check out source
        uses: actions/checkout@v4

      - name: Set up JDK 17
        uses: actions/setup-java@v4
        with:
          distribution: temurin
          java-version: '17'

      - name: Set up Flutter
        uses: subosito/flutter-action@v2
        with:
          channel: stable

      - name: Restore Android platform shell (idempotent)
        run: flutter create --org {org} --project-name {name} .

      - name: Get dependencies
        run: flutter pub get

      - name: Build release APK
        run: flutter build apk --release

      - name: Build release AAB
        run: flutter build appbundle --release

      - name: Upload APK
        uses: actions/upload-artifact@v4
        with:
          name: {name}-release-apk
          path: build/app/outputs/flutter-apk/app-release.apk
          if-no-files-found: error

      - name: Upload AAB
        uses: actions/upload-artifact@v4
        with:
          name: {name}-release-aab
          path: build/app/outputs/bundle/release/app-release.aab
          if-no-files-found: error
"""
        wf_dir = self.output_path / ".github" / "workflows"
        wf_dir.mkdir(parents=True, exist_ok=True)
        path = wf_dir / "build-android.yml"
        path.write_text(workflow, encoding="utf-8")
        return path

    async def _scaffold(self) -> None:
        """Generate a real android/web shell with `flutter create`, then we overlay source."""
        app_id = self.app_meta.get("app_id") or "com.agentforge.app"
        org, name = _flutter_org_and_name(app_id, self.app_meta.get("project_name", "app"))
        self._pkg_name = name
        await self._log(f"Scaffolding native Android project (flutter create, org={org})…")
        rc, out = await self._run(
            [FLUTTER_PATH, "create", "--org", org, "--project-name", name,
             "--platforms=android,web", "."],
            _CREATE_TIMEOUT,
            echo=False,
        )
        if rc != 0:
            raise RuntimeError(f"flutter create failed: {out[-300:]}")
        await self._log("Native project scaffolded ✓")

    async def _apply_source(self, files: List[dict]) -> None:
        """Re-write the generated source ON TOP of the scaffold so our lib/pubspec win."""
        self._write_files(files)
        # The scaffold's default test references the scaffold package name; our
        # generated test (if any) already overwrote it. Nothing else to do.
        await self._log("Overlaid generated Dart source onto the scaffold ✓")

    def _sanitize_pubspec(self) -> None:
        """Make the generated pubspec.yaml valid YAML. The LLM sometimes copies a
        messy project title verbatim into `name:`/`description:`, leaving unquoted
        colons or newlines that break the YAML parser — which makes `flutter create`
        and `flutter pub get` fail. We quote the description, force `name` to a valid
        Dart package id, and if the file still won't parse, regenerate a clean one."""
        path = self.output_path / "pubspec.yaml"
        if not path.exists():
            return
        try:
            text = path.read_text(encoding="utf-8")
        except Exception:
            return

        def _fix_desc(m: "re.Match") -> str:
            raw = re.sub(r"\s+", " ", m.group(1).strip().strip("'\"")).replace('"', "'")
            return f'description: "{(raw or "A Flutter application.")[:140]}"'

        pkg_default = getattr(self, "_pkg_name", None) or "app"

        def _fix_name(m: "re.Match") -> str:
            raw = m.group(1).strip().strip("'\"")
            safe = re.sub(r"[^a-z0-9_]", "_", raw.lower()).strip("_") or pkg_default
            if not safe[0].isalpha():
                safe = "app_" + safe
            return f"name: {safe[:40]}"

        new = re.sub(r"(?m)^description:[ \t]*(.*)$", _fix_desc, text, count=1)
        new = re.sub(r"(?m)^name:[ \t]*(.*)$", _fix_name, new, count=1)

        # Validate; if still broken, fall back to a known-good pubspec.
        try:
            import yaml
            yaml.safe_load(new)
        except Exception:
            pkg = pkg_default
            new = (
                f"name: {pkg}\n"
                'description: "A Flutter application generated by AgentForge."\n'
                "publish_to: 'none'\n"
                "version: 1.0.0+1\n\n"
                "environment:\n  sdk: '>=3.0.0 <4.0.0'\n\n"
                "dependencies:\n  flutter:\n    sdk: flutter\n"
                "  http: ^1.1.0\n  provider: ^6.1.1\n  shared_preferences: ^2.2.2\n"
                "  go_router: ^12.1.1\n  intl: ^0.18.1\n\n"
                "dev_dependencies:\n  flutter_test:\n    sdk: flutter\n  flutter_lints: ^3.0.0\n\n"
                "flutter:\n  uses-material-design: true\n"
            )

        if new != text:
            try:
                path.write_text(new, encoding="utf-8")
            except Exception:
                logger.exception("could not sanitize pubspec.yaml")

    async def _patch_android(self) -> None:
        """Patch build.gradle.kts + manifest and write key.properties."""
        app_id = self.app_meta.get("app_id") or "com.agentforge.app"
        app_name = self.app_meta.get("app_name") or "App"
        version_name = self.app_meta.get("version_name") or "1.0.0"
        version_code = int(self.app_meta.get("version_code") or 1)

        # key.properties (only if we have a real keystore)
        signing_available = False
        if self.keystore_info is not None:
            try:
                key_props = self.keystore_info.key_properties()
                (self.output_path / "android" / "key.properties").write_text(key_props, encoding="utf-8")
                signing_available = True
                await self._log("Wrote android/key.properties for release signing ✓")
            except Exception:
                logger.exception("Could not write key.properties")

        # build.gradle.kts — write a complete known-good file
        gradle_path = self.output_path / "android" / "app" / "build.gradle.kts"
        gradle_path.parent.mkdir(parents=True, exist_ok=True)
        gradle_path.write_text(self._build_gradle_kts(app_id, version_name, version_code), encoding="utf-8")
        await self._log(f"Configured build.gradle.kts (appId={app_id}, v{version_name}+{version_code}) ✓")

        # AndroidManifest.xml — set label + ensure INTERNET permission
        manifest_path = self.output_path / "android" / "app" / "src" / "main" / "AndroidManifest.xml"
        try:
            manifest = manifest_path.read_text(encoding="utf-8")
            safe_label = re.sub(r'["\\<>&]', "", app_name)[:50] or "App"
            manifest = re.sub(r'android:label="[^"]*"', f'android:label="{safe_label}"', manifest, count=1)
            if "android.permission.INTERNET" not in manifest:
                manifest = manifest.replace(
                    "<application",
                    '<uses-permission android:name="android.permission.INTERNET"/>\n    <application',
                    1,
                )
            manifest_path.write_text(manifest, encoding="utf-8")
            await self._log("Patched AndroidManifest.xml (label + INTERNET permission) ✓")
        except Exception:
            logger.exception("Could not patch AndroidManifest.xml")

        self._signing_available = signing_available

    def _build_gradle_kts(self, app_id: str, version_name: str, version_code: int) -> str:
        # Mirrors the template `flutter create` emits for the installed Flutter/AGP
        # version (AGP 9.x uses the top-level `kotlin { compilerOptions { ... } }`
        # DSL — the old `android { kotlinOptions { ... } }` block was removed and
        # causes a script-compilation error). compileSdk/min/target/version are
        # taken from `flutter.*` so they always match the toolchain; only appId,
        # version, and keystore signing are injected.
        return f"""import java.util.Properties
import java.io.FileInputStream

plugins {{
    id("com.android.application")
    // The Flutter Gradle Plugin must be applied after the Android plugin and
    // applies the Kotlin plugin itself.
    id("dev.flutter.flutter-gradle-plugin")
}}

val keystoreProperties = Properties()
val keystorePropertiesFile = rootProject.file("key.properties")
if (keystorePropertiesFile.exists()) {{
    keystoreProperties.load(FileInputStream(keystorePropertiesFile))
}}

android {{
    namespace = "{app_id}"
    compileSdk = flutter.compileSdkVersion
    ndkVersion = flutter.ndkVersion

    compileOptions {{
        sourceCompatibility = JavaVersion.VERSION_17
        targetCompatibility = JavaVersion.VERSION_17
    }}

    defaultConfig {{
        applicationId = "{app_id}"
        minSdk = flutter.minSdkVersion
        targetSdk = flutter.targetSdkVersion
        versionCode = {version_code}
        versionName = "{version_name}"
    }}

    signingConfigs {{
        create("release") {{
            val alias = keystoreProperties["keyAlias"] as String?
            val keyPass = keystoreProperties["keyPassword"] as String?
            val storeFilePath = keystoreProperties["storeFile"] as String?
            val storePass = keystoreProperties["storePassword"] as String?
            if (alias != null && storeFilePath != null) {{
                keyAlias = alias
                keyPassword = keyPass
                storeFile = file(storeFilePath)
                storePassword = storePass
            }}
        }}
    }}

    buildTypes {{
        release {{
            signingConfig = if (keystorePropertiesFile.exists())
                signingConfigs.getByName("release")
            else
                signingConfigs.getByName("debug")
            isMinifyEnabled = false
            isShrinkResources = false
        }}
    }}
}}

kotlin {{
    compilerOptions {{
        jvmTarget = org.jetbrains.kotlin.gradle.dsl.JvmTarget.JVM_17
    }}
}}

flutter {{
    source = "../.."
}}
"""

    # ── STEP: dependencies ──────────────────────────────────────────────────────

    async def get_dependencies(self) -> bool:
        await self._emit({"type": "build_status", "stage": "pub_get", "message": "Getting Flutter dependencies…"})
        await self._log("Getting Flutter dependencies (flutter pub get)…")
        rc, out = await self._run([FLUTTER_PATH, "pub", "get"], _PUBGET_TIMEOUT, echo=True)
        if rc == 0:
            await self._log("Dependencies ready ✓")
            return True
        await self._log("Dependency error — attempting to fix (deleting pubspec.lock and retrying)…", "warn")
        lock = self.output_path / "pubspec.lock"
        try:
            if lock.exists():
                lock.unlink()
        except Exception:
            pass
        rc, out = await self._run([FLUTTER_PATH, "pub", "get"], _PUBGET_TIMEOUT, echo=True)
        if rc == 0:
            await self._log("Dependencies ready after retry ✓")
            return True
        await self._log(f"Dependencies still failing: {_last_error_line(out)}", "error")
        return False

    # ── STEP: analyze + auto-fix ────────────────────────────────────────────────

    async def analyze(self, files: List[dict]) -> bool:
        await self._emit({"type": "build_status", "stage": "analyze", "message": "Analyzing Flutter code…"})
        for attempt in range(_MAX_FIX_ATTEMPTS + 1):
            await self._log("Analyzing Flutter code (flutter analyze)…")
            rc, out = await self._run([FLUTTER_PATH, "analyze", "--no-pub"], _ANALYZE_TIMEOUT, echo=False)
            errors = _parse_analyze_errors(out)
            if rc == 0 or not errors:
                await self._log("No analysis issues found ✓")
                return True
            await self._log(f"{len(errors)} analysis error(s) found.", "warn")
            for e in errors[:8]:
                await self._log(f"  {e['file']}:{e['line']}: {e['message']}", "error")
            if attempt >= _MAX_FIX_ATTEMPTS or self.client is None:
                await self._log("Leaving remaining analysis issues for review (the build may still succeed).", "warn")
                return False
            await self._emit({"type": "build_status", "stage": "analyze",
                              "message": f"FrontendDeveloper fixing {len(errors)} issue(s) (attempt {attempt + 1})…"})
            changed = await self._auto_fix(errors)
            if changed == 0:
                await self._log("No automated fix could be applied.", "warn")
                return False
            await self._emit({"type": "build_fixed", "build_type": "analyze",
                              "fix_description": f"Fixed {changed} Dart file(s); re-analyzing…"})

    async def _auto_fix(self, errors: List[dict]) -> int:
        """Ask Claude to fix the analyzer errors; apply full-file replacements."""
        # Gather the dart files referenced by errors plus core files.
        referenced = {e["file"] for e in errors if e.get("file")}
        referenced |= {"lib/main.dart", "lib/app.dart"}
        snippets = []
        for rel in list(referenced)[:14]:
            path = self.output_path / rel
            if path.exists():
                try:
                    snippets.append(f"=== {rel} ===\n{path.read_text(encoding='utf-8', errors='replace')[:3500]}")
                except Exception:
                    pass

        err_txt = "\n".join(f"- {e['file']}:{e['line']}: {e['message']}" for e in errors[:20])
        prompt = (
            "You are the FlutterDeveloper. `flutter analyze` reported these REAL errors "
            f"in the generated app:\n\n{err_txt}\n\n"
            "CURRENT FILES (truncated):\n" + "\n\n".join(snippets) + "\n\n"
            "Fix the Dart source so analysis passes. Return ONLY a JSON object:\n"
            '{ "files": [ {"path": "lib/...", "content": "FULL replacement Dart file"} ] }\n'
            "Rules: emit FULL file contents using the exact existing paths; fix imports, "
            "null-safety, undefined names; do not add packages that are not already in pubspec.yaml; "
            "only include files that change."
        )
        try:
            resp = await self.client.messages.create(
                model="claude-sonnet-4-6",
                max_tokens=6000,
                system="You are a Flutter expert fixing analyzer errors. Reply with ONLY a JSON object.",
                messages=[{"role": "user", "content": prompt}],
            )
            data = extract_json(resp.content[0].text) or {}
        except Exception:
            logger.exception("Flutter auto-fix LLM call failed")
            return 0
        changed = 0
        for f in data.get("files", []):
            rel = (f.get("path") or "").lstrip("/\\").replace("\\", "/")
            content = f.get("content")
            if not rel or content is None or not rel.endswith(".dart"):
                continue
            target = self.output_path / rel
            try:
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_text(content, encoding="utf-8")
                changed += 1
            except Exception:
                continue
        if changed:
            await self._log(f"Applied fixes to {changed} Dart file(s).")
        return changed

    # ── STEP: builds ─────────────────────────────────────────────────────────---

    async def _do_build(self, build_type: str, cmd: List[str], label: str, signed: bool) -> dict:
        await self._emit({"type": "build_started", "build_type": build_type})
        await self._progress(build_type, f"Building {label}…", 5)
        if signed and getattr(self, "_signing_available", False):
            await self._log(f"Signing {label} with release keystore…")
        start = time.monotonic()
        rc, out = await self._run(cmd, _BUILD_TIMEOUT, build_type=build_type, echo=True)
        duration = int(time.monotonic() - start)

        if rc != 0:
            err = _last_error_line(out)
            await self._emit({"type": "build_failed", "build_type": build_type,
                              "error": err, "fix_attempted": False})
            await self._log(f"{label} build FAILED ✗ — {err}", "error")
            result = {"build_type": build_type, "status": "failed", "error": err, "duration_secs": duration}
            self.results["builds"][build_type] = result
            return result

        artifact = self.output_path / self.BUILD_PATHS[build_type]
        if not artifact.exists():
            # Some flutter versions emit APKs under apk/<flavor>/ — search as a fallback
            artifact = self._find_artifact(build_type)
        if artifact is None or not artifact.exists():
            err = "Build reported success but the output file was not found."
            await self._emit({"type": "build_failed", "build_type": build_type, "error": err})
            await self._log(f"{label}: {err}", "error")
            result = {"build_type": build_type, "status": "failed", "error": err, "duration_secs": duration}
            self.results["builds"][build_type] = result
            return result

        size_bytes = artifact.stat().st_size
        size_human = _human_size(size_bytes)
        await self._progress(build_type, "Build complete!", 100)
        await self._emit({
            "type": "build_complete",
            "build_type": build_type,
            "file_path": str(artifact),
            "file_size": size_human,
            "file_size_bytes": size_bytes,
            "status": "success",
            "duration_secs": duration,
        })
        await self._log(f"{label} built successfully ✓  ({size_human})")
        result = {
            "build_type": build_type,
            "status": "success",
            "file_path": str(artifact),
            "file_size": size_human,
            "file_size_bytes": size_bytes,
            "duration_secs": duration,
        }
        self.results["builds"][build_type] = result
        return result

    def _find_artifact(self, build_type: str) -> Optional[Path]:
        patterns = {
            "debug_apk": ("*-debug.apk", "build/app/outputs"),
            "release_apk": ("*-release.apk", "build/app/outputs"),
            "aab": ("*-release.aab", "build/app/outputs/bundle"),
        }
        pat, root = patterns.get(build_type, (None, None))
        if not pat:
            return None
        search_root = self.output_path / root
        if not search_root.exists():
            search_root = self.output_path / "build"
        if not search_root.exists():
            return None
        hits = sorted(search_root.rglob(pat), key=lambda p: p.stat().st_mtime, reverse=True)
        return hits[0] if hits else None

    async def build_debug_apk(self) -> dict:
        return await self._do_build(
            "debug_apk", [FLUTTER_PATH, "build", "apk", "--debug"], "Debug APK", signed=False)

    async def build_release_apk(self) -> dict:
        return await self._do_build(
            "release_apk", [FLUTTER_PATH, "build", "apk", "--release"], "Release APK", signed=True)

    async def build_aab(self) -> dict:
        return await self._do_build(
            "aab", [FLUTTER_PATH, "build", "appbundle", "--release"], "Android App Bundle (AAB)", signed=True)

    async def build_flutter_web(self) -> dict:
        build_type = "web"
        await self._emit({"type": "build_started", "build_type": build_type})
        await self._progress(build_type, "Building Flutter web for preview…", 10)
        rc, out = await self._run(
            [FLUTTER_PATH, "build", "web", "--profile", "--no-tree-shake-icons"],
            _WEB_TIMEOUT, build_type=build_type, echo=False)
        web_dir = self.output_path / "build" / "web"
        if rc == 0 and (web_dir / "index.html").exists():
            await self._progress(build_type, "Web build ready", 100)
            await self._emit({"type": "build_complete", "build_type": build_type,
                              "file_path": str(web_dir), "status": "success"})
            await self._log("Flutter web build ready ✓")
            result = {"build_type": build_type, "status": "success", "file_path": str(web_dir)}
        else:
            err = _last_error_line(out)
            await self._emit({"type": "build_failed", "build_type": build_type, "error": err})
            await self._log(f"Flutter web build failed — {err}", "warn")
            result = {"build_type": build_type, "status": "failed", "error": err}
        self.results["builds"][build_type] = result
        return result

    # ── flutter test (used by the QA phase) ──────────────────────────────────---

    async def run_tests(self) -> dict:
        await self._emit({"type": "build_status", "stage": "test", "message": "Running Flutter tests…"})
        await self._log("Running Flutter tests (flutter test)…")
        rc, out = await self._run([FLUTTER_PATH, "test", "--reporter=expanded"], _ANALYZE_TIMEOUT, echo=True)
        passed = failed = 0
        m = re.search(r"(\d+)\s+passed", out)
        if m:
            passed = int(m.group(1))
        m = re.search(r"(\d+)\s+(?:failed|error)", out)
        if m:
            failed = int(m.group(1))
        if passed == 0 and failed == 0 and "All tests passed" in out:
            passed = 1
        total = passed + failed
        result = {"total": total, "passed": passed, "failed": failed,
                  "pass_rate": f"{round(passed / total * 100)}%" if total else "N/A",
                  "ran": rc != -1}
        await self._log(f"Flutter tests: {passed}/{total} passed." if total else "No Flutter tests were collected.")
        return result


# ── module-level parsers ─────────────────────────────────────────────────────

def _parse_analyze_errors(out: str) -> List[dict]:
    """Parse `flutter analyze` output. Modern format:
        error • <message> • <path>:<line>:<col> • <code>
    Older format:
        <path>:<line>:<col>: Error: <message>
    Only true errors are collected (warnings/info are ignored so the build proceeds).
    """
    errors: List[dict] = []
    for line in out.splitlines():
        s = line.strip()
        # Modern bullet format
        if s.lower().startswith("error") and "•" in s:
            parts = [p.strip() for p in s.split("•")]
            if len(parts) >= 3:
                message = parts[1]
                loc = parts[2]
                lm = re.search(r"(.+?):(\d+):(\d+)", loc)
                if lm:
                    rel = lm.group(1).replace("\\", "/")
                    # normalise to project-relative lib/... if possible
                    idx = rel.find("lib/")
                    if idx > 0:
                        rel = rel[idx:]
                    errors.append({"file": rel, "line": int(lm.group(2)), "message": message})
                    continue
        # Older "path:line:col: Error:" format
        lm = re.match(r"(.+?\.dart):(\d+):(\d+):\s*(Error|error):\s*(.+)", s)
        if lm:
            rel = lm.group(1).replace("\\", "/")
            idx = rel.find("lib/")
            if idx > 0:
                rel = rel[idx:]
            errors.append({"file": rel, "line": int(lm.group(2)), "message": lm.group(5)})
    return errors


def _last_error_line(out: str) -> str:
    lines = [ln for ln in out.splitlines() if ln.strip()]
    for ln in reversed(lines):
        if any(k in ln for k in ("Error", "error", "FAILURE", "failed", "Exception",
                                 "Could not", "not found", "BUILD FAILED")):
            return ln.strip()[:300]
    return (lines[-1].strip()[:300] if lines else "Build failed with no output.")
