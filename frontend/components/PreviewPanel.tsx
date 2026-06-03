"use client";

import { useEffect, useRef, useState } from "react";
import {
  AlertCircle,
  Camera,
  CheckCircle2,
  Copy,
  Download,
  ExternalLink,
  Loader2,
  Monitor,
  Power,
  RefreshCw,
  Send,
  Smartphone,
  Tablet,
  Wand2,
} from "lucide-react";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { api } from "@/lib/api";
import { useStore } from "@/lib/store";
import { useToast } from "@/hooks/use-toast";
import { cn } from "@/lib/utils";
import type { PreviewInfo } from "@/types";
import RunLocallyPanel from "./RunLocallyPanel";

const API_BASE = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";

type DeviceMode = "desktop" | "tablet" | "mobile";

const DEVICE_WIDTHS: Record<DeviceMode, string> = {
  desktop: "100%",
  tablet: "768px",
  mobile: "390px",
};

interface Props {
  projectId: number;
  platform: string;
  appName: string;
  hasCode: boolean;
  fixAgents: string[];
}

export default function PreviewPanel({ projectId, platform, appName, hasCode, fixAgents }: Props) {
  const { toast } = useToast();
  const {
    preview, setPreview,
    previewScreenshot, setPreviewScreenshot,
    previewFixes, appendPreviewFix,
  } = useStore();

  const [starting, setStarting] = useState(false);
  const [restarting, setRestarting] = useState(false);
  const [device, setDevice] = useState<DeviceMode>("desktop");
  const [feedback, setFeedback] = useState("");
  const [fixAgent, setFixAgent] = useState<string>("all");
  const [sending, setSending] = useState(false);
  const [mode, setMode] = useState<"live" | "local">("live");
  const iframeRef = useRef<HTMLIFrameElement>(null);

  // Initial fetch of status (in case we missed the WS event).
  // Only adopt the response if it actually describes a running preview —
  // otherwise the status endpoint returns {running:false,status:"stopped"} with
  // no preview_type, which would crash the render below.
  useEffect(() => {
    if (!projectId) return;
    api.previewStatus(projectId).then((p) => {
      if (p && p.preview_type) setPreview(p);
    }).catch(() => {});
  }, [projectId, setPreview]);

  const start = async () => {
    setStarting(true);
    try {
      const info = await api.startPreview(projectId);
      setPreview(info);
    } catch (err) {
      const msg = err instanceof Error ? err.message : "Preview failed";
      toast({ title: "Could not start preview", description: msg, variant: "destructive" });
    } finally {
      setStarting(false);
    }
  };

  const restart = async () => {
    setRestarting(true);
    try {
      const info = await api.restartPreview(projectId);
      setPreview(info);
      iframeRef.current?.contentWindow?.location.reload();
    } catch {
      toast({ title: "Restart failed", variant: "destructive" });
    } finally {
      setRestarting(false);
    }
  };

  const snap = async () => {
    try {
      const res = await api.takeScreenshot(projectId);
      if (res.ok && res.image) {
        setPreviewScreenshot(res.image);
      } else if (res.error) {
        toast({ title: "Screenshot failed", description: res.error, variant: "destructive" });
      }
    } catch (err) {
      toast({ title: "Screenshot failed", description: String(err), variant: "destructive" });
    }
  };

  const submitFeedback = async () => {
    const text = feedback.trim();
    if (!text) return;
    setSending(true);
    try {
      const role = fixAgent === "all" ? "FrontendDeveloper" : fixAgent;
      const prefix = `[Preview feedback — ${preview?.preview_type || "preview"}]\n`;
      const ctxBits: string[] = [];
      if (preview?.preview_url) ctxBits.push(`URL: ${preview.preview_url}`);
      if (preview?.port) ctxBits.push(`Port: ${preview.port}`);
      const ctxLine = ctxBits.length ? `(${ctxBits.join(", ")})\n` : "";
      await api.sendMessage(projectId, role, `${prefix}${ctxLine}${text}`);
      appendPreviewFix(text);
      setFeedback("");
      toast({ title: "Sent to the team", description: "Agent will respond in the chat feed." });
    } catch (err) {
      toast({ title: "Could not send feedback", description: String(err), variant: "destructive" });
    } finally {
      setSending(false);
    }
  };

  const downloadLabel =
    platform === "mobile" ? "APK + AAB + Source code" :
    platform === "desktop" ? "EXE installer + Source code" :
    "ZIP with source code";

  if (!hasCode) {
    return (
      <div className="h-full flex items-center justify-center p-8 text-center bg-slate-50">
        <div className="max-w-sm">
          <div className="text-4xl mb-3">🛠️</div>
          <h3 className="font-semibold text-slate-700 mb-1">Preview will appear once the build finishes</h3>
          <p className="text-xs text-slate-500">Agents are still working. The live preview opens automatically as soon as your app is ready.</p>
        </div>
      </div>
    );
  }

  return (
    <div className="h-full flex flex-col bg-slate-50">
      {/* Header */}
      <div className="bg-white border-b px-4 py-2.5 flex items-center gap-2">
        <div className="flex-1 min-w-0">
          <p className="text-xs text-slate-400 leading-none">{mode === "live" ? "Live Preview" : "Run on PC"}</p>
          <p className="text-sm font-semibold text-slate-800 truncate leading-tight">{appName}</p>
        </div>

        <div className="flex gap-0.5 bg-slate-100 rounded-md p-0.5 mr-1">
          <button
            onClick={() => setMode("live")}
            className={cn(
              "px-2 py-1 rounded-sm text-[11px] font-medium transition-colors",
              mode === "live" ? "bg-white text-slate-900 shadow-sm" : "text-slate-500 hover:text-slate-700"
            )}
          >
            Live preview
          </button>
          <button
            onClick={() => setMode("local")}
            className={cn(
              "px-2 py-1 rounded-sm text-[11px] font-medium transition-colors",
              mode === "local" ? "bg-white text-slate-900 shadow-sm" : "text-slate-500 hover:text-slate-700"
            )}
          >
            Run on my PC
          </button>
        </div>

        <span className="text-[10px] font-semibold px-2 py-0.5 rounded-full bg-indigo-100 text-indigo-700">
          {platform}
        </span>
        {preview && (
          <span
            className={cn(
              "inline-flex items-center gap-1 text-[10px] font-semibold px-2 py-0.5 rounded-full",
              preview.status === "ready"   ? "bg-emerald-100 text-emerald-700" :
              preview.status === "starting" ? "bg-amber-100 text-amber-700" :
              preview.status === "failed"   ? "bg-red-100 text-red-700" :
              "bg-slate-100 text-slate-700"
            )}
          >
            <span className={cn(
              "w-1.5 h-1.5 rounded-full",
              preview.status === "ready"   ? "bg-emerald-500" :
              preview.status === "starting" ? "bg-amber-500 animate-pulse" :
              "bg-red-500"
            )} />
            {preview.status}
          </span>
        )}

        {preview?.preview_type === "web" && (
          <div className="hidden sm:flex gap-0.5 bg-slate-100 rounded-md p-0.5 ml-2">
            <DeviceBtn label="Desktop" icon={<Monitor className="h-3.5 w-3.5" />} active={device === "desktop"} onClick={() => setDevice("desktop")} />
            <DeviceBtn label="Tablet"  icon={<Tablet className="h-3.5 w-3.5" />}  active={device === "tablet"}  onClick={() => setDevice("tablet")} />
            <DeviceBtn label="Mobile"  icon={<Smartphone className="h-3.5 w-3.5" />} active={device === "mobile"}  onClick={() => setDevice("mobile")} />
          </div>
        )}

        {(preview?.preview_type === "desktop_manual" || preview?.preview_type === "desktop") && (
          <Button variant="outline" size="sm" className="h-7 text-xs gap-1" onClick={snap}>
            <Camera className="h-3.5 w-3.5" />
            Screenshot
          </Button>
        )}

        {preview && (
          <Button variant="outline" size="sm" className="h-7 text-xs gap-1" onClick={restart} disabled={restarting}>
            {restarting ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <RefreshCw className="h-3.5 w-3.5" />}
            Restart
          </Button>
        )}

        {preview?.preview_url && (
          <a href={preview.preview_url} target="_blank" rel="noreferrer">
            <Button variant="outline" size="sm" className="h-7 text-xs gap-1">
              <ExternalLink className="h-3.5 w-3.5" />
              New tab
            </Button>
          </a>
        )}
      </div>

      {/* Body */}
      <div className="flex-1 overflow-auto">
        {mode === "local" ? (
          <RunLocallyPanel projectId={projectId} />
        ) : !preview ? (
          <div className="h-full flex flex-col items-center justify-center gap-3 p-8 text-center">
            <Wand2 className="h-8 w-8 text-indigo-400" />
            <p className="text-sm font-semibold text-slate-700">Ready to preview</p>
            <p className="text-xs text-slate-500 max-w-xs">Click the button below to extract your app, install dependencies, and start it locally.</p>
            <Button onClick={start} disabled={starting} className="bg-indigo-600 hover:bg-indigo-700 mt-2">
              {starting ? <Loader2 className="h-4 w-4 animate-spin mr-2" /> : <Power className="h-4 w-4 mr-2" />}
              {starting ? "Starting…" : "Start preview"}
            </Button>
          </div>
        ) : preview.status === "starting" ? (
          <div className="h-full flex flex-col items-center justify-center gap-3 p-8 text-center">
            <Loader2 className="h-8 w-8 animate-spin text-indigo-500" />
            <p className="text-sm font-semibold text-slate-700">Starting preview…</p>
            <p className="text-xs text-slate-500 max-w-xs">{preview.message}</p>
          </div>
        ) : preview.status === "failed" ? (
          <FailedView preview={preview} />
        ) : (() => {
          const t = preview.preview_type || "";
          if (t === "web" || t === "html") {
            return (
              <div className="h-full bg-white p-4 overflow-auto">
                <iframe
                  ref={iframeRef}
                  src={preview.preview_url || "about:blank"}
                  className="bg-white border rounded-lg shadow-sm mx-auto block"
                  style={{ width: DEVICE_WIDTHS[device], height: "100%", minHeight: 480 }}
                  title={`${appName} preview`}
                />
              </div>
            );
          }
          if (t.startsWith("mobile")) return <MobileView preview={preview} />;
          if (t.startsWith("desktop")) return <DesktopView preview={preview} screenshot={previewScreenshot} onSnap={snap} />;
          if (t === "api") return <ApiView preview={preview} />;
          return <ManualView preview={preview} />;
        })()}
      </div>

      {/* Feedback bar */}
      <div className="border-t bg-white p-3 space-y-2">
        <p className="text-xs text-slate-500">Something not right? Tell the agents.</p>
        <div className="flex gap-2">
          <Input
            value={feedback}
            onChange={(e) => setFeedback(e.target.value)}
            onKeyDown={(e) => e.key === "Enter" && submitFeedback()}
            placeholder="Describe the issue you see…"
            className="h-9 text-xs"
            disabled={sending}
          />
          <select
            value={fixAgent}
            onChange={(e) => setFixAgent(e.target.value)}
            className="h-9 text-xs border border-slate-200 rounded-md px-2 bg-white"
            disabled={sending}
          >
            <option value="all">All agents</option>
            {fixAgents.map((a) => (
              <option key={a} value={a}>{a}</option>
            ))}
          </select>
          <Button onClick={submitFeedback} disabled={sending || !feedback.trim()} size="sm" className="h-9 bg-indigo-600 hover:bg-indigo-700 text-xs gap-1">
            {sending ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <Send className="h-3.5 w-3.5" />}
            Send
          </Button>
        </div>

        {previewFixes.length > 0 && (
          <div className="text-[11px] text-slate-500 max-h-20 overflow-auto">
            <p className="font-semibold uppercase tracking-wide text-slate-400 text-[10px] mb-1">Fixes applied</p>
            <ul className="space-y-0.5">
              {previewFixes.slice(-5).map((f, i) => (
                <li key={i} className="flex items-start gap-1.5">
                  <CheckCircle2 className="h-3 w-3 text-emerald-500 flex-shrink-0 mt-0.5" />
                  <span className="truncate flex-1">{f.description}</span>
                  <span className="text-slate-400">{new Date(f.at).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" })}</span>
                </li>
              ))}
            </ul>
          </div>
        )}

        <div className="pt-2 border-t flex items-center justify-between gap-3">
          <span className="text-xs text-slate-500">Satisfied with your app?</span>
          <a href={`${API_BASE}/projects/${projectId}/download`} target="_blank" rel="noreferrer">
            <Button size="sm" className="h-9 bg-emerald-600 hover:bg-emerald-700 gap-2">
              <Download className="h-3.5 w-3.5" />
              Download My App
            </Button>
          </a>
        </div>
        <p className="text-[10px] text-slate-400 text-right">Includes: {downloadLabel}</p>
      </div>
    </div>
  );
}

// ── sub-views ───────────────────────────────────────────────────────────────

function DeviceBtn({ label, icon, active, onClick }: { label: string; icon: React.ReactNode; active: boolean; onClick: () => void }) {
  return (
    <button
      onClick={onClick}
      aria-label={label}
      className={cn(
        "flex items-center gap-1 px-2 py-1 rounded-sm text-[11px] font-medium transition-colors",
        active ? "bg-white text-slate-900 shadow-sm" : "text-slate-500 hover:text-slate-700"
      )}
    >
      {icon}
      <span className="hidden md:inline">{label}</span>
    </button>
  );
}

function FailedView({ preview }: { preview: PreviewInfo }) {
  const { toast } = useToast();
  return (
    <div className="p-6 max-w-2xl mx-auto">
      <div className="flex items-start gap-3 mb-4">
        <AlertCircle className="h-6 w-6 text-red-500 flex-shrink-0" />
        <div>
          <h3 className="font-semibold text-slate-900">Preview could not start automatically</h3>
          <p className="text-sm text-slate-600 mt-1">{preview.message}</p>
        </div>
      </div>
      <div className="bg-white border border-slate-200 rounded-2xl p-4">
        <p className="text-xs font-semibold text-slate-500 uppercase tracking-wide mb-2">Here is how to run it manually</p>
        <ol className="space-y-2">
          {(preview.instructions || []).map((step, i) => (
            <li key={i} className="text-xs flex items-start gap-2">
              <span className="w-5 h-5 rounded-full bg-indigo-100 text-indigo-700 text-[10px] font-bold flex items-center justify-center flex-shrink-0">{i + 1}</span>
              <code className="font-mono bg-slate-50 px-2 py-1 rounded text-slate-700 flex-1 break-all">{step}</code>
              <button
                onClick={() => { navigator.clipboard.writeText(step); toast({ title: "Copied" }); }}
                className="text-slate-400 hover:text-slate-700 flex-shrink-0"
                aria-label="Copy"
              >
                <Copy className="h-3 w-3" />
              </button>
            </li>
          ))}
        </ol>
      </div>
    </div>
  );
}

function MobileView({ preview }: { preview: PreviewInfo }) {
  const [tab, setTab] = useState<"web" | "qr">("web");
  const hasQr = !!preview.qr_code;
  const url = preview.preview_url || "";
  const lanUrl = preview.lan_url || url;
  return (
    <div className="h-full flex flex-col">
      <div className="flex gap-1 px-4 py-2 bg-white border-b">
        <TabBtn active={tab === "web"} onClick={() => setTab("web")}>Web preview</TabBtn>
        <TabBtn active={tab === "qr"}  onClick={() => setTab("qr")} disabled={!hasQr}>QR Code</TabBtn>
      </div>
      <div className="flex-1 overflow-auto">
        {tab === "web" ? (
          <div className="flex items-center justify-center h-full p-6">
            <div className="bg-slate-900 rounded-[28px] p-2 shadow-xl" style={{ width: 320 }}>
              <div className="bg-white rounded-[20px] overflow-hidden" style={{ height: 640 }}>
                <iframe src={url} className="w-full h-full" title="Mobile preview" />
              </div>
            </div>
          </div>
        ) : (
          <div className="flex flex-col items-center justify-center h-full gap-3 p-6">
            {preview.qr_code ? (
              <>
                {/* eslint-disable-next-line @next/next/no-img-element */}
                <img src={`data:image/png;base64,${preview.qr_code}`} alt="QR code" className="w-56 h-56 bg-white rounded-xl p-3 shadow" />
                <p className="text-sm font-semibold text-slate-700">Scan with your phone</p>
                <p className="text-xs text-slate-500">Both devices must be on the same WiFi</p>
                <p className="text-xs text-slate-500 font-mono">{lanUrl}</p>
              </>
            ) : (
              <p className="text-sm text-slate-500">QR code unavailable — install `qrcode[pil]` and restart the backend.</p>
            )}
          </div>
        )}
      </div>
    </div>
  );
}

function DesktopView({ preview, screenshot, onSnap }: { preview: PreviewInfo; screenshot: string | null; onSnap: () => void }) {
  return (
    <div className="h-full p-6 flex flex-col items-center gap-4">
      <p className="text-sm text-slate-700">{preview.message}</p>
      {screenshot ? (
        // eslint-disable-next-line @next/next/no-img-element
        <img src={`data:image/png;base64,${screenshot}`} alt="Desktop screenshot" className="max-w-full max-h-[60vh] rounded-lg border shadow" />
      ) : (
        <div className="w-full max-w-md bg-white border border-dashed rounded-2xl p-8 text-center">
          <Camera className="h-8 w-8 text-slate-300 mx-auto mb-2" />
          <p className="text-sm text-slate-500 mb-3">Click Screenshot above to capture the running app.</p>
          <Button onClick={onSnap} variant="outline" size="sm" className="gap-1.5">
            <Camera className="h-4 w-4" />
            Take screenshot
          </Button>
        </div>
      )}
      <div className="bg-white border border-slate-200 rounded-2xl p-4 max-w-md w-full">
        <p className="text-xs font-semibold text-slate-500 uppercase tracking-wide mb-2">To run the app</p>
        <ol className="space-y-1.5">
          {(preview.instructions || []).map((step, i) => (
            <li key={i} className="text-xs flex items-start gap-2">
              <span className="w-4 h-4 rounded-full bg-indigo-100 text-indigo-700 text-[9px] font-bold flex items-center justify-center flex-shrink-0">{i + 1}</span>
              <code className="font-mono bg-slate-50 px-1.5 py-0.5 rounded text-slate-700 text-[11px]">{step}</code>
            </li>
          ))}
        </ol>
      </div>
    </div>
  );
}

function ApiView({ preview }: { preview: PreviewInfo }) {
  return (
    <div className="h-full p-6 max-w-2xl mx-auto">
      <div className="bg-white border border-slate-200 rounded-2xl p-6">
        <h3 className="font-semibold text-slate-900 mb-2">API-only project</h3>
        <p className="text-sm text-slate-600 mb-4">{preview.message}</p>
        <ol className="space-y-2 mb-4">
          {(preview.instructions || []).map((step, i) => (
            <li key={i} className="text-xs flex items-start gap-2">
              <span className="w-5 h-5 rounded-full bg-indigo-100 text-indigo-700 text-[10px] font-bold flex items-center justify-center flex-shrink-0">{i + 1}</span>
              <code className="font-mono bg-slate-50 px-2 py-1 rounded text-slate-700 flex-1">{step}</code>
            </li>
          ))}
        </ol>
        {preview.preview_url && (
          <a href={preview.preview_url} target="_blank" rel="noreferrer">
            <Button className="w-full bg-indigo-600 hover:bg-indigo-700 gap-2">
              <ExternalLink className="h-4 w-4" />
              Open Swagger UI
            </Button>
          </a>
        )}
      </div>
    </div>
  );
}

function ManualView({ preview }: { preview: PreviewInfo }) {
  return (
    <div className="h-full p-6 max-w-2xl mx-auto">
      <div className="bg-white border border-slate-200 rounded-2xl p-6">
        <h3 className="font-semibold text-slate-900 mb-2">Run this app manually</h3>
        <p className="text-sm text-slate-600 mb-4">{preview.message}</p>
        <ol className="space-y-2">
          {(preview.instructions || []).map((step, i) => (
            <li key={i} className="text-xs flex items-start gap-2">
              <span className="w-5 h-5 rounded-full bg-indigo-100 text-indigo-700 text-[10px] font-bold flex items-center justify-center flex-shrink-0">{i + 1}</span>
              <span className="text-slate-700 flex-1">{step}</span>
            </li>
          ))}
        </ol>
      </div>
    </div>
  );
}

function TabBtn({ active, disabled, onClick, children }: { active: boolean; disabled?: boolean; onClick: () => void; children: React.ReactNode }) {
  return (
    <button
      onClick={onClick}
      disabled={disabled}
      className={cn(
        "px-3 py-1.5 text-xs font-medium rounded-md transition-colors",
        disabled ? "text-slate-300 cursor-not-allowed" :
        active ? "bg-indigo-50 text-indigo-700" : "text-slate-600 hover:bg-slate-50"
      )}
    >
      {children}
    </button>
  );
}
