"use client";

import { useEffect, useState } from "react";
import {
  CheckCircle2,
  Eye,
  EyeOff,
  Key,
  Loader2,
  Save,
  Settings as SettingsIcon,
  Sliders,
  XCircle,
} from "lucide-react";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import AppShell from "@/components/AppShell";
import { api } from "@/lib/api";
import { useToast } from "@/hooks/use-toast";
import type { AppSettings, TestConnectionResult, VerifyToolResult } from "@/types";
import { cn } from "@/lib/utils";

export default function SettingsPage() {
  const { toast } = useToast();
  const [settings, setSettings] = useState<AppSettings | null>(null);
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [showKey, setShowKey] = useState(false);
  const [testing, setTesting] = useState(false);
  const [testResult, setTestResult] = useState<TestConnectionResult | null>(null);
  const [verifyingFlutter, setVerifyingFlutter] = useState(false);
  const [flutterResult, setFlutterResult] = useState<VerifyToolResult | null>(null);
  const [verifyingAndroid, setVerifyingAndroid] = useState(false);
  const [androidResult, setAndroidResult] = useState<VerifyToolResult | null>(null);

  useEffect(() => {
    api.getSettings()
      .then((s) => setSettings(s))
      .catch(() => toast({ title: "Could not load settings", variant: "destructive" }))
      .finally(() => setLoading(false));
  }, [toast]);

  const update = <K extends keyof AppSettings>(key: K, value: AppSettings[K]) => {
    setSettings((s) => (s ? { ...s, [key]: value } : s));
  };

  const save = async () => {
    if (!settings) return;
    setSaving(true);
    try {
      const next = await api.updateSettings(settings);
      setSettings(next);
      toast({ title: "Settings saved" });
    } catch (err) {
      const msg = err instanceof Error ? err.message : "Save failed";
      toast({ title: "Could not save settings", description: msg, variant: "destructive" });
    } finally {
      setSaving(false);
    }
  };

  const testConnection = async () => {
    if (!settings) return;
    setTesting(true);
    setTestResult(null);
    try {
      const res = await api.testConnection(settings.anthropic_api_key, settings.default_model);
      setTestResult(res);
    } catch (err) {
      setTestResult({ ok: false, model: settings.default_model, error: err instanceof Error ? err.message : "Test failed" });
    } finally {
      setTesting(false);
    }
  };

  const verifyFlutter = async () => {
    setVerifyingFlutter(true);
    setFlutterResult(null);
    try {
      await api.updateSettings({ flutter_sdk_path: settings?.flutter_sdk_path || "" });
      const res = await api.verifyFlutter();
      setFlutterResult(res);
    } catch (err) {
      setFlutterResult({ ok: false, error: err instanceof Error ? err.message : "Verify failed" });
    } finally {
      setVerifyingFlutter(false);
    }
  };

  const verifyAndroid = async () => {
    setVerifyingAndroid(true);
    setAndroidResult(null);
    try {
      await api.updateSettings({ android_sdk_path: settings?.android_sdk_path || "" });
      const res = await api.verifyAndroid();
      setAndroidResult(res);
    } catch (err) {
      setAndroidResult({ ok: false, error: err instanceof Error ? err.message : "Verify failed" });
    } finally {
      setVerifyingAndroid(false);
    }
  };

  if (loading || !settings) {
    return (
      <AppShell title="Settings">
        <div className="flex items-center justify-center py-20">
          <Loader2 className="h-8 w-8 animate-spin text-slate-400" />
        </div>
      </AppShell>
    );
  }

  return (
    <AppShell title="Settings" subtitle="Configure API, build defaults, and preferences">
      <div className="max-w-4xl mx-auto px-6 py-6 space-y-6 pb-12">
        {/* Section 1 — API */}
        <Section icon={<Key className="h-4 w-4" />} title="API Configuration" subtitle="Connect to Anthropic and pick your default model">
          <Row label="Anthropic API Key">
            <div className="flex gap-2">
              <div className="relative flex-1">
                <Input
                  type={showKey ? "text" : "password"}
                  value={settings.anthropic_api_key}
                  onChange={(e) => update("anthropic_api_key", e.target.value)}
                  placeholder="sk-ant-..."
                  className="h-9 pr-9 font-mono text-sm"
                />
                <button
                  type="button"
                  onClick={() => setShowKey((v) => !v)}
                  className="absolute right-2 top-1/2 -translate-y-1/2 text-slate-400 hover:text-slate-700"
                  aria-label={showKey ? "Hide" : "Show"}
                >
                  {showKey ? <EyeOff className="h-4 w-4" /> : <Eye className="h-4 w-4" />}
                </button>
              </div>
              <Button
                variant="outline"
                onClick={testConnection}
                disabled={testing}
                className="h-9 text-xs gap-1.5"
              >
                {testing ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : "Test Connection"}
              </Button>
            </div>
            {testResult && (
              <div className={cn("flex items-center gap-1.5 text-xs mt-2", testResult.ok ? "text-emerald-700" : "text-red-700")}>
                {testResult.ok ? <CheckCircle2 className="h-3.5 w-3.5" /> : <XCircle className="h-3.5 w-3.5" />}
                {testResult.ok
                  ? `Connected — ${testResult.model}`
                  : `Not connected — ${testResult.error || "check your key"}`}
              </div>
            )}
          </Row>

          <Row label="Default Model">
            <RadioGroup
              value={settings.default_model}
              onChange={(v) => update("default_model", v)}
              options={[
                { v: "claude-sonnet-4-6", l: "claude-sonnet-4-6",      hint: "Recommended" },
                { v: "claude-opus-4-7",   l: "claude-opus-4-7",        hint: "More powerful, slower" },
                { v: "claude-haiku-4-5",  l: "claude-haiku-4-5-20251001", hint: "Faster, less powerful" },
              ]}
            />
          </Row>

          <Row label="Max tokens per agent">
            <div className="flex items-center gap-3">
              <input
                type="range"
                min={512}
                max={8192}
                step={256}
                value={settings.max_tokens_per_agent}
                onChange={(e) => update("max_tokens_per_agent", parseInt(e.target.value))}
                className="flex-1 accent-indigo-600"
              />
              <span className="w-16 text-sm font-mono text-slate-700 text-right">{settings.max_tokens_per_agent}</span>
            </div>
          </Row>
        </Section>

        {/* Section 2 — Build Defaults */}
        <Section icon={<Sliders className="h-4 w-4" />} title="Build Defaults" subtitle="Preselect platform, SDK paths, and identifiers for new projects">
          <Row label="Default platform">
            <SelectField
              value={settings.default_platform}
              onChange={(v) => update("default_platform", v as AppSettings["default_platform"])}
              options={[
                { v: "web",         l: "Web" },
                { v: "mobile",      l: "Mobile" },
                { v: "desktop",     l: "Desktop" },
                { v: "mobile_web",  l: "Mobile + Web" },
                { v: "desktop_web", l: "Desktop + Web" },
                { v: "all",         l: "All Platforms" },
              ]}
            />
          </Row>
          <Row label="Default backend">
            <SelectField
              value={settings.default_backend}
              onChange={(v) => update("default_backend", v)}
              options={[
                { v: "python", l: "Python / FastAPI" },
                { v: "node",   l: "Node.js" },
              ]}
            />
          </Row>
          <Row label="Default frontend">
            <SelectField
              value={settings.default_frontend}
              onChange={(v) => update("default_frontend", v)}
              options={[
                { v: "typescript", l: "TypeScript" },
                { v: "javascript", l: "JavaScript" },
              ]}
            />
          </Row>
          <Row label="Flutter SDK path">
            <div className="flex gap-2">
              <Input
                value={settings.flutter_sdk_path}
                onChange={(e) => update("flutter_sdk_path", e.target.value)}
                placeholder="/Users/you/flutter/bin/flutter"
                className="h-9 font-mono text-sm"
              />
              <Button
                variant="outline"
                onClick={verifyFlutter}
                disabled={verifyingFlutter}
                className="h-9 text-xs"
              >
                {verifyingFlutter ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : "Verify Flutter"}
              </Button>
            </div>
            {flutterResult && (
              <pre className={cn(
                "mt-2 text-[11px] font-mono whitespace-pre-wrap rounded-md border p-2 max-h-40 overflow-auto",
                flutterResult.ok ? "border-emerald-200 bg-emerald-50 text-emerald-900" : "border-red-200 bg-red-50 text-red-900"
              )}>
                {flutterResult.stdout || flutterResult.stderr || flutterResult.error}
              </pre>
            )}
          </Row>
          <Row label="Android SDK path">
            <div className="flex gap-2">
              <Input
                value={settings.android_sdk_path}
                onChange={(e) => update("android_sdk_path", e.target.value)}
                placeholder="~/Library/Android/sdk"
                className="h-9 font-mono text-sm"
              />
              <Button
                variant="outline"
                onClick={verifyAndroid}
                disabled={verifyingAndroid}
                className="h-9 text-xs"
              >
                {verifyingAndroid ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : "Verify Android SDK"}
              </Button>
            </div>
            {androidResult && (
              <pre className={cn(
                "mt-2 text-[11px] font-mono whitespace-pre-wrap rounded-md border p-2 max-h-40 overflow-auto",
                androidResult.ok ? "border-emerald-200 bg-emerald-50 text-emerald-900" : "border-red-200 bg-red-50 text-red-900"
              )}>
                {androidResult.stdout || androidResult.stderr || androidResult.error}
              </pre>
            )}
          </Row>
          <Row label="Default app ID prefix">
            <Input
              value={settings.default_app_id_prefix}
              onChange={(e) => update("default_app_id_prefix", e.target.value)}
              placeholder="com.yourcompany"
              className="h-9 font-mono text-sm"
            />
          </Row>
        </Section>

        {/* Section 3 — Preferences */}
        <Section icon={<SettingsIcon className="h-4 w-4" />} title="Preferences" subtitle="Customize the AgentForge experience">
          <Row label="Theme">
            <SelectField
              value={settings.theme}
              onChange={(v) => update("theme", v as AppSettings["theme"])}
              options={[
                { v: "light",  l: "Light" },
                { v: "dark",   l: "Dark" },
                { v: "system", l: "System" },
              ]}
            />
          </Row>
          <Row label="Agent conversation speed">
            <RadioGroup
              value={settings.conversation_speed}
              onChange={(v) => update("conversation_speed", v as AppSettings["conversation_speed"])}
              options={[
                { v: "fast",    l: "Fast",    hint: "Chunks stream quickly" },
                { v: "natural", l: "Natural", hint: "Feels like real typing" },
                { v: "slow",    l: "Slow",    hint: "Easier to read" },
              ]}
            />
          </Row>
          <Row label="Auto-approve brainstorm">
            <Toggle value={settings.auto_approve_brainstorm} onChange={(v) => update("auto_approve_brainstorm", v)} hint="Skip approval for simple projects" />
          </Row>
          <Row label="Max bug fix iterations">
            <SelectField
              value={String(settings.max_bug_fix_iterations)}
              onChange={(v) => update("max_bug_fix_iterations", parseInt(v) || 2)}
              options={[1, 2, 3, 4, 5].map((n) => ({ v: String(n), l: String(n) }))}
            />
          </Row>
          <Row label="Notification sound">
            <Toggle value={settings.notification_sound} onChange={(v) => update("notification_sound", v)} />
          </Row>
          <Row label="Save conversation history">
            <Toggle value={settings.save_conversation_history} onChange={(v) => update("save_conversation_history", v)} />
          </Row>
          <Row label="Auto-save interval">
            <SelectField
              value={String(settings.auto_save_interval_secs)}
              onChange={(v) => update("auto_save_interval_secs", parseInt(v) || 60)}
              options={[
                { v: "30",  l: "30 seconds" },
                { v: "60",  l: "1 minute" },
                { v: "300", l: "5 minutes" },
              ]}
            />
          </Row>
        </Section>

        {/* Save bar */}
        <div className="sticky bottom-0 bg-white border-t -mx-6 px-6 py-4 flex justify-end">
          <Button onClick={save} disabled={saving} className="bg-indigo-600 hover:bg-indigo-700 gap-2">
            {saving ? <Loader2 className="h-4 w-4 animate-spin" /> : <Save className="h-4 w-4" />}
            Save Settings
          </Button>
        </div>
      </div>
    </AppShell>
  );
}

// ── pieces ────────────────────────────────────────────────────────────────────

function Section({ icon, title, subtitle, children }: { icon: React.ReactNode; title: string; subtitle?: string; children: React.ReactNode }) {
  return (
    <section className="bg-white border border-slate-200 rounded-2xl overflow-hidden">
      <div className="px-5 py-4 border-b bg-slate-50/50 flex items-center gap-2.5">
        <div className="w-7 h-7 rounded-lg bg-indigo-100 text-indigo-700 flex items-center justify-center">{icon}</div>
        <div>
          <h3 className="text-sm font-semibold text-slate-900">{title}</h3>
          {subtitle && <p className="text-xs text-slate-500">{subtitle}</p>}
        </div>
      </div>
      <div className="px-5 py-4 space-y-4">{children}</div>
    </section>
  );
}

function Row({ label, children }: { label: string; children: React.ReactNode }) {
  return (
    <div className="grid grid-cols-1 sm:grid-cols-3 gap-3 items-start">
      <div className="text-sm font-medium text-slate-700 sm:pt-2">{label}</div>
      <div className="sm:col-span-2">{children}</div>
    </div>
  );
}

function RadioGroup({ value, onChange, options }: { value: string; onChange: (v: string) => void; options: Array<{ v: string; l: string; hint?: string }> }) {
  return (
    <div className="space-y-1">
      {options.map((o) => (
        <label key={o.v} className="flex items-center gap-2.5 px-3 py-1.5 rounded-lg hover:bg-slate-50 cursor-pointer">
          <input
            type="radio"
            checked={value === o.v}
            onChange={() => onChange(o.v)}
            className="accent-indigo-600"
          />
          <span className="text-sm text-slate-700">{o.l}</span>
          {o.hint && <span className="text-xs text-slate-400">({o.hint})</span>}
        </label>
      ))}
    </div>
  );
}

function SelectField({ value, onChange, options }: { value: string; onChange: (v: string) => void; options: Array<{ v: string; l: string }> }) {
  return (
    <select
      value={value}
      onChange={(e) => onChange(e.target.value)}
      className="w-full h-9 text-sm border border-slate-200 rounded-md px-2 bg-white focus:outline-none focus:ring-2 focus:ring-indigo-300"
    >
      {options.map((o) => (
        <option key={o.v} value={o.v}>{o.l}</option>
      ))}
    </select>
  );
}

function Toggle({ value, onChange, hint }: { value: boolean; onChange: (v: boolean) => void; hint?: string }) {
  return (
    <div className="flex items-center gap-3">
      <button
        type="button"
        onClick={() => onChange(!value)}
        className={cn(
          "relative inline-flex h-6 w-11 rounded-full transition-colors",
          value ? "bg-indigo-600" : "bg-slate-200"
        )}
        aria-pressed={value}
      >
        <span
          className={cn(
            "inline-block h-5 w-5 transform rounded-full bg-white shadow transition-transform mt-0.5",
            value ? "translate-x-5" : "translate-x-0.5"
          )}
        />
      </button>
      {hint && <span className="text-xs text-slate-500">{hint}</span>}
    </div>
  );
}
