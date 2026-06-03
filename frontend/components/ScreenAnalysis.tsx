"use client";
import { useEffect, useState } from "react";
import { CheckCircle2, ChevronRight, Loader2, Pencil, RefreshCw, ZoomIn } from "lucide-react";
import { Button } from "@/components/ui/button";
import { api } from "@/lib/api";
import { useToast } from "@/hooks/use-toast";
import { cn } from "@/lib/utils";
import { ScreenSummary, ScreenSummaryPoint } from "@/types";

const API_BASE = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";

function screenUrl(path: string) {
  return `${API_BASE}/${path.replace(/\\/g, "/")}`;
}

// ── 10-point summary renderer ─────────────────────────────────────────────────

const POINT_LABELS: [keyof ScreenSummaryPoint, string][] = [
  ["screen_type",        "Screen Type"],
  ["main_purpose",       "Main Purpose"],
  ["ui_components",      "UI Components"],
  ["navigation_elements","Navigation Elements"],
  ["user_actions",       "User Actions"],
  ["data_displayed",     "Data Displayed"],
  ["data_collected",     "Data Collected"],
  ["connections",        "Connections to Other Screens"],
  ["visual_style",       "Visual Style"],
  ["special_features",   "Special Features"],
];

function SummaryCard({ summary, screenName }: { summary: ScreenSummaryPoint; screenName: string }) {
  return (
    <div className="space-y-3">
      <div className="border-b pb-2 mb-1">
        <p className="text-xs font-bold text-slate-400 uppercase tracking-wider">Screen Analysis</p>
        <h3 className="text-base font-bold text-slate-900">{screenName}</h3>
      </div>
      {POINT_LABELS.map(([key, label], i) => {
        const val = summary[key];
        if (!val || (Array.isArray(val) && val.length === 0)) return null;
        return (
          <div key={key} className="flex gap-3">
            <span className="w-5 h-5 rounded-full bg-indigo-100 text-indigo-700 text-xs font-bold flex items-center justify-center flex-shrink-0 mt-0.5">
              {i + 1}
            </span>
            <div className="flex-1 min-w-0">
              <p className="text-xs font-semibold text-slate-600 uppercase tracking-wide mb-0.5">{label}</p>
              {Array.isArray(val) ? (
                <ul className="space-y-0.5">
                  {(val as string[]).map((item, j) => (
                    <li key={j} className="flex items-start gap-1.5 text-sm text-slate-700">
                      <span className="mt-1.5 w-1 h-1 rounded-full bg-slate-400 flex-shrink-0" />
                      {item}
                    </li>
                  ))}
                </ul>
              ) : (
                <p className="text-sm text-slate-700">{String(val)}</p>
              )}
            </div>
          </div>
        );
      })}
    </div>
  );
}

// ── Scanning animation ────────────────────────────────────────────────────────

function ScanningAnimation() {
  const steps = [
    "Reading layout...",
    "Identifying components...",
    "Understanding user flow...",
    "Mapping navigation...",
    "Generating summary...",
  ];
  const [step, setStep] = useState(0);

  useEffect(() => {
    const t = setInterval(() => setStep((s) => Math.min(s + 1, steps.length - 1)), 1200);
    return () => clearInterval(t);
  }, []);

  return (
    <div className="flex flex-col items-center justify-center py-16 gap-4">
      <div className="relative w-16 h-16">
        <div className="absolute inset-0 rounded-full border-4 border-indigo-200 animate-ping" />
        <div className="absolute inset-2 rounded-full bg-indigo-600 flex items-center justify-center">
          <Loader2 className="h-6 w-6 text-white animate-spin" />
        </div>
      </div>
      <div className="text-center">
        <p className="text-sm font-semibold text-slate-700">{steps[step]}</p>
        <div className="flex gap-1 justify-center mt-2">
          {steps.map((_, i) => (
            <div key={i} className={cn("h-1 rounded-full transition-all", i <= step ? "w-6 bg-indigo-600" : "w-2 bg-slate-200")} />
          ))}
        </div>
      </div>
    </div>
  );
}

// ── Lightbox ──────────────────────────────────────────────────────────────────

function Lightbox({ src, onClose }: { src: string; onClose: () => void }) {
  return (
    <div className="fixed inset-0 z-50 bg-black/80 flex items-center justify-center p-4" onClick={onClose}>
      {/* eslint-disable-next-line @next/next/no-img-element */}
      <img src={src} alt="Screen" className="max-w-full max-h-full object-contain rounded-xl" onClick={(e) => e.stopPropagation()} />
    </div>
  );
}

// ── Main component ────────────────────────────────────────────────────────────

interface Props {
  projectId: number;
  screenPaths: string[];
  onAllConfirmed: () => void;
}

export default function ScreenAnalysis({ projectId, screenPaths, onAllConfirmed }: Props) {
  const { toast } = useToast();
  const total = screenPaths.length;

  const [summaries, setSummaries] = useState<Record<number, ScreenSummary>>({});
  const [current, setCurrent] = useState(1);
  const [analysing, setAnalysing] = useState(false);
  const [showCorrection, setShowCorrection] = useState(false);
  const [correctionText, setCorrectionText] = useState("");
  const [reanalysing, setReanalysing] = useState(false);
  const [comparison, setComparison] = useState<{ old: ScreenSummaryPoint; new: ScreenSummaryPoint } | null>(null);
  const [lightbox, setLightbox] = useState<string | null>(null);
  const [editingName, setEditingName] = useState(false);
  const [nameInput, setNameInput] = useState("");

  const currentSummary = summaries[current];
  const allConfirmed = Object.values(summaries).filter((s) => s.confirmed).length === total;

  // Auto-analyse current screen when we arrive at it
  useEffect(() => {
    if (!summaries[current] && !analysing) {
      runAnalysis(current);
    }
  }, [current]);

  const runAnalysis = async (n: number) => {
    setAnalysing(true);
    setComparison(null);
    setShowCorrection(false);
    try {
      const result = await api.analyseOneScreen(projectId, n);
      setSummaries((prev) => ({ ...prev, [n]: result }));
      setNameInput(result.screen_name);
    } catch (e: unknown) {
      const msg = e instanceof Error ? e.message : "Analysis failed";
      toast({ title: "Analysis failed", description: msg, variant: "destructive" });
    } finally {
      setAnalysing(false);
    }
  };

  const handleConfirm = async () => {
    try {
      const updated = await api.confirmScreen(projectId, current);
      setSummaries((prev) => ({ ...prev, [current]: updated }));

      if (current < total) {
        setCurrent(current + 1);
        setComparison(null);
        setShowCorrection(false);
        setCorrectionText("");
      } else {
        // All screens confirmed
        onAllConfirmed();
      }
    } catch {
      toast({ title: "Could not confirm screen", variant: "destructive" });
    }
  };

  const handleCorrect = async () => {
    if (!correctionText.trim()) return;
    setReanalysing(true);
    try {
      const result = await api.correctScreen(projectId, current, correctionText.trim());
      setComparison({
        old: result.old_summary as unknown as ScreenSummaryPoint,
        new: result.new_summary as unknown as ScreenSummaryPoint,
      });
      setSummaries((prev) => ({ ...prev, [current]: result.screen }));
      setShowCorrection(false);
      setCorrectionText("");
    } catch {
      toast({ title: "Re-analysis failed", variant: "destructive" });
    } finally {
      setReanalysing(false);
    }
  };

  const handleRename = async () => {
    if (!nameInput.trim()) { setEditingName(false); return; }
    try {
      const updated = await api.renameScreen(projectId, current, nameInput.trim());
      setSummaries((prev) => ({ ...prev, [current]: updated }));
    } catch {}
    setEditingName(false);
  };

  const confirmedCount = Object.values(summaries).filter((s) => s.confirmed).length;
  const currentName = currentSummary?.screen_name || `Screen ${current}`;

  return (
    <div className="flex flex-col h-full bg-slate-50 overflow-hidden">
      {/* Progress bar */}
      <div className="bg-white border-b px-6 py-4 flex-shrink-0">
        <div className="flex items-center gap-1 overflow-x-auto pb-1">
          {Array.from({ length: total }, (_, i) => i + 1).map((n) => {
            const s = summaries[n];
            const done = s?.confirmed;
            const active = n === current;
            return (
              <div key={n} className="flex items-center gap-1 flex-shrink-0">
                <button
                  onClick={() => { if (s) { setCurrent(n); setComparison(null); } }}
                  className={cn(
                    "flex items-center gap-1.5 px-3 py-1.5 rounded-full text-xs font-medium transition-all",
                    done  ? "bg-green-100 text-green-700 cursor-pointer" :
                    active ? "bg-indigo-100 text-indigo-700 ring-2 ring-indigo-300" :
                    "bg-slate-100 text-slate-400"
                  )}
                >
                  {done ? (
                    <CheckCircle2 className="h-3.5 w-3.5" />
                  ) : active ? (
                    <span className="w-2 h-2 rounded-full bg-indigo-600 animate-pulse" />
                  ) : (
                    <span className="w-2 h-2 rounded-full bg-slate-300" />
                  )}
                  {s?.screen_name || `Screen ${n}`}
                </button>
                {n < total && <ChevronRight className="h-3 w-3 text-slate-300 flex-shrink-0" />}
              </div>
            );
          })}
          <div className="flex items-center gap-1 flex-shrink-0">
            <ChevronRight className="h-3 w-3 text-slate-300" />
            <span className="flex items-center gap-1.5 px-3 py-1.5 rounded-full text-xs font-medium bg-slate-100 text-slate-400">
              <span className="w-2 h-2 rounded-full bg-slate-300" />
              App Understanding
            </span>
          </div>
        </div>
        <p className="text-xs text-slate-500 mt-2">{confirmedCount} of {total} screens confirmed</p>
      </div>

      {/* Main content */}
      <div className="flex-1 flex gap-0 overflow-hidden">
        {/* Left — thumbnail */}
        <div className="w-[38%] flex-shrink-0 border-r bg-white flex flex-col overflow-hidden">
          <div className="flex-1 overflow-y-auto p-4">
            {/* Main thumbnail */}
            <div
              className="relative bg-slate-100 rounded-xl overflow-hidden border cursor-zoom-in mb-3 group"
              onClick={() => setLightbox(screenUrl(screenPaths[current - 1]))}
              style={{ aspectRatio: "9/16" }}
            >
              {/* eslint-disable-next-line @next/next/no-img-element */}
              <img
                src={screenUrl(screenPaths[current - 1])}
                alt={currentName}
                className="w-full h-full object-contain"
              />
              <div className="absolute inset-0 bg-black/0 group-hover:bg-black/10 transition-colors flex items-center justify-center opacity-0 group-hover:opacity-100">
                <ZoomIn className="h-8 w-8 text-white drop-shadow-lg" />
              </div>
            </div>

            {/* Screen name */}
            <div className="flex items-center gap-2 mb-4">
              {editingName ? (
                <input
                  value={nameInput}
                  onChange={(e) => setNameInput(e.target.value)}
                  onBlur={handleRename}
                  onKeyDown={(e) => e.key === "Enter" && handleRename()}
                  className="flex-1 text-sm font-medium border-b border-indigo-400 focus:outline-none bg-transparent"
                  autoFocus
                />
              ) : (
                <p className="text-sm font-semibold text-slate-700">
                  Screen {current} — {currentName}
                </p>
              )}
              <button onClick={() => { setEditingName(true); setNameInput(currentSummary?.screen_name || `Screen ${current}`); }} className="text-slate-400 hover:text-indigo-500">
                <Pencil className="h-3.5 w-3.5" />
              </button>
            </div>

            {/* Other screen thumbs */}
            <p className="text-xs font-semibold text-slate-400 uppercase tracking-wider mb-2">Other Screens</p>
            <div className="grid grid-cols-3 gap-2">
              {Array.from({ length: total }, (_, i) => i + 1)
                .filter((n) => n !== current)
                .map((n) => (
                  <button
                    key={n}
                    onClick={() => { if (summaries[n]) { setCurrent(n); setComparison(null); setShowCorrection(false); } }}
                    className={cn("relative rounded-lg overflow-hidden border aspect-[9/16] opacity-50 hover:opacity-80 transition-opacity", summaries[n]?.confirmed ? "border-green-400" : "border-slate-200")}
                  >
                    {/* eslint-disable-next-line @next/next/no-img-element */}
                    <img src={screenUrl(screenPaths[n - 1])} alt="" className="w-full h-full object-cover" />
                    {summaries[n]?.confirmed && (
                      <div className="absolute top-1 right-1 w-4 h-4 bg-green-500 rounded-full flex items-center justify-center">
                        <CheckCircle2 className="h-2.5 w-2.5 text-white" />
                      </div>
                    )}
                    <div className="absolute bottom-0 inset-x-0 bg-black/50 text-white text-[9px] text-center py-0.5">
                      {summaries[n]?.screen_name || `Scr ${n}`}
                    </div>
                  </button>
                ))}
            </div>
          </div>
        </div>

        {/* Right — analysis */}
        <div className="flex-1 flex flex-col overflow-hidden">
          <div className="flex-1 overflow-y-auto p-6">
            <div className="flex items-center gap-2 mb-4">
              <h2 className="text-lg font-bold text-slate-900">Understanding {currentName}</h2>
              {currentSummary && !analysing && (
                <button onClick={() => runAnalysis(current)} className="text-slate-400 hover:text-indigo-500" title="Re-analyse">
                  <RefreshCw className="h-4 w-4" />
                </button>
              )}
            </div>

            {analysing ? (
              <ScanningAnimation />
            ) : currentSummary ? (
              <>
                {comparison ? (
                  /* Side-by-side comparison after correction */
                  <div className="grid grid-cols-2 gap-4 mb-6">
                    <div className="bg-red-50 border border-red-200 rounded-xl p-4 opacity-70">
                      <p className="text-xs font-bold text-red-600 uppercase mb-3">Previous Summary</p>
                      <SummaryCard summary={comparison.old} screenName={currentName} />
                    </div>
                    <div className="bg-green-50 border border-green-200 rounded-xl p-4">
                      <p className="text-xs font-bold text-green-600 uppercase mb-3">Updated Summary</p>
                      <SummaryCard summary={comparison.new} screenName={currentName} />
                    </div>
                  </div>
                ) : (
                  <div className="bg-white border rounded-xl p-5 mb-4 shadow-sm">
                    <SummaryCard summary={currentSummary.summary} screenName={currentName} />
                  </div>
                )}

                {/* Correction form */}
                {showCorrection && (
                  <div className="bg-amber-50 border border-amber-200 rounded-xl p-4 mb-4">
                    <label className="text-sm font-semibold text-amber-800 block mb-2">
                      What did we misunderstand about this screen?
                    </label>
                    <textarea
                      value={correctionText}
                      onChange={(e) => setCorrectionText(e.target.value)}
                      placeholder="e.g. The button on the right is not a login button, it is a guest access button..."
                      className="w-full px-3 py-2 text-sm border border-amber-300 rounded-lg resize-none focus:outline-none focus:ring-2 focus:ring-amber-400 bg-white"
                      rows={3}
                    />
                    <div className="flex gap-2 mt-2">
                      <Button variant="outline" size="sm" onClick={() => { setShowCorrection(false); setCorrectionText(""); }}>Cancel</Button>
                      <Button
                        size="sm"
                        onClick={handleCorrect}
                        disabled={reanalysing || !correctionText.trim()}
                        className="bg-amber-600 hover:bg-amber-700 text-white gap-1.5"
                      >
                        {reanalysing ? <><Loader2 className="h-3.5 w-3.5 animate-spin" /> Re-analysing…</> : "Re-analyse with my correction"}
                      </Button>
                    </div>
                  </div>
                )}
              </>
            ) : null}
          </div>

          {/* Action buttons */}
          {currentSummary && !analysing && (
            <div className="border-t bg-white px-6 py-4 flex gap-3 flex-shrink-0">
              <Button
                onClick={handleConfirm}
                className="flex-1 bg-green-600 hover:bg-green-700 text-white h-11 text-sm font-semibold gap-2"
              >
                <CheckCircle2 className="h-4 w-4" />
                {current < total ? `✓ Correct — Move to Screen ${current + 1}` : "✓ Correct — All Screens Done"}
              </Button>
              {!showCorrection && (
                <Button
                  variant="outline"
                  onClick={() => setShowCorrection(true)}
                  className="border-amber-300 text-amber-700 hover:bg-amber-50 h-11 text-sm"
                >
                  Something is wrong
                </Button>
              )}
            </div>
          )}
        </div>
      </div>

      {lightbox && <Lightbox src={lightbox} onClose={() => setLightbox(null)} />}
    </div>
  );
}
