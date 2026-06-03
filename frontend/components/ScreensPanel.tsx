"use client";
import { useState } from "react";
import { ChevronLeft, ChevronRight, ImageIcon } from "lucide-react";
import { cn } from "@/lib/utils";

const API = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";

function screenUrl(path: string) {
  // path is like "uploads/7/screen_1.png" — serve via backend static files
  return `${API}/${path.replace(/\\/g, "/")}`;
}

function screenName(path: string, i: number) {
  const file = path.split(/[/\\]/).pop() || "";
  const name = file.replace(/\.[^.]+$/, "").replace(/_/g, " ");
  return name || `Screen ${i + 1}`;
}

interface Props {
  screenPaths: string[];
}

export default function ScreensPanel({ screenPaths }: Props) {
  const [open, setOpen] = useState(false);

  if (!screenPaths || screenPaths.length === 0) return null;

  return (
    <div className={cn(
      "flex-shrink-0 bg-white border-l flex flex-col transition-all duration-200",
      open ? "w-48" : "w-8"
    )}>
      {/* Toggle */}
      <button
        onClick={() => setOpen((v) => !v)}
        className="h-10 flex items-center justify-center text-slate-400 hover:text-slate-600 border-b flex-shrink-0"
        title={open ? "Collapse screens" : "Expand screens"}
      >
        {open ? <ChevronRight className="h-4 w-4" /> : <ChevronLeft className="h-4 w-4" />}
      </button>

      {open && (
        <div className="flex-1 overflow-y-auto p-2 space-y-3">
          <p className="text-[10px] font-semibold text-slate-400 uppercase tracking-wider px-1">
            Screens ({screenPaths.length})
          </p>
          {screenPaths.map((path, i) => (
            <div key={i} className="space-y-1">
              <div className="aspect-[9/16] bg-slate-100 rounded-lg overflow-hidden border">
                {/* eslint-disable-next-line @next/next/no-img-element */}
                <img
                  src={screenUrl(path)}
                  alt={screenName(path, i)}
                  className="w-full h-full object-cover"
                  onError={(e) => {
                    (e.target as HTMLImageElement).style.display = "none";
                  }}
                />
              </div>
              <p className="text-[10px] text-slate-500 text-center truncate px-1">
                {i + 1}. {screenName(path, i)}
              </p>
            </div>
          ))}
        </div>
      )}

      {!open && (
        <div className="flex-1 flex flex-col items-center gap-2 pt-2">
          <ImageIcon className="h-4 w-4 text-slate-300" />
          <div className="w-4 h-4 bg-indigo-600 rounded-full flex items-center justify-center">
            <span className="text-[8px] text-white font-bold">{screenPaths.length}</span>
          </div>
        </div>
      )}
    </div>
  );
}
