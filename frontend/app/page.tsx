"use client";

import { useEffect, useMemo, useState } from "react";
import { useRouter } from "next/navigation";
import {
  ArrowLeft,
  ArrowRight,
  Check,
  ChevronDown,
  ChevronUp,
  Loader2,
  Sparkles,
  Wrench,
} from "lucide-react";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Textarea } from "@/components/ui/textarea";
import ScreenUpload from "@/components/ScreenUpload";
import { api } from "@/lib/api";
import { useToast } from "@/hooks/use-toast";
import { cn } from "@/lib/utils";
import type { Platform, SubOptions, TechStack } from "@/types";

// ── Platform cards ────────────────────────────────────────────────────────────

interface PlatformCard {
  id: Platform;
  icon: string;
  title: string;
  tech: string;
  desc: string;
  color: keyof typeof COLOR;
  note?: string;
}

const COLOR = {
  blue:   { ring: "ring-blue-500",   border: "border-blue-300",   bg: "bg-blue-50",   text: "text-blue-700",   dot: "bg-blue-500" },
  green:  { ring: "ring-emerald-500", border: "border-emerald-300", bg: "bg-emerald-50", text: "text-emerald-700", dot: "bg-emerald-500" },
  purple: { ring: "ring-purple-500", border: "border-purple-300", bg: "bg-purple-50", text: "text-purple-700", dot: "bg-purple-500" },
  amber:  { ring: "ring-amber-500",  border: "border-amber-300",  bg: "bg-amber-50",  text: "text-amber-700",  dot: "bg-amber-500" },
  pink:   { ring: "ring-pink-500",   border: "border-pink-300",   bg: "bg-pink-50",   text: "text-pink-700",   dot: "bg-pink-500" },
  teal:   { ring: "ring-teal-500",   border: "border-teal-300",   bg: "bg-teal-50",   text: "text-teal-700",   dot: "bg-teal-500" },
};

const PLATFORMS: PlatformCard[] = [
  { id: "web",         icon: "🌐",     title: "Web App",       tech: "React + Next.js",        desc: "Works on any browser, any device",       color: "blue" },
  { id: "mobile",      icon: "📱",     title: "Mobile App",    tech: "Flutter (Android + iOS)", desc: "APK + AAB for Play Store",               color: "green" },
  { id: "desktop",     icon: "🖥️",     title: "Desktop App",   tech: "Electron + React",       desc: "Windows EXE installer",                  color: "purple" },
  { id: "mobile_web",  icon: "📱🌐",   title: "Mobile + Web",  tech: "Flutter + Next.js",      desc: "Two apps, one requirement",              color: "amber" },
  { id: "desktop_web", icon: "🖥️🌐",   title: "Desktop + Web", tech: "Electron + Next.js",     desc: "Desktop and web together",               color: "pink" },
  { id: "all",         icon: "🌐📱🖥️", title: "All Platforms", tech: "Web + Mobile + Desktop", desc: "Build once, deploy everywhere",          color: "teal", note: "Takes 15–20 minutes" },
];

const WEB_TECHS: { id: TechStack; label: string; hint?: string }[] = [
  { id: "auto",            label: "Let AgentForge decide", hint: "CTO picks the best stack" },
  { id: "nextjs_react",    label: "Next.js + React + FastAPI", hint: "Recommended" },
  { id: "vuejs_nuxt",      label: "Vue.js + Nuxt + Node.js" },
  { id: "angular",         label: "Angular + Java Spring" },
  { id: "react_django",    label: "React + Django" },
  { id: "html_php",        label: "Plain HTML + PHP" },
  { id: "html_css_js",     label: "Plain HTML + CSS + JS" },
  { id: "full_custom",     label: "Full Custom — I will specify" },
];

const MOBILE_TECHS: { id: TechStack; label: string; hint?: string }[] = [
  { id: "flutter_fastapi",    label: "Flutter + FastAPI", hint: "Recommended" },
  { id: "react_native_node",  label: "React Native + Node.js" },
];

const DESKTOP_TECHS: { id: TechStack; label: string; hint?: string }[] = [
  { id: "electron_react",  label: "Electron + React", hint: "Recommended" },
  { id: "tauri_react",     label: "Tauri + React" },
  { id: "python_tkinter",  label: "Python + Tkinter" },
  { id: "python_pyqt",     label: "Python + PyQt" },
];

const API_TECHS: { id: TechStack; label: string }[] = [
  { id: "api_fastapi",      label: "FastAPI" },
  { id: "api_node_express", label: "Node.js Express" },
  { id: "api_django_rest",  label: "Django REST" },
];

const platformIncludesWeb = (p: Platform) => p === "web" || p === "mobile_web" || p === "desktop_web" || p === "all";
const platformIncludesMobile = (p: Platform) => p === "mobile" || p === "mobile_web" || p === "all";
const platformIncludesDesktop = (p: Platform) => p === "desktop" || p === "desktop_web" || p === "all";

// ── Component ─────────────────────────────────────────────────────────────────

export default function HomePage() {
  const router = useRouter();
  const { toast } = useToast();

  // step 1 — platform
  const [platform, setPlatform] = useState<Platform | null>(null);
  const [webTech, setWebTech] = useState<TechStack>("auto");
  const [customStackText, setCustomStackText] = useState("");
  const [mobileDebugApk, setMobileDebugApk] = useState(true);
  const [mobileReleaseApk, setMobileReleaseApk] = useState(true);
  const [mobileAab, setMobileAab] = useState(true);
  const [mobileAppId, setMobileAppId] = useState("com.yourcompany.appname");
  const [mobileVersionName, setMobileVersionName] = useState("1.0.0");
  const [mobileVersionCode, setMobileVersionCode] = useState(1);
  const [desktopExeInstaller, setDesktopExeInstaller] = useState(true);
  const [desktopPortable, setDesktopPortable] = useState(true);
  const [desktopAppName, setDesktopAppName] = useState("MyApp");
  const [desktopVersion, setDesktopVersion] = useState("1.0.0");
  const [desktopPublisher, setDesktopPublisher] = useState("Your Company");
  const [advancedOpen, setAdvancedOpen] = useState(false);
  const [backendLang, setBackendLang] = useState("python");
  const [frontendLang, setFrontendLang] = useState("typescript");
  const [database, setDatabase] = useState("sqlite");

  // step 2 — requirement
  const [step, setStep] = useState<1 | 2>(1);
  const [requirement, setRequirement] = useState("");
  const [screens, setScreens] = useState<File[]>([]);
  const [showScreens, setShowScreens] = useState(false);
  const [loading, setLoading] = useState(false);

  // Prefill from saved settings (default app id prefix)
  useEffect(() => {
    api.getSettings().then((s) => {
      if (s.default_app_id_prefix) {
        setMobileAppId((cur) => (cur === "com.yourcompany.appname" ? `${s.default_app_id_prefix}.appname` : cur));
      }
      if (s.default_backend) setBackendLang(s.default_backend);
      if (s.default_frontend) setFrontendLang(s.default_frontend);
    }).catch(() => {});
  }, []);

  const showWebOpts = !!platform && platformIncludesWeb(platform);
  const showMobileOpts = !!platform && platformIncludesMobile(platform);
  const showDesktopOpts = !!platform && platformIncludesDesktop(platform);

  const techStack: TechStack = useMemo(() => {
    if (!platform) return "nextjs_react";
    if (platform === "mobile") return "auto";
    if (platform === "desktop") return "auto";
    return webTech;
  }, [platform, webTech]);

  const subOptions: SubOptions = useMemo(() => {
    const so: SubOptions = {};
    if (showMobileOpts) {
      so.mobile_debug_apk = mobileDebugApk;
      so.mobile_release_apk = mobileReleaseApk;
      so.mobile_aab = mobileAab;
    }
    if (showDesktopOpts) {
      so.desktop_exe_installer = desktopExeInstaller;
      so.desktop_portable_exe = desktopPortable;
    }
    if (showWebOpts) {
      so.web_tech = webTech;
    }
    return so;
  }, [showMobileOpts, showDesktopOpts, showWebOpts, mobileDebugApk, mobileReleaseApk, mobileAab, desktopExeInstaller, desktopPortable, webTech]);

  const handleStart = async () => {
    if (!platform || !requirement.trim()) {
      toast({ title: "Please describe your app first.", variant: "destructive" });
      return;
    }
    setLoading(true);
    try {
      const fd = new FormData();
      let finalRequirement = requirement.trim();
      if (techStack === "full_custom" && customStackText.trim()) {
        finalRequirement += `\n\n--- Custom tech stack request ---\n${customStackText.trim()}`;
      }
      fd.append("requirement", finalRequirement);
      fd.append("platform", platform);
      fd.append("tech_stack", techStack);
      fd.append("sub_options", JSON.stringify(subOptions));
      fd.append("app_id", showMobileOpts ? mobileAppId : (showDesktopOpts ? `desktop.${desktopAppName.replace(/\s+/g, "")}` : ""));
      fd.append("version_name", showMobileOpts ? mobileVersionName : (showDesktopOpts ? desktopVersion : "1.0.0"));
      fd.append("version_code", String(showMobileOpts ? mobileVersionCode : 1));
      fd.append("backend_language", backendLang);
      fd.append("frontend_language", frontendLang);
      screens.forEach((f) => fd.append("screens", f));
      const project = await api.createProject(fd);
      router.push(`/project/${project.id}`);
    } catch (err: unknown) {
      const msg = err instanceof Error ? err.message : "Something went wrong. Please try again.";
      toast({ title: "Could not start the build", description: msg, variant: "destructive" });
      setLoading(false);
    }
  };

  // ── Render: Step 1 — Platform selection ────────────────────────────────────

  if (step === 1) {
    return (
      <main className="min-h-screen bg-gradient-to-br from-slate-50 via-white to-indigo-50">
        <div className="max-w-5xl mx-auto px-4 py-12">
          <div className="text-center mb-10">
            <div className="inline-flex items-center gap-2 mb-4">
              <div className="w-10 h-10 rounded-2xl bg-indigo-600 flex items-center justify-center">
                <span className="text-white font-bold">AF</span>
              </div>
              <span className="text-lg font-bold text-slate-900">AgentForge</span>
            </div>
            <h1 className="text-3xl md:text-4xl font-bold text-slate-900 mb-3">
              What would you like to build today?
            </h1>
            <p className="text-slate-600 max-w-xl mx-auto">
              AgentForge will assemble the right team for your chosen platform.
            </p>
          </div>

          {/* Platform cards */}
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-4 mb-8">
            {PLATFORMS.map((p) => {
              const c = COLOR[p.color];
              const selected = platform === p.id;
              return (
                <button
                  key={p.id}
                  onClick={() => setPlatform(p.id)}
                  className={cn(
                    "relative text-left bg-white border rounded-2xl p-5 transition-all duration-200",
                    "hover:-translate-y-0.5 hover:shadow-lg",
                    selected
                      ? `border-2 ${c.border} shadow-lg ring-2 ${c.ring} ring-offset-2`
                      : "border-slate-200 shadow-sm"
                  )}
                >
                  {selected && (
                    <span className={cn("absolute top-3 right-3 w-6 h-6 rounded-full flex items-center justify-center text-white", c.dot)}>
                      <Check className="h-4 w-4" />
                    </span>
                  )}
                  <div className="text-3xl mb-3">{p.icon}</div>
                  <h3 className="font-bold text-slate-900 text-base mb-0.5">{p.title}</h3>
                  <p className={cn("text-xs font-medium mb-2", c.text)}>{p.tech}</p>
                  <p className="text-xs text-slate-500 leading-relaxed">{p.desc}</p>
                  {p.note && (
                    <p className="text-[10px] text-slate-400 mt-2 italic">{p.note}</p>
                  )}
                </button>
              );
            })}
          </div>

          {/* Sub-options */}
          {platform && (
            <div className="bg-white border border-slate-200 rounded-2xl p-6 mb-6 space-y-6">
              {showWebOpts && (
                <div>
                  <p className="text-sm font-semibold text-slate-700 mb-3">Choose your approach</p>
                  <div className="space-y-1.5">
                    {WEB_TECHS.map((t) => (
                      <label key={t.id} className="flex items-center gap-2.5 px-3 py-2 rounded-lg hover:bg-slate-50 cursor-pointer">
                        <input
                          type="radio"
                          name="webTech"
                          checked={webTech === t.id}
                          onChange={() => setWebTech(t.id)}
                          className="accent-indigo-600"
                        />
                        <span className="text-sm text-slate-700">{t.label}</span>
                        {t.hint && <span className="text-xs text-indigo-600 font-medium">({t.hint})</span>}
                      </label>
                    ))}
                  </div>
                  {webTech === "full_custom" && (
                    <div className="mt-3">
                      <label className="text-xs font-semibold text-slate-600 mb-1.5 block">
                        Describe your exact tech stack requirements
                      </label>
                      <textarea
                        value={customStackText}
                        onChange={(e) => setCustomStackText(e.target.value)}
                        placeholder="e.g. Use Svelte on the frontend, Rails on the backend, Redis for caching, and deploy on Fly.io"
                        className="w-full text-sm border border-slate-200 rounded-lg p-2 resize-none focus:outline-none focus:ring-2 focus:ring-indigo-300"
                        rows={3}
                      />
                      <p className="text-xs text-slate-400 mt-1">CTO agent will read this and adapt the build.</p>
                    </div>
                  )}
                </div>
              )}

              {showMobileOpts && (
                <div>
                  <p className="text-sm font-semibold text-slate-700 mb-3">Mobile outputs</p>
                  <div className="space-y-1.5 mb-4">
                    <Check2 label="Debug APK — test on device" checked={mobileDebugApk} onChange={setMobileDebugApk} />
                    <Check2 label="Release APK — share with testers" checked={mobileReleaseApk} onChange={setMobileReleaseApk} />
                    <Check2 label="AAB Bundle — Google Play Store" checked={mobileAab} onChange={setMobileAab} />
                  </div>
                  <p className="text-sm font-semibold text-slate-700 mb-2">App details</p>
                  <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
                    <Field label="App ID" value={mobileAppId} onChange={setMobileAppId} placeholder="com.yourcompany.appname" />
                    <Field label="Version name" value={mobileVersionName} onChange={setMobileVersionName} placeholder="1.0.0" />
                    <Field label="Version code" value={String(mobileVersionCode)} onChange={(v) => setMobileVersionCode(Math.max(1, parseInt(v) || 1))} placeholder="1" />
                  </div>
                </div>
              )}

              {showDesktopOpts && (
                <div>
                  <p className="text-sm font-semibold text-slate-700 mb-3">Desktop outputs</p>
                  <div className="space-y-1.5 mb-4">
                    <Check2 label="EXE Installer — Windows setup" checked={desktopExeInstaller} onChange={setDesktopExeInstaller} />
                    <Check2 label="Portable EXE — no install needed" checked={desktopPortable} onChange={setDesktopPortable} />
                  </div>
                  <p className="text-sm font-semibold text-slate-700 mb-2">App details</p>
                  <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
                    <Field label="App name" value={desktopAppName} onChange={setDesktopAppName} placeholder="MyApp" />
                    <Field label="Version" value={desktopVersion} onChange={setDesktopVersion} placeholder="1.0.0" />
                    <Field label="Publisher" value={desktopPublisher} onChange={setDesktopPublisher} placeholder="Your Company" />
                  </div>
                </div>
              )}

              {platform === "all" && (
                <div className="rounded-xl border border-teal-200 bg-teal-50 px-4 py-3 text-sm text-teal-800">
                  ⏱ Estimated time: <strong>~20 minutes</strong> across all platforms.
                </div>
              )}

              {/* Advanced toggle */}
              <div>
                <button
                  onClick={() => setAdvancedOpen((v) => !v)}
                  className="flex items-center gap-1.5 text-xs font-medium text-indigo-600 hover:text-indigo-800"
                >
                  <Wrench className="h-3.5 w-3.5" />
                  {advancedOpen ? "Hide" : "Advanced"} — override tech stack
                  {advancedOpen ? <ChevronUp className="h-3.5 w-3.5" /> : <ChevronDown className="h-3.5 w-3.5" />}
                </button>
                {advancedOpen && (
                  <div className="mt-3 grid grid-cols-1 sm:grid-cols-3 gap-3 p-4 rounded-xl bg-slate-50 border border-slate-200">
                    <SelectField
                      label="Backend"
                      value={backendLang}
                      onChange={setBackendLang}
                      options={[
                        { value: "python",  label: "Python / FastAPI" },
                        { value: "node",    label: "Node.js" },
                        { value: "java",    label: "Java" },
                        { value: "go",      label: "Go" },
                      ]}
                    />
                    <SelectField
                      label="Frontend"
                      value={frontendLang}
                      onChange={setFrontendLang}
                      options={[
                        { value: "typescript", label: "TypeScript" },
                        { value: "javascript", label: "JavaScript" },
                        { value: "dart",       label: "Dart" },
                      ]}
                    />
                    <SelectField
                      label="Database"
                      value={database}
                      onChange={setDatabase}
                      options={[
                        { value: "sqlite",     label: "SQLite" },
                        { value: "postgresql", label: "PostgreSQL" },
                        { value: "mongodb",    label: "MongoDB" },
                      ]}
                    />
                  </div>
                )}
              </div>
            </div>
          )}

          {/* Continue button */}
          {platform && (
            <div className="flex justify-end">
              <Button
                onClick={() => setStep(2)}
                className="bg-indigo-600 hover:bg-indigo-700 h-12 px-6 text-sm font-semibold gap-2"
              >
                Continue — Set up your requirement
                <ArrowRight className="h-4 w-4" />
              </Button>
            </div>
          )}
        </div>
      </main>
    );
  }

  // ── Render: Step 2 — Requirement ───────────────────────────────────────────

  const card = PLATFORMS.find((p) => p.id === platform)!;
  const c = COLOR[card.color];

  return (
    <main className="min-h-screen bg-gradient-to-br from-slate-50 via-white to-indigo-50">
      <div className="max-w-3xl mx-auto px-4 py-10">
        {/* Header */}
        <button
          onClick={() => setStep(1)}
          className="inline-flex items-center gap-1 text-sm text-slate-500 hover:text-slate-900 mb-6"
        >
          <ArrowLeft className="h-4 w-4" />
          Change platform
        </button>

        {/* Step progress */}
        <div className="flex items-center gap-2 mb-8">
          <StepDot done label="Choose Platform" />
          <StepLine done />
          <StepDot active label="Describe Your App" />
          <StepLine />
          <StepDot label="Upload Screens (optional)" />
        </div>

        {/* Selected platform recap */}
        <div className={cn("border rounded-2xl p-4 mb-6 flex items-center gap-3", c.border, c.bg)}>
          <div className="text-2xl">{card.icon}</div>
          <div className="flex-1 min-w-0">
            <p className="text-sm font-semibold text-slate-900">{card.title}</p>
            <p className={cn("text-xs font-medium", c.text)}>{card.tech}</p>
          </div>
        </div>

        {/* Requirement */}
        <div className="bg-white border border-slate-200 rounded-2xl p-6 shadow-sm space-y-5">
          <div>
            <label className="text-sm font-semibold text-slate-700 mb-2 block">
              What do you want to build?
            </label>
            <Textarea
              value={requirement}
              onChange={(e) => setRequirement(e.target.value)}
              placeholder="Describe your app idea in plain English. The more detail you give, the better the result — e.g. 'A task manager for small teams with Kanban boards, user accounts, and email notifications.'"
              className="min-h-[160px] text-base resize-none focus:ring-indigo-500"
              disabled={loading}
            />
            <p className="text-xs text-slate-400 mt-1.5">{requirement.length} characters</p>
          </div>

          <div>
            <button
              type="button"
              onClick={() => setShowScreens(!showScreens)}
              className="flex items-center gap-1.5 text-sm font-medium text-slate-600 hover:text-slate-900"
              disabled={loading}
            >
              {showScreens ? <ChevronUp className="h-4 w-4" /> : <ChevronDown className="h-4 w-4" />}
              {screens.length > 0
                ? `${screens.length} screen design${screens.length > 1 ? "s" : ""} uploaded`
                : "Upload screen designs (optional)"}
            </button>
            {showScreens && (
              <div className="mt-3">
                <ScreenUpload onChange={setScreens} />
              </div>
            )}
          </div>

          <Button
            onClick={handleStart}
            disabled={loading || !requirement.trim()}
            className="w-full h-12 text-base font-semibold bg-indigo-600 hover:bg-indigo-700 gap-2"
          >
            {loading ? (
              <>
                <Loader2 className="h-5 w-5 animate-spin" />
                Starting your build…
              </>
            ) : (
              <>
                <Sparkles className="h-5 w-5" />
                Start Building
              </>
            )}
          </Button>
        </div>
      </div>
    </main>
  );
}

// ── small helpers ─────────────────────────────────────────────────────────────

function Check2({ label, checked, onChange }: { label: string; checked: boolean; onChange: (v: boolean) => void }) {
  return (
    <label className="flex items-center gap-2.5 px-3 py-1.5 rounded-lg hover:bg-slate-50 cursor-pointer">
      <input
        type="checkbox"
        checked={checked}
        onChange={(e) => onChange(e.target.checked)}
        className="accent-indigo-600 w-4 h-4"
      />
      <span className="text-sm text-slate-700">{label}</span>
    </label>
  );
}

function Field({ label, value, onChange, placeholder }: { label: string; value: string; onChange: (v: string) => void; placeholder?: string }) {
  return (
    <div>
      <label className="text-xs font-semibold text-slate-500 mb-1 block">{label}</label>
      <Input
        value={value}
        onChange={(e) => onChange(e.target.value)}
        placeholder={placeholder}
        className="h-9 text-sm"
      />
    </div>
  );
}

function SelectField({ label, value, onChange, options }: { label: string; value: string; onChange: (v: string) => void; options: Array<{ value: string; label: string }> }) {
  return (
    <div>
      <label className="text-xs font-semibold text-slate-500 mb-1 block">{label}</label>
      <select
        value={value}
        onChange={(e) => onChange(e.target.value)}
        className="w-full h-9 text-sm border border-slate-200 rounded-md px-2 bg-white focus:outline-none focus:ring-2 focus:ring-indigo-300"
      >
        {options.map((o) => (
          <option key={o.value} value={o.value}>{o.label}</option>
        ))}
      </select>
    </div>
  );
}

function StepDot({ done, active, label }: { done?: boolean; active?: boolean; label: string }) {
  return (
    <div className="flex items-center gap-2">
      <span
        className={cn(
          "w-7 h-7 rounded-full flex items-center justify-center text-xs font-bold",
          done ? "bg-emerald-500 text-white" : active ? "bg-indigo-600 text-white" : "bg-slate-200 text-slate-500"
        )}
      >
        {done ? <Check className="h-3.5 w-3.5" /> : active ? "•" : ""}
      </span>
      <span className={cn("text-xs font-medium", done ? "text-emerald-700" : active ? "text-indigo-700" : "text-slate-400")}>
        {label}
      </span>
    </div>
  );
}

function StepLine({ done }: { done?: boolean }) {
  return <span className={cn("flex-1 h-px", done ? "bg-emerald-400" : "bg-slate-200")} />;
}
