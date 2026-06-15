"""FlutterDeveloper — the FrontendDeveloper's mobile persona.

When platform == "mobile" the orchestrator routes UI generation here instead of
to the Next.js FrontendDeveloper. This agent emits ONLY valid Dart / Flutter
source for a project root (no `frontend/` prefix) — the FlutterBuilder scaffolds
the android/ios shell with `flutter create` and overlays these files on top, so
the agent never has to write fragile Gradle/manifest files by hand.

Emitted files (project-root relative):
  lib/main.dart, lib/app.dart, lib/screens/*.dart, lib/widgets/*.dart,
  lib/models/*.dart, lib/services/api_service.dart, lib/providers/app_provider.dart,
  pubspec.yaml, test/widget_test.dart, README.md
"""
import json as _json

import anthropic

from .base_agent import AgentForgeRole, extract_json


# Pinned, known-good dependency set (matches the Day 10 brief). Used both to steer
# the LLM's pubspec and as the fallback pubspec.
_DEFAULT_DEPS = {
    "http": "^1.1.0",
    "provider": "^6.1.1",
    "shared_preferences": "^2.2.2",
    "go_router": "^12.1.1",
    "intl": "^0.18.1",
}


def _slug(text: str, fallback: str = "agentforge_app") -> str:
    import re
    s = re.sub(r"[^a-z0-9_]", "_", (text or "").lower()).strip("_")
    s = re.sub(r"_+", "_", s)
    if not s or not s[0].isalpha():
        s = "app_" + s
    return s[:40] or fallback


class FlutterDeveloperRole(AgentForgeRole):
    name: str = "Maya Patel"
    profile: str = "FrontendDeveloper"   # shares the FrontendDeveloper identity/skills row
    goal: str = "Generate a complete, compilable Flutter (Material 3) application from the PRD and screens"
    constraints: str = "Valid null-safe Dart only; Material Design 3; Provider + GoRouter; no syntax errors"
    agent_color: str = "amber"
    agent_display_name: str = "Maya Patel"

    async def execute(self, context: dict, client: anthropic.AsyncAnthropic, token_callback=None) -> dict:
        ctx = self._context_summary(context)
        cto = context.get("cto_output", {})
        pm = context.get("pm_output", {})

        app_name = context.get("project_name") or context.get("requirement", "App")[:40]
        pkg_name = _slug(context.get("app_id", "").split(".")[-1] or app_name)

        screens = pm.get("screen_breakdown", [])
        screens_txt = "\n".join(
            f"  - {s.get('screen_name','')}: {s.get('purpose','')}"
            for s in screens[:8]
        ) or "  - Home screen with the main feature"

        api_eps = pm.get("api_endpoints", [])
        api_txt = "\n".join(
            f"  - {e.get('method','GET')} {e.get('path','/')}: {e.get('description','')}"
            for e in api_eps[:12]
        ) or "  - Standard REST CRUD endpoints"

        state_mgmt = cto.get("state_management", "Provider")
        navigation = cto.get("navigation", "GoRouter")

        prompt = f"""{ctx}

You are generating a REAL Flutter mobile app that must COMPILE with `flutter build apk`.
State management: {state_mgmt}.  Navigation: {navigation}.  UI: Material Design 3.

Screens to build (one Dart file each under lib/screens/):
{screens_txt}

Backend API the app talks to:
{api_txt}

Return ONLY a valid JSON object:
{{
  "files": [
    {{ "path": "lib/main.dart", "content": "<full Dart>", "language": "dart" }},
    ...more files...
  ],
  "summary": "What was built and the key Flutter architecture decisions"
}}

Your response is capped at ~64000 tokens. Emit files IN THIS EXACT ORDER and stop
cleanly after a complete file if you run low — the recovery system keeps every
complete file. PUT lib/main.dart FIRST so the app always has an entry point.

EMIT IN THIS ORDER:
1. lib/main.dart   ← entry point. `void main() => runApp(const MyApp());`
                     Import app.dart and the provider. Wrap with ChangeNotifierProvider.
                     THIS FILE PLUS app.dart MUST be enough to launch a working app.
2. lib/app.dart    ← `MyApp` StatelessWidget returning MaterialApp.router (GoRouter)
                     with ThemeData(useMaterial3: true, colorScheme.fromSeed). Define
                     the GoRouter here with a route for every screen.
3. lib/providers/app_provider.dart ← ChangeNotifier holding app state + loading flags
4. lib/services/api_service.dart   ← http-based client. Base URL from a const
                     `apiBaseUrl` (default "http://10.0.2.2:8000" for the Android
                     emulator). Real GET/POST with try/catch and json decoding.
5. lib/models/*.dart  ← data models with fromJson/toJson
6. lib/screens/<name>.dart ← ONE file per screen above. Real Scaffold + AppBar +
                     body widgets, real state, real handlers, real navigation via
                     context.go()/context.push(). NO `// TODO`, no empty bodies.
7. lib/widgets/*.dart ← any shared widgets the screens import
8. pubspec.yaml    ← name: {pkg_name}, description, version: 1.0.0+1,
                     environment sdk '>=3.0.0 <4.0.0', and these dependencies:
                     flutter (sdk), http ^1.1.0, provider ^6.1.1,
                     shared_preferences ^2.2.2, go_router ^12.1.1, intl ^0.18.1.
                     dev_dependencies: flutter_test (sdk), flutter_lints ^3.0.0.
                     flutter: uses-material-design: true
9. test/widget_test.dart ← a real widget test that pumps MyApp and expects a widget
10. README.md

HARD RULES — these prevent build failures:
- Null safety ON. Use `const` constructors wherever possible.
- EVERY Dart file lists EXACTLY the imports it uses — no unused, no missing imports.
- Use relative imports between your own files (e.g. `import 'screens/home_screen.dart';`).
- Every screen referenced in the GoRouter MUST exist as a file you emit.
- Do not import any package that is not in the pubspec dependencies above.
- No deprecated APIs (use `colorScheme`, not `primarySwatch`; `MaterialApp.router`).
- Return ONLY the JSON object."""

        response_text = await self._call_claude(client, prompt, 64000, token_callback)

        data = extract_json(response_text)
        used_fallback = False
        truncated = bool(data and data.get("_truncated"))

        if not data or not data.get("files"):
            data = {
                "files": self._fallback_files(app_name, pkg_name, context),
                "summary": "Flutter scaffold generated (minimal — LLM response could not be parsed).",
            }
            used_fallback = True

        files = data.get("files", [])
        # Guarantee a pubspec exists (the build needs one before `flutter create`).
        if not any((f.get("path") or "").endswith("pubspec.yaml") for f in files):
            files.append({
                "path": "pubspec.yaml",
                "content": self._pubspec(pkg_name, app_name),
                "language": "yaml",
            })
        # Guarantee an entry point exists.
        if not any((f.get("path") or "").endswith("lib/main.dart") for f in files):
            files[:0] = self._fallback_files(app_name, pkg_name, context)
            used_fallback = True

        # Normalise: strip any accidental leading slash / prefix; Flutter files live at root.
        for f in files:
            p = (f.get("path") or "").lstrip("/\\").replace("\\", "/")
            for pref in ("frontend/", "flutter/", "app/"):
                if p.startswith(pref):
                    p = p[len(pref):]
            f["path"] = p
            f.setdefault("language", "dart")

        data["files"] = files
        count = len(files)
        msg = data.get("summary", f"Flutter app generated: {count} files.")
        if used_fallback:
            msg = f"⚠️ Flutter generation fell back to a minimal compilable scaffold ({count} files)."
        elif truncated:
            msg = f"⚠️ Flutter response was truncated — recovered {count} complete files; some screens may be missing."
        data["message"] = msg
        data["used_fallback"] = used_fallback
        data["truncated"] = truncated
        return data

    # ── fallback (guaranteed-compilable minimal app) ───────────────────────────

    def _pubspec(self, pkg_name: str, app_name: str) -> str:
        deps = "\n".join(f"  {k}: {v}" for k, v in _DEFAULT_DEPS.items())
        desc = (app_name or "An AgentForge-built Flutter app").replace("\n", " ")[:120]
        return f"""name: {pkg_name}
description: {desc}
publish_to: 'none'
version: 1.0.0+1

environment:
  sdk: '>=3.0.0 <4.0.0'

dependencies:
  flutter:
    sdk: flutter
{deps}

dev_dependencies:
  flutter_test:
    sdk: flutter
  flutter_lints: ^3.0.0

flutter:
  uses-material-design: true
"""

    def _fallback_files(self, app_name: str, pkg_name: str, context: dict) -> list:
        req = (context.get("requirement", "Application") or "Application").replace('"', "'")
        pm = context.get("pm_output", {})
        features = pm.get("features", [])
        feature_tiles = "\n".join(
            f"""              ListTile(
                leading: const Icon(Icons.check_circle_outline),
                title: Text({_json.dumps(f.get('name', 'Feature'))}),
                subtitle: Text({_json.dumps((f.get('description') or '')[:80])}),
              ),"""
            for f in features[:6]
        ) or "              const ListTile(leading: Icon(Icons.flag), title: Text('Main feature')),"

        title_literal = _json.dumps(app_name[:40] or "App")

        main_dart = f"""import 'package:flutter/material.dart';

void main() => runApp(const MyApp());

class MyApp extends StatelessWidget {{
  const MyApp({{super.key}});

  @override
  Widget build(BuildContext context) {{
    return MaterialApp(
      title: {title_literal},
      debugShowCheckedModeBanner: false,
      theme: ThemeData(
        useMaterial3: true,
        colorScheme: ColorScheme.fromSeed(seedColor: Colors.indigo),
      ),
      home: const HomeScreen(),
    );
  }}
}}

class HomeScreen extends StatefulWidget {{
  const HomeScreen({{super.key}});

  @override
  State<HomeScreen> createState() => _HomeScreenState();
}}

class _HomeScreenState extends State<HomeScreen> {{
  int _counter = 0;

  @override
  Widget build(BuildContext context) {{
    return Scaffold(
      appBar: AppBar(title: const Text({title_literal})),
      body: ListView(
        padding: const EdgeInsets.all(16),
        children: [
          Card(
            child: Padding(
              padding: const EdgeInsets.all(16),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Text(
                    {_json.dumps(req[:120])},
                    style: Theme.of(context).textTheme.titleMedium,
                  ),
                  const SizedBox(height: 8),
                  Text('Interactions: $_counter'),
                ],
              ),
            ),
          ),
          const SizedBox(height: 12),
          const Text('Features', style: TextStyle(fontWeight: FontWeight.bold)),
          Card(
            child: Column(
              children: [
{feature_tiles}
              ],
            ),
          ),
        ],
      ),
      floatingActionButton: FloatingActionButton(
        onPressed: () => setState(() => _counter++),
        child: const Icon(Icons.add),
      ),
    );
  }}
}}
"""

        widget_test = f"""import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';

import 'package:{pkg_name}/main.dart';

void main() {{
  testWidgets('App renders home screen', (WidgetTester tester) async {{
    await tester.pumpWidget(const MyApp());
    expect(find.byType(Scaffold), findsWidgets);
  }});
}}
"""

        return [
            {"path": "lib/main.dart", "content": main_dart, "language": "dart"},
            {"path": "pubspec.yaml", "content": self._pubspec(pkg_name, app_name), "language": "yaml"},
            {"path": "test/widget_test.dart", "content": widget_test, "language": "dart"},
            {
                "path": "README.md",
                "content": f"# {app_name}\n\nA Flutter app generated by AgentForge.\n\n## Run\n\n```\nflutter pub get\nflutter run\n```\n",
                "language": "markdown",
            },
        ]
