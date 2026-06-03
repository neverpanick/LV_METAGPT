"use client";

import { useEffect, useRef, useState } from "react";
import {
  AlertTriangle,
  Download,
  Loader2,
  Monitor,
  Package,
  RefreshCw,
  XCircle,
} from "lucide-react";

import { Button } from "@/components/ui/button";
import { api } from "@/lib/api";
import { useStore } from "@/lib/store";
import { useToast } from "@/hooks/use-toast";
import { cn } from "@/lib/utils";
import type { BuildArtifactInfo, Project } from "@/types";

interface Props {
  projectId: number;
  project: Project | null;
}

const ARTIFACTS: Array<{
  key: "portable_exe" | "installer_exe";
  title: string;
  icon: React.ReactNode;
  blurb: string;
  instructions: string;
  url: (id: number) => string;
}> = [
  {
    key: "portable_exe",
    title: "Portable .exe",
    icon: <Monitor className="h-5 w-5" />,
    blurb: "Single-file executable — no installation required.",
    instructions: "Double-click to run on any Windows PC. Nothing to install; copy it anywhere.",
    url: (id) => api.downloadPortableExeUrl(id),
  },
  {
    key: "installer_exe",
    title: "Installer .exe",
    icon: <Package className="h-5 w-5" />,
    blurb: "Windows setup wizard (Start-menu + desktop shortcuts).",
    instructions: "Run the setup wizard to install the app with shortcuts and an uninstaller.",
    url: (id) => api.downloadInstallerExeUrl(id),
  },
];

export default function DesktopDownloadPanel({ projectId, project }: Props) {
  const { toast } = useToast();
  const { buildArtifacts, setBuildArtifacts } = useStore();
  const [rebuilding, setRebuilding] = useState(false);
  const [elapsed, setElapsed] = useState(0);
  const startRef = useRef<number | null>(null);

  const anyBuilding = Object.values(buildArtifacts).some((b) => b.status === "building");

  useEffect(() => {
    if (!projectId) return;
    api.buildResults(projectId).then((r) => {
      if (r.builds && Object.keys(r.builds).length) setBuildArtifacts(r.builds);
    }).catch(() => {});
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [projectId]);

  useEffect(() => {
    if (anyBuilding) {
      if (startRef.current === null) startRef.current = Date.now();
      const t = setInterval(() => setElapsed(Math.floor((Date.now() - (startRef.current as number)) / 1000)), 1000);
      return () => clearInterval(t);
    }
    startRef.current = null;
  }, [anyBuilding]);

  const fmt = (s: number) => `${Math.floor(s / 60)}m ${String(s % 60).padStart(2, "0")}s`;

  const rebuild = async () => {
    setRebuilding(true);
    try {
      await api.buildDesktop(projectId, ["portable_exe", "installer_exe"]);
      toast({ title: "Rebuild started", description: "Watch the progress below." });
    } catch (err) {
      toast({ title: "Could not start build", description: String(err), variant: "destructive" });
    } finally {
      setRebuilding(false);
    }
  };

  return (
    <div className="h-full overflow-auto bg-slate-50">
      <div className="max-w-3xl mx-auto p-5 space-y-4">
        <div className="flex items-center justify-between">
          <div>
            <h2 className="text-lg font-bold text-slate-900">Your app is ready</h2>
            <p className="text-xs text-slate-500">Download the Windows build for {project?.name || "your app"}.</p>
          </div>
          <div className="flex items-center gap-2">
            {anyBuilding && (
              <span className="inline-flex items-center gap-1.5 text-xs font-medium text-amber-700 bg-amber-50 px-2.5 py-1 rounded-full">
                <Loader2 className="h-3.5 w-3.5 animate-spin" /> Building · {fmt(elapsed)}
              </span>
            )}
            <Button variant="outline" size="sm" className="h-8 gap-1 text-xs" onClick={rebuild} disabled={rebuilding || anyBuilding}>
              {rebuilding ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <RefreshCw className="h-3.5 w-3.5" />}
              Rebuild
            </Button>
          </div>
        </div>

        <div className="space-y-3">
          {ARTIFACTS.map((a) => (
            <ArtifactCard key={a.key} projectId={projectId} info={buildArtifacts[a.key]} meta={a} />
          ))}

          {/* Source download */}
          <div className="rounded-2xl border bg-white p-4 flex items-center gap-4">
            <div className="h-10 w-10 rounded-xl bg-slate-100 flex items-center justify-center text-slate-500">
              <Download className="h-5 w-5" />
            </div>
            <div className="flex-1 min-w-0">
              <p className="font-semibold text-slate-900 text-sm">Source code</p>
              <p className="text-xs text-slate-500">Complete Python project + installer.iss (build it yourself with Inno Setup).</p>
            </div>
            <a href={api.downloadSourceUrl(projectId)} target="_blank" rel="noreferrer">
              <Button variant="outline" size="sm" className="h-8 gap-1 text-xs">
                <Download className="h-3.5 w-3.5" /> Download Source
              </Button>
            </a>
          </div>
        </div>

        <p className="text-[11px] text-slate-400">
          Built with PyInstaller (Python + Tkinter). The portable .exe is self-contained and needs no install.
        </p>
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
  const unavailable = status === "unavailable";
  const building = status === "building";

  return (
    <div className="rounded-2xl border bg-white p-4">
      <div className="flex items-center gap-4">
        <div className={cn("h-10 w-10 rounded-xl flex items-center justify-center",
          ready ? "bg-emerald-50 text-emerald-600" : failed ? "bg-red-50 text-red-500" :
          unavailable ? "bg-amber-50 text-amber-600" : "bg-slate-100 text-slate-500")}>
          {meta.icon}
        </div>
        <div className="flex-1 min-w-0">
          <div className="flex items-center gap-2">
            <p className="font-semibold text-slate-900 text-sm">{meta.title}</p>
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
          ) : unavailable ? (
            <span className="inline-flex items-center gap-1 text-xs text-amber-600"><AlertTriangle className="h-3.5 w-3.5" /> Not available</span>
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
      {unavailable && info?.error && <p className="text-[11px] text-amber-600 mt-2 break-words">{info.error}</p>}
      {failed && info?.error && <p className="text-[11px] text-red-500 mt-2 break-words">{info.error}</p>}
    </div>
  );
}
