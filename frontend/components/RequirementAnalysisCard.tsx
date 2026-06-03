"use client";

import { useEffect, useState } from "react";
import { ChevronDown, ChevronUp, X } from "lucide-react";
import { useStore } from "@/lib/store";
import { cn } from "@/lib/utils";

const COMPLEXITY_BADGE: Record<string, string> = {
  Simple: "bg-emerald-100 text-emerald-700",
  Medium: "bg-amber-100 text-amber-700",
  Complex: "bg-orange-100 text-orange-700",
  Enterprise: "bg-red-100 text-red-700",
};

export default function RequirementAnalysisCard() {
  const analysis = useStore((s) => s.requirementAnalysis);
  const stage = useStore((s) => s.pipelineStage);
  const setAnalysis = useStore((s) => s.setRequirementAnalysis);
  const [collapsed, setCollapsed] = useState(false);

  // Auto-dismiss once we move past planning (approval / build / etc.)
  useEffect(() => {
    if (analysis && (stage === "awaiting_approval" || stage === "building" || stage === "testing" || stage === "documenting" || stage === "previewing" || stage === "done")) {
      setCollapsed(true);
    }
  }, [analysis, stage]);

  if (!analysis) return null;

  const complexity = String(analysis.complexity || "Medium");
  const category = String(analysis.app_category || "App");
  const subCategory = String(analysis.sub_category || "");
  const estimated = Number(analysis.estimated_minutes || 0);
  const features = (analysis.key_features_detected as string[]) || [];
  const platform = String(analysis.platform_recommendation || "");
  const platformReason = String(analysis.platform_reason || "");
  const stack = (analysis.tech_stack_recommendation as Record<string, string>) || {};
  const integrations = (analysis.special_integrations as string[]) || [];
  const questions = (analysis.clarifying_questions as string[]) || [];
  const badge = COMPLEXITY_BADGE[complexity] || COMPLEXITY_BADGE.Medium;

  if (collapsed) {
    return (
      <div className="mb-3 rounded-xl border border-indigo-100 bg-indigo-50/60 px-3 py-2 flex items-center gap-2 text-xs">
        <span className="text-[10px] font-semibold uppercase tracking-wider text-indigo-600">Analysis</span>
        <span className="text-slate-700 font-medium truncate flex-1">{category}{subCategory && ` · ${subCategory}`}</span>
        <span className={cn("text-[10px] font-semibold px-1.5 py-0.5 rounded-full", badge)}>{complexity}</span>
        {estimated > 0 && <span className="text-[10px] text-slate-500">~{estimated}m</span>}
        <button
          onClick={() => setCollapsed(false)}
          className="text-slate-400 hover:text-indigo-600 ml-1"
          aria-label="Expand"
        >
          <ChevronDown className="h-3.5 w-3.5" />
        </button>
        <button
          onClick={() => setAnalysis(null)}
          className="text-slate-400 hover:text-red-500"
          aria-label="Dismiss"
        >
          <X className="h-3.5 w-3.5" />
        </button>
      </div>
    );
  }

  return (
    <div className="mb-4 rounded-2xl border border-indigo-100 bg-gradient-to-br from-indigo-50 to-purple-50 p-4 shadow-sm relative">
      <div className="flex items-start justify-between gap-3 mb-3">
        <div className="flex-1 min-w-0">
          <p className="text-[10px] font-semibold uppercase tracking-wider text-indigo-600">Requirement Analysis</p>
          <p className="text-base font-bold text-slate-900 leading-tight">{category}{subCategory && <span className="text-slate-500 font-medium"> · {subCategory}</span>}</p>
        </div>
        <div className="text-right flex-shrink-0">
          <span className={cn("inline-block text-[10px] font-semibold px-2 py-0.5 rounded-full", badge)}>{complexity}</span>
          {estimated > 0 && <p className="text-[10px] text-slate-500 mt-1">~{estimated} min</p>}
        </div>
        <div className="flex flex-col gap-1 flex-shrink-0">
          <button
            onClick={() => setCollapsed(true)}
            className="text-slate-400 hover:text-indigo-600"
            aria-label="Collapse"
          >
            <ChevronUp className="h-4 w-4" />
          </button>
          <button
            onClick={() => setAnalysis(null)}
            className="text-slate-400 hover:text-red-500"
            aria-label="Dismiss"
          >
            <X className="h-4 w-4" />
          </button>
        </div>
      </div>

      {features.length > 0 && (
        <div className="mb-3">
          <p className="text-[10px] font-semibold uppercase tracking-wider text-slate-500 mb-1.5">Key features detected</p>
          <div className="flex flex-wrap gap-1.5">
            {features.slice(0, 12).map((f, i) => (
              <span key={i} className="text-[11px] bg-white border border-indigo-100 text-slate-700 px-2 py-0.5 rounded-full">✓ {f}</span>
            ))}
          </div>
        </div>
      )}

      {(stack.frontend || stack.backend || stack.database) && (
        <div className="mb-3 text-[11px] text-slate-700">
          <p className="text-[10px] font-semibold uppercase tracking-wider text-slate-500 mb-1.5">Recommended stack</p>
          {stack.frontend && <p>Frontend: <strong>{stack.frontend}</strong></p>}
          {stack.backend && <p>Backend: <strong>{stack.backend}</strong></p>}
          {stack.database && <p>Database: <strong>{stack.database}</strong></p>}
        </div>
      )}

      {platform && (
        <p className="text-[11px] text-slate-700 mb-3">
          Platform: <strong>{platform}</strong>{platformReason && <span className="text-slate-500"> — {platformReason}</span>}
        </p>
      )}

      {integrations.length > 0 && (
        <div className="mb-3">
          <p className="text-[10px] font-semibold uppercase tracking-wider text-slate-500 mb-1.5">Special integrations</p>
          <div className="flex flex-wrap gap-1.5">
            {integrations.map((i, k) => (
              <span key={k} className="text-[11px] bg-amber-100 text-amber-700 px-2 py-0.5 rounded-full">{i}</span>
            ))}
          </div>
        </div>
      )}

      {questions.length > 0 && (
        <div>
          <p className="text-[10px] font-semibold uppercase tracking-wider text-slate-500 mb-1.5">Clarifying questions</p>
          <ul className="space-y-1">
            {questions.slice(0, 5).map((q, i) => (
              <li key={i} className="text-[11px] text-slate-700 flex items-start gap-1.5">
                <span className="text-indigo-500 font-bold">{`Q${i + 1}.`}</span>
                <span>{q}</span>
              </li>
            ))}
          </ul>
        </div>
      )}
    </div>
  );
}
