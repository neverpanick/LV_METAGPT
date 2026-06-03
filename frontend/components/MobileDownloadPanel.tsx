"use client";

import { useEffect, useRef, useState } from "react";
import {
  AlertTriangle,
  CheckCircle2,
  Copy,
  Download,
  FolderOpen,
  Loader2,
  Package,
  RefreshCw,
  Shield,
  Smartphone,
  XCircle,
} from "lucide-react";

import { Button } from "@/components/ui/button";
import { api } from "@/lib/api";
import { useStore } from "@/lib/store";
import { useToast } from "@/hooks/use-toast";
import { cn } from "@/lib/utils";
import type { BuildArtifactInfo, Project } from "@/types";

const API_BASE = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";

interface Props {
  projectId: number;
  project: Project | null;
}

const ARTIFACTS: Array<{
  key: "debug_apk" | "release_apk" | "aab";
  title: string;
  icon: React.ReactNode;
  blurb: string;
  instructions: string;
  url: (id: number) => string;
  badge?: { label: string; cls: string };
}> = [
  {
    key: "debug_apk",
    title: "Debug APK",
    icon: <Smartphone className="h-5 w-5" />,
    blurb: "For testing on your own device.",
    instructions: "Enable “Install unknown apps”, transfer the APK to your phone, then install and test.",
    url: (id) => api.downloadApkDebugUrl(id),
  },
  {
    key: "release_apk",
    title: "Release APK",
    icon: <Smartphone className="h-5 w-5" />,
    blurb: "Signed build for sharing with testers.",
    instructions: "Share directly with testers — they install it on any Android device.",
    url: (id) => api.downloadApkReleaseUrl(id),
  },
  {
    key: "aab",
    title: "Google Play Bundle",
    icon: <Package className="h-5 w-5" />,
    blurb: "For Google Play Store submission.",
    instructions: "Upload this .aab to the Play Console — Google generates per-device APKs.",
    url: (id) => api.downloadAabUrl(id),
    badge: { label: "Play Store Ready", cls: "bg-emerald-100 text-emerald-700" },
  },
];

export default function MobileDownloadPanel({ projectId, project }: Props) {
  const { toast } = useToast();
  const {
    buildArtifacts, setBuildArtifacts,
    keystore, setKeystore,
    adbDevices, setAdbDevices,
  } = useStore();

  const [savedKeystore, setSavedKeystore] = useState(false);
  const [installing, setInstalling] = useState(false);
  const [rebuilding, setRebuilding] = useState(false);
  const [elapsed, setElapsed] = useState(0);
  const startRef = useRef<number | null>(null);

  const anyBuilding = Object.values(buildArtifacts).some((b) => b.status === "building");

  // Hydrate from REST on mount (covers reloads / missed WS events).
  useEffect(() => {
    if (!projectId) return;
    api.buildResults(projectId).then((r) => {
      if (r.builds && Object.keys(r.builds).length) setBuildArtifacts(r.builds);
    }).catch(() => {});
    api.listDevices(projectId).then((d) => setAdbDevices(d.devices || [])).catch(() => {});
    if (project?.code_data?.keystore && !keystore) {
      setKeystore(project.code_data.keystore as never);
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [projectId]);

  // Live build timer.
  useEffect(() => {
    if (anyBuilding) {
      if (startRef.current === null) startRef.current = Date.now();
      const t = setInterval(() => {
        setElapsed(Math.floor((Date.now() - (startRef.current as number)) / 1000));
      }, 1000);
      return () => clearInterval(t);
    }
    startRef.current = null;
  }, [anyBuilding]);

  const fmt = (s: number) => `${Math.floor(s / 60)}m ${String(s % 60).padStart(2, "0")}s`;

  const copy = (text: string) => {
    navigator.clipboard.writeText(text);
    toast({ title: "Copied" });
  };

  const rebuild = async () => {
    setRebuilding(true);
    try {
      await api.buildFlutter(projectId, ["debug_apk", "release_apk", "aab", "web"]);
      toast({ title: "Rebuild started", description: "Watch the progress below." });
    } catch (err) {
      toast({ title: "Could not start build", description: String(err), variant: "destructive" });
    } finally {
      setRebuilding(false);
    }
  };

  const refreshDevices = async () => {
    try {
      const d = await api.listDevices(projectId);
      setAdbDevices(d.devices || []);
      if (!d.devices?.length) toast({ title: "No device detected", description: "Connect an Android phone via USB with debugging enabled." });
    } catch { /* ignore */ }
  };

  const install = async () => {
    setInstalling(true);
    try {
      const res = await api.installOnDevice(projectId);
      toast({ title: "Installed", description: res.message });
    } catch (err) {
      toast({ title: "Install failed", description: String(err), variant: "destructive" });
    } finally {
      setInstalling(false);
    }
  };

  const debugReady = buildArtifacts["debug_apk"]?.status === "success" || buildArtifacts["debug_apk"]?.available;

  return (
    <div className="h-full overflow-auto bg-slate-50">
      <div className="max-w-3xl mx-auto p-5 space-y-4">
        {/* Header */}
        <div className="flex items-center justify-between">
          <div>
            <h2 className="text-lg font-bold text-slate-900">Your app is ready</h2>
            <p className="text-xs text-slate-500">Download installable Android builds for {project?.name || "your app"}.</p>
          </div>
          <div className="flex items-center gap-2">
            {anyBuilding && (
              <span className="inline-flex items-center gap-1.5 text-xs font-medium text-amber-700 bg-amber-50 px-2.5 py-1 rounded-full">
                <Loader2 className="h-3.5 w-3.5 animate-spin" />
                Building · {fmt(elapsed)}
              </span>
            )}
            <Button variant="outline" size="sm" className="h-8 gap-1 text-xs" onClick={rebuild} disabled={rebuilding || anyBuilding}>
              {rebuilding ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <RefreshCw className="h-3.5 w-3.5" />}
              Rebuild
            </Button>
          </div>
        </div>

        {/* Keystore warning */}
        {keystore && (
          <div className="rounded-2xl border border-amber-300 bg-amber-50 p-4">
            <div className="flex items-start gap-3">
              <AlertTriangle className="h-5 w-5 text-amber-600 flex-shrink-0 mt-0.5" />
              <div className="flex-1 min-w-0">
                <p className="font-semibold text-amber-900 text-sm">Save your keystore file</p>
                <p className="text-xs text-amber-800 mt-0.5">
                  You <strong>must</strong> keep this file safe. Without it you cannot ship updates to your
                  app on the Play Store — Google rejects an AAB signed with a different key.
                </p>
                <div className="mt-2 flex items-center gap-2">
                  <code className="text-[11px] font-mono bg-white/70 border border-amber-200 rounded px-2 py-1 text-amber-900 truncate flex-1">
                    {keystore.keystore_path}
                  </code>
                  <button onClick={() => copy(keystore.keystore_path)} className="text-amber-700 hover:text-amber-900" aria-label="Copy keystore path">
                    <Copy className="h-4 w-4" />
                  </button>
                </div>
                <div className="mt-3 flex items-center gap-2">
                  <Button
                    variant="outline" size="sm"
                    className="h-7 text-xs gap-1 bg-white"
                    onClick={() => api.openFolder(projectId).catch(() => toast({ title: "Could not open folder", variant: "destructive" }))}
                  >
                    <FolderOpen className="h-3.5 w-3.5" /> Open project folder
                  </Button>
                  <Button
                    size="sm"
                    className={cn("h-7 text-xs gap-1", savedKeystore ? "bg-emerald-600 hover:bg-emerald-700" : "bg-amber-600 hover:bg-amber-700")}
                    onClick={() => setSavedKeystore(true)}
                  >
                    {savedKeystore ? <><CheckCircle2 className="h-3.5 w-3.5" /> Saved</> : "I have saved it"}
                  </Button>
                </div>
              </div>
            </div>
          </div>
        )}

        {/* Artifact cards */}
        <div className="space-y-3">
          {ARTIFACTS.map((a) => (
            <ArtifactCard
              key={a.key}
              projectId={projectId}
              info={buildArtifacts[a.key]}
              meta={a}
            />
          ))}

          {/* Source download */}
          <div className="rounded-2xl border bg-white p-4 flex items-center gap-4">
            <div className="h-10 w-10 rounded-xl bg-slate-100 flex items-center justify-center text-slate-500">
              <Download className="h-5 w-5" />
            </div>
            <div className="flex-1 min-w-0">
              <p className="font-semibold text-slate-900 text-sm">Source code</p>
              <p className="text-xs text-slate-500">Complete, compilable Flutter project (android/, lib/, pubspec.yaml).</p>
            </div>
            <a href={api.downloadSourceUrl(projectId)} target="_blank" rel="noreferrer">
              <Button variant="outline" size="sm" className="h-8 gap-1 text-xs">
                <Download className="h-3.5 w-3.5" /> Download Source
              </Button>
            </a>
          </div>
        </div>

        {/* Install on connected device */}
        <div className="rounded-2xl border bg-white p-4">
          <div className="flex items-center justify-between mb-2">
            <p className="font-semibold text-slate-900 text-sm">Install on a connected device</p>
            <Button variant="ghost" size="sm" className="h-7 text-xs gap-1" onClick={refreshDevices}>
              <RefreshCw className="h-3.5 w-3.5" /> Refresh
            </Button>
          </div>
          {adbDevices.length === 0 ? (
            <p className="text-xs text-slate-500">
              No device connected. Plug in an Android phone via USB with USB debugging enabled, then click Refresh.
            </p>
          ) : (
            <div className="space-y-2">
              {adbDevices.map((d) => (
                <div key={d.serial} className="flex items-center gap-2 text-xs">
                  <Smartphone className="h-4 w-4 text-emerald-600" />
                  <span className="font-medium text-slate-800">{d.model}</span>
                  <span className="text-slate-400 font-mono">{d.serial}</span>
                </div>
              ))}
              <Button
                size="sm"
                className="h-8 gap-1 text-xs bg-indigo-600 hover:bg-indigo-700 mt-1"
                onClick={install}
                disabled={installing || !debugReady}
              >
                {installing ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <Smartphone className="h-3.5 w-3.5" />}
                Install Debug APK on device
              </Button>
              {!debugReady && <p className="text-[11px] text-slate-400">Debug APK must finish building first.</p>}
            </div>
          )}
        </div>

        {/* Google Play checklist */}
        {(buildArtifacts["aab"]?.status === "success" || buildArtifacts["aab"]?.available) && (
          <PlayChecklist project={project} />
        )}
      </div>
    </div>
  );
}

function ArtifactCard({
  projectId, info, meta,
}: {
  projectId: number;
  info?: BuildArtifactInfo;
  meta: typeof ARTIFACTS[number];
}) {
  const status = info?.status || "pending";
  const ready = status === "success" || info?.available;
  const failed = status === "failed";
  const building = status === "building";

  return (
    <div className="rounded-2xl border bg-white p-4">
      <div className="flex items-center gap-4">
        <div className={cn("h-10 w-10 rounded-xl flex items-center justify-center",
          ready ? "bg-emerald-50 text-emerald-600" : failed ? "bg-red-50 text-red-500" : "bg-slate-100 text-slate-500")}>
          {meta.icon}
        </div>
        <div className="flex-1 min-w-0">
          <div className="flex items-center gap-2">
            <p className="font-semibold text-slate-900 text-sm">{meta.title}</p>
            {meta.badge && ready && (
              <span className={cn("text-[10px] font-semibold px-2 py-0.5 rounded-full", meta.badge.cls)}>{meta.badge.label}</span>
            )}
            {ready && info?.file_size && <span className="text-[11px] text-slate-400">{info.file_size}</span>}
          </div>
          <p className="text-xs text-slate-500">{meta.blurb}</p>
        </div>
        <div className="flex-shrink-0">
          {building ? (
            <span className="inline-flex items-center gap-1.5 text-xs text-amber-700">
              <Loader2 className="h-3.5 w-3.5 animate-spin" />
              {typeof info?.percent === "number" ? `${info.percent}%` : "Building…"}
            </span>
          ) : ready ? (
            <a href={meta.url(projectId)} target="_blank" rel="noreferrer">
              <Button size="sm" className="h-8 gap-1 text-xs bg-emerald-600 hover:bg-emerald-700">
                <Download className="h-3.5 w-3.5" /> Download
              </Button>
            </a>
          ) : failed ? (
            <span className="inline-flex items-center gap-1 text-xs text-red-600"><XCircle className="h-3.5 w-3.5" /> Failed</span>
          ) : (
            <span className="text-xs text-slate-400">Pending</span>
          )}
        </div>
      </div>
      {building && (
        <div className="mt-3 h-1.5 bg-slate-100 rounded-full overflow-hidden">
          <div className="h-full bg-amber-400 transition-all" style={{ width: `${info?.percent ?? 8}%` }} />
        </div>
      )}
      {ready && <p className="text-[11px] text-slate-400 mt-2">{meta.instructions}</p>}
      {failed && info?.error && <p className="text-[11px] text-red-500 mt-2 break-words">{info.error}</p>}
    </div>
  );
}

function PlayChecklist({ project }: { project: Project | null }) {
  const confirmed = [
    "AAB signed with your keystore",
    `App ID: ${project?.app_id || "com.yourcompany.app"}`,
    `Version ${project?.version_name || "1.0.0"} (code: ${project?.version_code ?? 1})`,
    "Minimum Android 5.0 (API 21)",
  ];
  const todo = [
    "Go to play.google.com/console",
    "Create a new app",
    "Upload your AAB file",
    "Add 2+ screenshots",
    "Write a store description",
    "Set a content rating",
    "Submit for review (1–3 days)",
  ];
  return (
    <div className="rounded-2xl border border-emerald-200 bg-emerald-50/50 p-4">
      <div className="flex items-center gap-2 mb-3">
        <Shield className="h-4 w-4 text-emerald-600" />
        <p className="font-semibold text-slate-900 text-sm">Google Play checklist</p>
      </div>
      <ul className="space-y-1.5 mb-3">
        {confirmed.map((c) => (
          <li key={c} className="flex items-center gap-2 text-xs text-slate-700">
            <CheckCircle2 className="h-3.5 w-3.5 text-emerald-500 flex-shrink-0" /> {c}
          </li>
        ))}
      </ul>
      <p className="text-[11px] font-semibold uppercase tracking-wide text-slate-400 mb-1.5">Next steps</p>
      <ul className="space-y-1.5">
        {todo.map((t, i) => (
          <li key={t} className="flex items-center gap-2 text-xs text-slate-600">
            <span className="w-4 h-4 rounded border border-slate-300 flex items-center justify-center text-[9px] text-slate-400 flex-shrink-0">{i + 1}</span>
            {t}
          </li>
        ))}
      </ul>
    </div>
  );
}
