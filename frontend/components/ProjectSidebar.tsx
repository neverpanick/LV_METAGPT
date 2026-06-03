"use client";
import { CheckCircle2, Circle, Loader2, StopCircle, Trash2 } from "lucide-react";
import { cn } from "@/lib/utils";
import { PipelineStage, AgentRole } from "@/types";
import { useStore } from "@/lib/store";

// ── pipeline stages ───────────────────────────────────────────────────────────

const STAGES: { key: PipelineStage; label: string; desc: string }[] = [
  { key: "screen_analysis",   label: "Screen Analysis", desc: "Per-screen understanding" },
  { key: "app_understanding", label: "App Document",    desc: "Full app understanding" },
  { key: "flowchart_review",  label: "Flowchart",       desc: "Navigation map" },
  { key: "planning",          label: "Brainstorm",      desc: "CEO · CTO · PM" },
  { key: "awaiting_approval", label: "Your Review",     desc: "Approve the plan" },
  { key: "building",          label: "Build",           desc: "FE · BE developers" },
  { key: "testing",           label: "Test",            desc: "QA · Senior QA" },
  { key: "documenting",       label: "Document",        desc: "DocAgent · 7 manuals" },
  { key: "previewing",        label: "Preview",         desc: "Live app preview" },
  { key: "done",              label: "Done",            desc: "Ready to download" },
];

const STAGE_ORDER: PipelineStage[] = [
  "pending", "screen_analysis", "app_understanding", "flowchart_review",
  "planning", "awaiting_approval", "building", "testing",
  "documenting", "previewing", "done",
];

function stageIdx(s: PipelineStage) {
  const i = STAGE_ORDER.indexOf(s);
  return i === -1 ? 0 : i;
}

// ── agent team ────────────────────────────────────────────────────────────────

const AGENTS: { role: AgentRole; name: string; color: string }[] = [
  { role: "CEO",                name: "Alex Chen",    color: "bg-purple-600" },
  { role: "CTO",                name: "Jordan Kim",   color: "bg-teal-600"   },
  { role: "ProductManager",     name: "Sarah Liu",    color: "bg-blue-600"   },
  { role: "FrontendDeveloper",  name: "Maya Patel",   color: "bg-amber-500"  },
  { role: "BackendDeveloper",   name: "Carlos Rivera",color: "bg-pink-600"   },
  { role: "QATester",           name: "Riley Chen",   color: "bg-orange-500" },
  { role: "SeniorQA",           name: "Morgan Taylor",color: "bg-green-600"  },
  { role: "DocumentationAgent", name: "Dakota Cole",  color: "bg-indigo-600" },
];

function initials(name: string) {
  return name.split(" ").map((w) => w[0]).join("").toUpperCase().slice(0, 2);
}

// Which roles are active for each pipeline stage
const ACTIVE_ROLES: Partial<Record<PipelineStage, AgentRole[]>> = {
  planning:           ["CEO", "CTO", "ProductManager"],
  building:           ["FrontendDeveloper", "BackendDeveloper"],
  testing:            ["QATester", "SeniorQA"],
  documenting:        ["DocumentationAgent"],
};

const COMPLETED_ROLES: Partial<Record<PipelineStage, AgentRole[]>> = {
  awaiting_approval:  ["CEO", "CTO", "ProductManager"],
  building:           ["CEO", "CTO", "ProductManager"],
  testing:            ["CEO", "CTO", "ProductManager", "FrontendDeveloper", "BackendDeveloper"],
  documenting:        ["CEO", "CTO", "ProductManager", "FrontendDeveloper", "BackendDeveloper", "QATester", "SeniorQA"],
  previewing:         ["CEO", "CTO", "ProductManager", "FrontendDeveloper", "BackendDeveloper", "QATester", "SeniorQA", "DocumentationAgent"],
  done:               ["CEO", "CTO", "ProductManager", "FrontendDeveloper", "BackendDeveloper", "QATester", "SeniorQA", "DocumentationAgent"],
  stopped:            [],
};

interface Props {
  projectName: string;
  stage: PipelineStage;
  onStop: () => void;
  onDelete: () => void;
}

export default function ProjectSidebar({ projectName, stage, onStop, onDelete }: Props) {
  const streamingTokens = useStore((s) => s.streamingTokens);
  const activeRoles = ACTIVE_ROLES[stage] || [];
  const completedRoles = COMPLETED_ROLES[stage] || [];
  const currentIdx = stageIdx(stage);
  const isOver = stage === "done" || stage === "stopped" || stage === "error";
  const isStopped = stage === "stopped";

  // The currently streaming agent (if any)
  const streamingRole = Object.keys(streamingTokens)[0] || null;

  return (
    <div className="w-60 flex-shrink-0 bg-white border-r flex flex-col h-full overflow-hidden">
      {/* Project name */}
      <div className="px-4 py-4 border-b">
        <p className="text-[10px] font-semibold text-slate-400 uppercase tracking-wider mb-1">Project</p>
        <p className="text-sm font-semibold text-slate-800 leading-tight truncate">{projectName}</p>
        <div className={cn(
          "inline-flex items-center gap-1 mt-1.5 text-[10px] font-semibold px-2 py-0.5 rounded-full",
          stage === "done"      ? "bg-green-100 text-green-700" :
          stage === "stopped"   ? "bg-amber-100 text-amber-700" :
          stage === "error"     ? "bg-red-100 text-red-700" :
          "bg-indigo-100 text-indigo-700"
        )}>
          {!isOver && <span className="w-1.5 h-1.5 rounded-full bg-current animate-pulse" />}
          {stage.replace("_", " ")}
        </div>
      </div>

      {/* Pipeline stages */}
      <div className="px-3 py-3 border-b">
        <p className="text-[10px] font-semibold text-slate-400 uppercase tracking-wider mb-2 px-1">Pipeline</p>
        <div className="space-y-1">
          {STAGES.map((s, i) => {
            const idx = STAGE_ORDER.indexOf(s.key);
            const done    = currentIdx > idx;
            const active  = currentIdx === idx;
            const isErr   = stage === "error" && active;
            return (
              <div key={s.key} className={cn(
                "flex items-center gap-2.5 px-2 py-1.5 rounded-lg transition-colors",
                active && !isErr ? "bg-indigo-50" : ""
              )}>
                <div className={cn(
                  "w-5 h-5 rounded-full flex items-center justify-center flex-shrink-0 text-white",
                  done          ? "bg-green-500" :
                  active && isErr ? "bg-red-500" :
                  active        ? "bg-indigo-600" :
                  "bg-slate-200"
                )}>
                  {done ? (
                    <CheckCircle2 className="h-3 w-3" />
                  ) : active && !isErr ? (
                    <Loader2 className="h-2.5 w-2.5 animate-spin" />
                  ) : (
                    <Circle className="h-2.5 w-2.5 text-slate-400" />
                  )}
                </div>
                <div className="min-w-0">
                  <p className={cn(
                    "text-xs font-medium leading-none",
                    done   ? "text-green-600" :
                    active ? "text-indigo-700" :
                    "text-slate-400"
                  )}>
                    {s.label}
                  </p>
                  {active && (
                    <p className="text-[10px] text-slate-400 mt-0.5">{s.desc}</p>
                  )}
                </div>
              </div>
            );
          })}
        </div>
      </div>

      {/* Agent team */}
      <div className="flex-1 overflow-y-auto px-3 py-3">
        <p className="text-[10px] font-semibold text-slate-400 uppercase tracking-wider mb-2 px-1">Team</p>
        <div className="space-y-1">
          {AGENTS.map((a) => {
            const isStreaming  = streamingRole === a.role;
            const isActive     = activeRoles.includes(a.role) && !isStreaming;
            const isCompleted  = completedRoles.includes(a.role as AgentRole);
            return (
              <div key={a.role} className="flex items-center gap-2.5 px-2 py-1.5 rounded-lg">
                {/* Avatar */}
                <div className="relative flex-shrink-0">
                  <div className={cn(
                    "w-7 h-7 rounded-full flex items-center justify-center text-white text-[10px] font-bold",
                    a.color
                  )}>
                    {initials(a.name)}
                  </div>
                  {isStreaming && (
                    <span className="absolute -top-0.5 -right-0.5 w-3 h-3 rounded-full bg-indigo-500 border-2 border-white animate-pulse" />
                  )}
                  {isCompleted && !isStreaming && (
                    <span className="absolute -top-0.5 -right-0.5 w-3 h-3 rounded-full bg-green-500 border-2 border-white flex items-center justify-center">
                      <CheckCircle2 className="h-2 w-2 text-white" />
                    </span>
                  )}
                </div>
                <div className="min-w-0 flex-1">
                  <p className={cn(
                    "text-xs font-medium truncate leading-none",
                    isStreaming ? "text-indigo-700" :
                    isCompleted ? "text-green-700" :
                    isActive    ? "text-slate-700" :
                    "text-slate-400"
                  )}>
                    {a.name}
                  </p>
                  <p className="text-[10px] text-slate-300 truncate mt-0.5">{a.role}</p>
                </div>
                {isStreaming && (
                  <Loader2 className="h-3 w-3 text-indigo-500 animate-spin flex-shrink-0" />
                )}
              </div>
            );
          })}
        </div>
      </div>

      {/* Stop / Delete */}
      {!isOver && (
        <div className="px-3 py-3 border-t space-y-2">
          <button
            onClick={onStop}
            className="w-full flex items-center justify-center gap-2 py-2 px-3 rounded-lg bg-red-50 hover:bg-red-100 text-red-700 text-xs font-semibold border border-red-200 transition-colors"
          >
            <StopCircle className="h-3.5 w-3.5" />
            Stop Project
          </button>
        </div>
      )}
      <div className="px-3 pb-3">
        <button
          onClick={onDelete}
          className="w-full flex items-center justify-center gap-2 py-2 px-3 rounded-lg bg-slate-50 hover:bg-slate-100 text-slate-600 text-xs font-medium border border-slate-200 transition-colors"
        >
          <Trash2 className="h-3.5 w-3.5" />
          Delete Project
        </button>
      </div>
    </div>
  );
}
