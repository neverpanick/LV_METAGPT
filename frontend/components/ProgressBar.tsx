"use client";
import { CheckCircle2, Circle, Loader2 } from "lucide-react";
import { cn } from "@/lib/utils";
import { PipelineStage } from "@/types";

const STAGES: { key: PipelineStage; label: string }[] = [
  { key: "pending",           label: "Requirement" },
  { key: "planning",          label: "Planning" },
  { key: "awaiting_approval", label: "Your Review" },
  { key: "building",          label: "Building" },
  { key: "testing",           label: "Testing" },
  { key: "done",              label: "Done" },
];

const ORDER: PipelineStage[] = STAGES.map((s) => s.key);

function stageIndex(s: PipelineStage) {
  const idx = ORDER.indexOf(s);
  return idx === -1 ? 0 : idx;
}

export default function ProgressBar({ stage }: { stage: PipelineStage }) {
  const current = stageIndex(stage);

  return (
    <div className="flex items-center gap-0 w-full overflow-x-auto">
      {STAGES.map((s, i) => {
        const isDone    = i < current;
        const isActive  = i === current;
        const isError   = stage === "error" && isActive;

        return (
          <div key={s.key} className="flex items-center flex-1 min-w-0">
            {/* Step */}
            <div className="flex flex-col items-center gap-1 flex-shrink-0">
              <div
                className={cn(
                  "w-7 h-7 rounded-full flex items-center justify-center transition-all",
                  isDone  && "bg-green-500 text-white",
                  isActive && !isError && "bg-indigo-600 text-white ring-4 ring-indigo-100",
                  isError && "bg-red-500 text-white",
                  !isDone && !isActive && "bg-slate-200 text-slate-400"
                )}
              >
                {isDone ? (
                  <CheckCircle2 className="h-4 w-4" />
                ) : isActive && !isError ? (
                  <Loader2 className="h-3.5 w-3.5 animate-spin" />
                ) : (
                  <Circle className="h-3.5 w-3.5" />
                )}
              </div>
              <span
                className={cn(
                  "text-xs font-medium whitespace-nowrap",
                  isDone  && "text-green-600",
                  isActive && !isError && "text-indigo-700",
                  isError && "text-red-600",
                  !isDone && !isActive && "text-slate-400"
                )}
              >
                {s.label}
              </span>
            </div>

            {/* Connector */}
            {i < STAGES.length - 1 && (
              <div
                className={cn(
                  "flex-1 h-0.5 mx-1 mt-[-14px] transition-all",
                  i < current ? "bg-green-400" : "bg-slate-200"
                )}
              />
            )}
          </div>
        );
      })}
    </div>
  );
}
