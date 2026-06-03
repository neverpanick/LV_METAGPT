"use client";
import { useState } from "react";
import { X, Send, Loader2 } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { ScrollArea } from "@/components/ui/scroll-area";
import { useStore } from "@/lib/store";
import { api } from "@/lib/api";
import { cn } from "@/lib/utils";

interface ChatMsg {
  from: "user" | "agent";
  text: string;
}

const AGENT_COLORS: Record<string, string> = {
  CEO: "bg-purple-600",
  CTO: "bg-teal-600",
  ProductManager: "bg-blue-600",
  FrontendDeveloper: "bg-amber-500",
  BackendDeveloper: "bg-pink-600",
  QATester: "bg-orange-500",
  SeniorQA: "bg-green-600",
};

export default function AgentChat({ projectId }: { projectId: number }) {
  const { activeAgentChat, setActiveAgentChat, streamingTokens, clearStreamingToken } = useStore();
  const [input, setInput] = useState("");
  const [history, setHistory] = useState<ChatMsg[]>([]);
  const [loading, setLoading] = useState(false);

  if (!activeAgentChat) return null;

  const avatarColor = AGENT_COLORS[activeAgentChat] || "bg-slate-500";
  const streamingText = streamingTokens[activeAgentChat] || "";

  const send = async () => {
    const text = input.trim();
    if (!text || loading) return;
    setInput("");
    setHistory((h) => [...h, { from: "user", text }]);
    setLoading(true);
    try {
      const res = await api.sendMessage(projectId, activeAgentChat, text);
      setHistory((h) => [...h, { from: "agent", text: res.response }]);
    } catch {
      setHistory((h) => [...h, { from: "agent", text: "Sorry, I couldn't respond right now. Please try again." }]);
    } finally {
      clearStreamingToken(activeAgentChat);
      setLoading(false);
    }
  };

  return (
    <div className="fixed bottom-4 right-4 w-80 bg-white rounded-2xl shadow-2xl border z-30 flex flex-col overflow-hidden">
      {/* Header */}
      <div className={cn("flex items-center justify-between px-4 py-3 text-white", avatarColor)}>
        <div className="flex items-center gap-2">
          <div className="w-6 h-6 rounded-full bg-white/20 flex items-center justify-center text-xs font-bold">
            {activeAgentChat.charAt(0)}
          </div>
          <span className="text-sm font-semibold">{activeAgentChat}</span>
        </div>
        <button onClick={() => { setActiveAgentChat(null); setHistory([]); }}>
          <X className="h-4 w-4" />
        </button>
      </div>

      {/* Messages */}
      <ScrollArea className="h-64 p-3">
        <div className="space-y-2">
          {history.length === 0 && (
            <p className="text-xs text-slate-400 text-center py-6">
              Ask {activeAgentChat} anything about the project…
            </p>
          )}
          {history.map((m, i) => (
            <div
              key={i}
              className={cn(
                "text-xs rounded-xl px-3 py-2 max-w-[90%]",
                m.from === "user"
                  ? "bg-slate-100 ml-auto text-slate-700"
                  : "bg-white border text-slate-800"
              )}
            >
              {m.text}
            </div>
          ))}
          {loading && streamingText && (
            <div className="text-xs rounded-xl px-3 py-2 max-w-[90%] bg-white border text-slate-800 whitespace-pre-wrap">
              {streamingText}
              <span className="inline-block w-1.5 h-3 ml-0.5 align-text-bottom bg-slate-400 animate-pulse" />
            </div>
          )}
          {loading && !streamingText && (
            <div className="flex items-center gap-1.5 text-xs text-slate-400">
              <Loader2 className="h-3 w-3 animate-spin" />
              Thinking…
            </div>
          )}
        </div>
      </ScrollArea>

      {/* Input */}
      <div className="p-3 border-t flex gap-2">
        <Input
          value={input}
          onChange={(e) => setInput(e.target.value)}
          onKeyDown={(e) => e.key === "Enter" && !e.shiftKey && send()}
          placeholder="Ask a question…"
          className="text-xs h-8"
          disabled={loading}
        />
        <Button size="icon" className="h-8 w-8 shrink-0" onClick={send} disabled={loading || !input.trim()}>
          <Send className="h-3.5 w-3.5" />
        </Button>
      </div>
    </div>
  );
}
