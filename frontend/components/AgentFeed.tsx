"use client";
import { useEffect, useRef, useState } from "react";
import { formatDistanceToNow } from "date-fns";
import {
  ChevronDown, ChevronUp, Loader2, MessageSquare, Send, User,
} from "lucide-react";
import { ScrollArea } from "@/components/ui/scroll-area";
import { useStore } from "@/lib/store";
import { AgentMessage, AgentRole } from "@/types";
import { api } from "@/lib/api";
import { cn } from "@/lib/utils";
import { useToast } from "@/hooks/use-toast";
import RequirementAnalysisCard from "@/components/RequirementAnalysisCard";

// ── colours ───────────────────────────────────────────────────────────────────

const AVATAR_BG: Record<string, string> = {
  purple: "bg-purple-600", teal: "bg-teal-600", blue: "bg-blue-600",
  amber: "bg-amber-500",   pink: "bg-pink-600",  orange: "bg-orange-500",
  green: "bg-green-600",   slate: "bg-slate-500", gray: "bg-slate-500",
  indigo: "bg-indigo-600",
};

const BADGE_COLOR: Record<string, string> = {
  purple: "bg-purple-100 text-purple-800 border-purple-200",
  teal:   "bg-teal-100   text-teal-800   border-teal-200",
  blue:   "bg-blue-100   text-blue-800   border-blue-200",
  amber:  "bg-amber-100  text-amber-800  border-amber-200",
  pink:   "bg-pink-100   text-pink-800   border-pink-200",
  orange: "bg-orange-100 text-orange-800 border-orange-200",
  green:  "bg-green-100  text-green-800  border-green-200",
  slate:  "bg-slate-100  text-slate-700  border-slate-200",
  gray:   "bg-slate-100  text-slate-700  border-slate-200",
};

function initials(name: string) {
  return name.split(" ").map((w) => w[0]).join("").toUpperCase().slice(0, 2);
}

function formatTimestamp(ts: string) {
  try { return formatDistanceToNow(new Date(ts), { addSuffix: true }); }
  catch { return ""; }
}

// ── CustomizedBadge ───────────────────────────────────────────────────────────

function CustomizedBadge({ role }: { role: string }) {
  const profiles = useStore((s) => s.agentProfiles);
  const agent = profiles.find((p) => p.agent_name === role);
  if (!agent || agent.is_default) return null;
  return (
    <span className="text-[10px] px-1.5 py-0.5 rounded-full bg-amber-100 text-amber-700 border border-amber-200 font-medium">
      customized
    </span>
  );
}

// ── Rich data renderers ───────────────────────────────────────────────────────

function Row({ label, value }: { label: string; value?: string }) {
  if (!value) return null;
  return (
    <div className="flex gap-2 text-xs">
      <span className="font-semibold text-slate-500 min-w-[100px] flex-shrink-0">{label}</span>
      <span className="text-slate-700">{value}</span>
    </div>
  );
}

function Bullets({ label, items }: { label: string; items?: unknown[] }) {
  if (!items?.length) return null;
  return (
    <div>
      <p className="text-xs font-semibold text-slate-500 mb-1">{label}</p>
      <ul className="space-y-0.5">
        {(items as string[]).slice(0, 6).map((item, i) => (
          <li key={i} className="flex items-start gap-1.5 text-xs text-slate-700">
            <span className="mt-1 w-1.5 h-1.5 rounded-full bg-slate-300 flex-shrink-0" />
            {item}
          </li>
        ))}
        {items.length > 6 && <li className="text-xs text-slate-400">+{items.length - 6} more…</li>}
      </ul>
    </div>
  );
}

function RichData({ role, data }: { role: string; data: Record<string, unknown> }) {
  if (!data || Object.keys(data).length === 0) return null;
  switch (role) {
    case "CEO": return (
      <div className="space-y-2 mt-2 pt-2 border-t border-slate-100 text-xs">
        <Row label="Scope"       value={data.business_scope as string} />
        <Row label="Complexity"  value={data.complexity as string} />
        <Row label="Users"       value={data.target_users as string} />
        <Bullets label="Goals"   items={data.goals as string[]} />
      </div>
    );
    case "CTO": return (
      <div className="space-y-1.5 mt-2 pt-2 border-t border-slate-100">
        {[["Frontend", data.frontend_tech], ["Backend", data.backend_tech],
          ["Database", data.database], ["Auth", data.auth_approach]].map(([k, v]) =>
          v ? <Row key={k as string} label={k as string} value={v as string} /> : null
        )}
        <Bullets label="Libraries" items={data.key_libraries as string[]} />
      </div>
    );
    case "ProductManager": {
      const features = data.features as Array<{ name: string; priority: string }> | undefined;
      const endpoints = data.api_endpoints as Array<{ method: string; path: string }> | undefined;
      return (
        <div className="space-y-2 mt-2 pt-2 border-t border-slate-100">
          {features?.length ? (
            <div>
              <p className="text-xs font-semibold text-slate-500 mb-1">Features ({features.length})</p>
              {features.slice(0, 5).map((f, i) => (
                <div key={i} className="flex items-center gap-1.5 text-xs mb-0.5">
                  <span className={cn("px-1.5 py-0.5 rounded text-[10px] font-bold",
                    f.priority === "High" ? "bg-red-100 text-red-700" :
                    f.priority === "Medium" ? "bg-amber-100 text-amber-700" :
                    "bg-slate-100 text-slate-600"
                  )}>{f.priority}</span>
                  <span className="text-slate-700">{f.name}</span>
                </div>
              ))}
            </div>
          ) : null}
          {endpoints?.length ? (
            <div>
              <p className="text-xs font-semibold text-slate-500 mb-1">API Endpoints ({endpoints.length})</p>
              {endpoints.slice(0, 5).map((e, i) => (
                <div key={i} className="flex items-center gap-1.5 text-xs font-mono mb-0.5">
                  <span className={cn("px-1.5 py-0.5 rounded text-[10px] font-bold",
                    e.method === "GET" ? "bg-green-100 text-green-700" :
                    e.method === "POST" ? "bg-blue-100 text-blue-700" :
                    e.method === "DELETE" ? "bg-red-100 text-red-700" :
                    "bg-amber-100 text-amber-700"
                  )}>{e.method}</span>
                  <span className="text-slate-600">{e.path}</span>
                </div>
              ))}
            </div>
          ) : null}
        </div>
      );
    }
    case "FrontendDeveloper":
    case "BackendDeveloper": {
      const files = data.files as Array<{ path: string }> | undefined;
      return files?.length ? (
        <div className="mt-2 pt-2 border-t border-slate-100">
          <p className="text-xs font-semibold text-slate-500 mb-1">Generated Files ({files.length})</p>
          {files.map((f, i) => (
            <div key={i} className="text-xs font-mono text-slate-600 flex items-center gap-1.5 mb-0.5">
              <span className="w-1.5 h-1.5 rounded-full bg-green-400 flex-shrink-0" />
              {f.path}
            </div>
          ))}
        </div>
      ) : null;
    }
    case "QATester": {
      const cases  = data.test_cases  as Array<{ id: string; name: string; status: string }> | undefined;
      const issues = data.issues_found as Array<{ severity: string; description: string }> | undefined;
      return (
        <div className="space-y-2 mt-2 pt-2 border-t border-slate-100">
          <div className="text-xs text-slate-500">Coverage: <strong>{data.coverage_score as number}%</strong></div>
          {cases?.slice(0, 6).map((tc, i) => (
            <div key={i} className="flex items-center gap-1.5 text-xs">
              <span className={cn("px-1.5 py-0.5 rounded text-[10px] font-bold",
                tc.status === "Pass" ? "bg-green-100 text-green-700" :
                tc.status === "Fail" ? "bg-red-100 text-red-700" : "bg-amber-100 text-amber-700"
              )}>{tc.status}</span>
              <span className="text-slate-700">{tc.name}</span>
            </div>
          ))}
          {issues?.slice(0, 3).map((iss, i) => (
            <div key={i} className="flex items-start gap-1.5 text-xs">
              <span className={cn("px-1.5 py-0.5 rounded text-[10px] font-bold flex-shrink-0",
                iss.severity === "Critical" ? "bg-red-100 text-red-700" :
                iss.severity === "High" ? "bg-orange-100 text-orange-700" : "bg-amber-100 text-amber-700"
              )}>{iss.severity}</span>
              <span className="text-slate-600">{iss.description}</span>
            </div>
          ))}
        </div>
      );
    }
    case "SeniorQA": {
      const verdict = data.approval_verdict as string;
      return (
        <div className="space-y-2 mt-2 pt-2 border-t border-slate-100">
          <div className="flex items-center gap-2">
            <span className={cn("px-2 py-1 rounded text-xs font-bold",
              verdict === "Approved" ? "bg-green-100 text-green-700" :
              verdict === "Approved with Conditions" ? "bg-amber-100 text-amber-700" :
              "bg-red-100 text-red-700"
            )}>{verdict}</span>
            <span className="text-xs text-slate-500">Score: <strong>{data.overall_score as number}%</strong></span>
          </div>
          {data.verdict_rationale ? <p className="text-xs text-slate-600 italic">{String(data.verdict_rationale)}</p> : null}
          <Bullets label="Strengths"   items={data.strengths as string[]} />
          <Bullets label="Critical Gaps" items={data.critical_gaps as string[]} />
        </div>
      );
    }
    default: return null;
  }
}

// ── Streaming bubble ──────────────────────────────────────────────────────────

function StreamingBubble({ role, text, color, name }: { role: string; text: string; color: string; name: string }) {
  return (
    <div className="flex items-start gap-3">
      <div className={cn("w-8 h-8 rounded-full flex items-center justify-center text-white text-xs font-bold flex-shrink-0 mt-0.5", AVATAR_BG[color] || "bg-slate-500")}>
        {initials(name)}
      </div>
      <div className="flex-1 min-w-0">
        <div className="flex items-baseline gap-2 mb-1">
          <span className="text-xs font-semibold text-slate-800">{name}</span>
          <span className={cn("text-[10px] px-1.5 py-0.5 rounded-full border font-medium", BADGE_COLOR[color] || BADGE_COLOR.gray)}>{role}</span>
          <span className="text-[10px] text-indigo-500 ml-auto flex items-center gap-1"><Loader2 className="h-2.5 w-2.5 animate-spin" />streaming</span>
        </div>
        <div className="text-sm text-slate-700 bg-white border border-indigo-100 rounded-xl px-3 py-2 shadow-sm">
          {text}
          <span className="inline-block w-0.5 h-4 bg-indigo-500 animate-pulse ml-0.5 align-middle" />
        </div>
      </div>
    </div>
  );
}

// ── Message row ───────────────────────────────────────────────────────────────

function MessageRow({ msg }: { msg: AgentMessage }) {
  const [expanded, setExpanded] = useState(false);
  const isSystem   = msg.agent_role === "system";
  const isUser     = msg.agent_role === "user" || msg.type === "user";
  const isThinking = msg.type === "thinking";
  const isError    = msg.type === "error";
  const isStage    = msg.type === "stage_change";
  const color      = msg.color || "gray";
  const hasDetail  = !isSystem && !isUser && !isThinking && msg.data && Object.keys(msg.data).length > 0;

  // Centered system/stage messages
  if (isSystem || isStage) {
    return (
      <div className={cn("flex items-center gap-2 justify-center py-1")}>
        <div className={cn(
          "flex items-center gap-2 text-xs px-3 py-1.5 rounded-full",
          isError   ? "bg-red-50 text-red-600 border border-red-200" :
          isStage   ? "bg-indigo-50 text-indigo-600 border border-indigo-100" :
          "bg-slate-50 text-slate-500"
        )}>
          <MessageSquare className="h-3 w-3 flex-shrink-0" />
          {msg.message}
        </div>
      </div>
    );
  }

  // User messages — right-aligned
  if (isUser) {
    return (
      <div className="flex items-end justify-end gap-2">
        <div className="max-w-[70%]">
          <div className="text-xs text-slate-400 text-right mb-1 mr-1">{formatTimestamp(msg.timestamp)}</div>
          <div className="bg-indigo-600 text-white text-sm rounded-2xl rounded-br-sm px-4 py-2.5 shadow-sm">
            {msg.message}
          </div>
        </div>
        <div className="w-8 h-8 rounded-full bg-indigo-100 flex items-center justify-center flex-shrink-0">
          <User className="h-4 w-4 text-indigo-600" />
        </div>
      </div>
    );
  }

  return (
    <div className="flex items-start gap-3">
      <div className={cn("w-8 h-8 rounded-full flex items-center justify-center text-white text-xs font-bold flex-shrink-0 mt-0.5", AVATAR_BG[color] || "bg-slate-500")}>
        {initials(msg.agent_name)}
      </div>

      <div className="flex-1 min-w-0">
        <div className="flex items-baseline gap-2 mb-1 flex-wrap">
          <span className="text-xs font-semibold text-slate-800">{msg.agent_name}</span>
          <span className={cn("text-[10px] px-1.5 py-0.5 rounded-full border font-medium", BADGE_COLOR[color] || BADGE_COLOR.gray)}>
            {msg.agent_role}
          </span>
          <CustomizedBadge role={msg.agent_role as string} />
          <span className="text-[10px] text-slate-400 ml-auto">{formatTimestamp(msg.timestamp)}</span>
        </div>

        <div className={cn(
          "text-sm text-slate-700 bg-white border rounded-xl px-3 py-2 shadow-sm",
          isThinking && "opacity-60 italic bg-slate-50"
        )}>
          {isThinking && <Loader2 className="inline h-3 w-3 animate-spin text-slate-400 mr-1.5 mb-0.5" />}
          {msg.message}
        </div>

        {hasDetail && (
          <div className="mt-1.5 bg-white border rounded-xl shadow-sm overflow-hidden">
            <button
              onClick={() => setExpanded((v) => !v)}
              className="w-full flex items-center justify-between px-3 py-2 text-xs text-slate-500 hover:bg-slate-50 transition-colors"
            >
              <span className="font-medium">{expanded ? "Hide details" : "Show full output"}</span>
              {expanded ? <ChevronUp className="h-3.5 w-3.5" /> : <ChevronDown className="h-3.5 w-3.5" />}
            </button>
            {expanded && (
              <div className="px-3 pb-3">
                <RichData role={msg.agent_role as string} data={msg.data as Record<string, unknown>} />
              </div>
            )}
          </div>
        )}
      </div>
    </div>
  );
}

// ── Approval card (inline in feed) ────────────────────────────────────────────

function ApprovalCard({ msg, projectId }: { msg: AgentMessage; projectId: number }) {
  const { setPipelineStage, setAwaitingApproval, setPlanData } = useStore();
  const { toast } = useToast();
  const [loading, setLoading] = useState<"approve" | "revise" | null>(null);
  const [showRevise, setShowRevise] = useState(false);
  const [notes, setNotes] = useState("");

  const plan = msg.data?.plan as Record<string, unknown> | undefined;

  const approve = async () => {
    setLoading("approve");
    try {
      await api.approveProject(projectId);
      setAwaitingApproval(false);
      setPipelineStage("building");
    } catch { toast({ title: "Could not approve", variant: "destructive" }); }
    finally { setLoading(null); }
  };

  const revise = async () => {
    if (!notes.trim()) return;
    setLoading("revise");
    try {
      await api.reviseProject(projectId, notes.trim());
      setShowRevise(false);
      setNotes("");
      setPipelineStage("planning");
      toast({ title: "Revision requested" });
    } catch { toast({ title: "Could not request revision", variant: "destructive" }); }
    finally { setLoading(null); }
  };

  return (
    <div className="my-4 bg-amber-50 border-2 border-amber-200 rounded-2xl p-4 shadow-md">
      <div className="flex items-center gap-2 mb-3">
        <div className="w-6 h-6 rounded-full bg-amber-500 flex items-center justify-center">
          <MessageSquare className="h-3.5 w-3.5 text-white" />
        </div>
        <h3 className="font-semibold text-slate-900 text-sm">Your review is needed</h3>
      </div>

      {plan && (
        <div className="grid grid-cols-1 sm:grid-cols-3 gap-3 mb-4 text-xs">
          {((plan.ceo as Record<string, unknown>)?.summary) ? (
            <div className="bg-white rounded-lg p-2.5 border">
              <p className="font-semibold text-purple-700 mb-1">CEO Vision</p>
              <p className="text-slate-600 text-[11px]">{String((plan.ceo as Record<string, unknown>).summary).slice(0, 120)}…</p>
            </div>
          ) : null}
          {((plan.cto as Record<string, unknown>)?.frontend_tech) ? (
            <div className="bg-white rounded-lg p-2.5 border">
              <p className="font-semibold text-teal-700 mb-1">Tech Stack</p>
              <p className="text-slate-600 text-[11px]">{String((plan.cto as Record<string, unknown>).frontend_tech)}</p>
              <p className="text-slate-500 text-[11px]">{String((plan.cto as Record<string, unknown>).backend_tech)}</p>
            </div>
          ) : null}
          {((plan.pm as Record<string, unknown>)?.features) ? (
            <div className="bg-white rounded-lg p-2.5 border">
              <p className="font-semibold text-blue-700 mb-1">Features</p>
              <p className="text-slate-600 text-[11px]">
                {String((plan.pm as Record<string, unknown[]>).features?.length)} features planned
              </p>
            </div>
          ) : null}
        </div>
      )}

      {showRevise && (
        <textarea
          value={notes}
          onChange={(e) => setNotes(e.target.value)}
          placeholder="What should be changed?"
          className="w-full px-3 py-2 text-xs border rounded-lg resize-none mb-3 focus:outline-none focus:ring-2 focus:ring-amber-300"
          rows={3}
        />
      )}

      <div className="flex gap-2 flex-wrap">
        <button
          onClick={approve}
          disabled={loading !== null}
          className="flex-1 py-2 px-4 bg-green-600 hover:bg-green-700 text-white text-sm font-semibold rounded-lg disabled:opacity-50 transition-colors"
        >
          {loading === "approve" ? "Approving…" : "✓ Approve — Start Building"}
        </button>
        {!showRevise ? (
          <button
            onClick={() => setShowRevise(true)}
            disabled={loading !== null}
            className="py-2 px-4 bg-white border border-slate-300 hover:bg-slate-50 text-slate-700 text-sm font-medium rounded-lg disabled:opacity-50 transition-colors"
          >
            Request Changes
          </button>
        ) : (
          <>
            <button onClick={() => { setShowRevise(false); setNotes(""); }} className="py-2 px-3 border rounded-lg text-sm text-slate-600">Cancel</button>
            <button onClick={revise} disabled={!notes.trim() || loading !== null} className="py-2 px-4 bg-amber-500 hover:bg-amber-600 text-white text-sm font-semibold rounded-lg disabled:opacity-50 transition-colors">
              {loading === "revise" ? "Sending…" : "Send Revision"}
            </button>
          </>
        )}
      </div>
    </div>
  );
}

// ── User input bar ────────────────────────────────────────────────────────────

const AGENT_OPTIONS: { value: string; label: string }[] = [
  { value: "CEO",               label: "Ask CEO"          },
  { value: "CTO",               label: "Ask CTO"          },
  { value: "ProductManager",    label: "Ask PM"           },
  { value: "FrontendDeveloper", label: "Ask FE Dev"       },
  { value: "BackendDeveloper",  label: "Ask BE Dev"       },
  { value: "QATester",          label: "Ask QA"           },
  { value: "SeniorQA",          label: "Ask Senior QA"   },
];

function UserInputBar({ projectId }: { projectId: number }) {
  const { toast } = useToast();
  const addMessage = useStore((s) => s.addMessage);
  const [input, setInput]       = useState("");
  const [agent, setAgent]       = useState("CEO");
  const [loading, setLoading]   = useState(false);

  const send = async () => {
    const text = input.trim();
    if (!text || loading) return;
    setInput("");

    // Add user message immediately
    addMessage({
      id: `user-${Date.now()}`,
      type: "user",
      agent_name: "You",
      agent_role: "user",
      message: text,
      color: "indigo",
      timestamp: new Date().toISOString(),
      data: {},
    });

    setLoading(true);
    try {
      await api.sendMessage(projectId, agent, text);
    } catch (e: unknown) {
      const msg = e instanceof Error ? e.message : "Could not send message";
      toast({ title: "Failed to send", description: msg, variant: "destructive" });
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="border-t bg-white px-4 py-3">
      <div className="flex items-center gap-2">
        <select
          value={agent}
          onChange={(e) => setAgent(e.target.value)}
          className="h-9 text-xs border rounded-lg px-2 bg-white text-slate-700 focus:outline-none focus:ring-1 focus:ring-indigo-400 flex-shrink-0"
        >
          {AGENT_OPTIONS.map((o) => (
            <option key={o.value} value={o.value}>{o.label}</option>
          ))}
        </select>
        <input
          value={input}
          onChange={(e) => setInput(e.target.value)}
          onKeyDown={(e) => e.key === "Enter" && !e.shiftKey && send()}
          placeholder="Join the conversation… ask any agent anything"
          className="flex-1 h-9 px-3 text-sm border rounded-lg focus:outline-none focus:ring-2 focus:ring-indigo-300 bg-white"
          disabled={loading}
        />
        <button
          onClick={send}
          disabled={loading || !input.trim()}
          className="h-9 w-9 rounded-lg bg-indigo-600 hover:bg-indigo-700 text-white flex items-center justify-center disabled:opacity-40 transition-colors flex-shrink-0"
        >
          {loading ? <Loader2 className="h-4 w-4 animate-spin" /> : <Send className="h-4 w-4" />}
        </button>
      </div>
    </div>
  );
}

// ── Main feed ─────────────────────────────────────────────────────────────────

interface FeedProps {
  projectId: number;
}

export default function AgentFeed({ projectId }: FeedProps) {
  const messages       = useStore((s) => s.messages);
  const streamingTokens = useStore((s) => s.streamingTokens);
  const bottomRef      = useRef<HTMLDivElement>(null);
  const [autoScroll, setAutoScroll] = useState(true);
  const viewportRef    = useRef<HTMLDivElement>(null);

  // Build streaming bubble metadata from agent meta
  const AGENT_META: Record<string, { name: string; color: string }> = {
    CEO:               { name: "Alex Chen",     color: "purple" },
    CTO:               { name: "Jordan Kim",    color: "teal"   },
    ProductManager:    { name: "Sarah Liu",     color: "blue"   },
    FrontendDeveloper: { name: "Maya Patel",    color: "amber"  },
    BackendDeveloper:  { name: "Carlos Rivera", color: "pink"   },
    QATester:          { name: "Riley Chen",    color: "orange" },
    SeniorQA:          { name: "Morgan Taylor", color: "green"  },
  };

  // Total streamed-character count — re-fires the effect on every token append
  const streamedCharCount = Object.values(streamingTokens).reduce((n, t) => n + (t?.length || 0), 0);

  useEffect(() => {
    if (!autoScroll) return;
    const vp = viewportRef.current;
    if (vp) {
      vp.scrollTop = vp.scrollHeight;
    } else {
      bottomRef.current?.scrollIntoView({ behavior: "auto", block: "end" });
    }
  }, [messages.length, streamedCharCount, autoScroll]);

  const handleScroll = (e: React.UIEvent<HTMLDivElement>) => {
    const el = e.currentTarget;
    const atBottom = el.scrollHeight - el.scrollTop - el.clientHeight < 80;
    setAutoScroll(atBottom);
  };

  return (
    <div className="flex flex-col h-full">
      <div className="flex items-center justify-between px-4 py-2 border-b bg-white">
        <h2 className="text-sm font-semibold text-slate-700">Conversation</h2>
        <span className="text-xs text-slate-400">{messages.length} messages</span>
      </div>

      <div
        ref={viewportRef}
        className="flex-1 overflow-y-auto px-4 py-4 space-y-4"
        onScroll={handleScroll}
      >
        <RequirementAnalysisCard />
        {messages.length === 0 && Object.keys(streamingTokens).length === 0 ? (
          <div className="flex flex-col items-center justify-center h-64 text-slate-400">
            <Loader2 className="h-8 w-8 animate-spin mb-3" />
            <p className="text-sm">Agents are warming up…</p>
          </div>
        ) : (
          messages.map((m) =>
            m.type === "approval_needed"
              ? <ApprovalCard key={m.id} msg={m} projectId={projectId} />
              : <MessageRow key={m.id} msg={m} />
          )
        )}

        {/* Live streaming bubbles */}
        {Object.entries(streamingTokens).map(([role, text]) => {
          const meta = AGENT_META[role] || { name: role, color: "gray" };
          return (
            <StreamingBubble
              key={`streaming-${role}`}
              role={role}
              text={text}
              color={meta.color}
              name={meta.name}
            />
          );
        })}

        <div ref={bottomRef} />
      </div>

      <UserInputBar projectId={projectId} />
    </div>
  );
}
