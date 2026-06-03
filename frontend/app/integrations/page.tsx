"use client";

import { useState } from "react";
import { Loader2, Plug, Send, X } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import AppShell from "@/components/AppShell";
import { api } from "@/lib/api";
import { useToast } from "@/hooks/use-toast";

interface Integration {
  name: string;
  icon: string;
  description: string;
}

interface Group {
  category: string;
  items: Integration[];
}

const GROUPS: Group[] = [
  {
    category: "Marketing",
    items: [
      { name: "Jasper AI", icon: "📣", description: "AI marketing content generation" },
      { name: "Buffer",    icon: "📱", description: "Schedule social media posts" },
      { name: "Pictory",   icon: "🎥", description: "Create videos and reels from text" },
    ],
  },
  {
    category: "Sales",
    items: [
      { name: "HubSpot CRM", icon: "💰", description: "Manage your sales pipeline" },
      { name: "Mailchimp",   icon: "📧", description: "Email marketing campaigns" },
      { name: "Calendly",    icon: "📅", description: "Book sales calls automatically" },
    ],
  },
  {
    category: "Support",
    items: [
      { name: "Intercom", icon: "🎧", description: "AI customer support chat" },
      { name: "Zendesk",  icon: "🎫", description: "Support ticket management" },
    ],
  },
  {
    category: "Analytics",
    items: [
      { name: "Google Analytics", icon: "📊", description: "Track your app users" },
      { name: "Mixpanel",         icon: "📈", description: "Product analytics" },
    ],
  },
  {
    category: "Infrastructure",
    items: [
      { name: "Stripe",     icon: "💳", description: "Accept payments" },
      { name: "AWS",        icon: "☁️", description: "Cloud deployment" },
      { name: "Docker Hub", icon: "🐳", description: "Container deployment" },
    ],
  },
  {
    category: "Team",
    items: [
      { name: "Slack",  icon: "💬", description: "Team communication" },
      { name: "Notion", icon: "📋", description: "Documentation and wikis" },
    ],
  },
];

export default function IntegrationsPage() {
  const { toast } = useToast();
  const [selected, setSelected] = useState<Integration | null>(null);
  const [suggestion, setSuggestion] = useState("");
  const [submitting, setSubmitting] = useState(false);

  const submitSuggestion = async () => {
    const text = suggestion.trim();
    if (!text) return;
    setSubmitting(true);
    try {
      await api.suggestIntegration(text);
      toast({ title: "Thanks!", description: "We'll consider your suggestion." });
      setSuggestion("");
    } catch (err) {
      const msg = err instanceof Error ? err.message : "Submit failed";
      toast({ title: "Could not submit", description: msg, variant: "destructive" });
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <AppShell title="Integrations" subtitle="Connect AgentForge with your favourite business tools">
      <div className="max-w-6xl mx-auto px-6 py-6 space-y-8 pb-12">
        {GROUPS.map((g) => (
          <section key={g.category}>
            <h2 className="text-sm font-semibold text-slate-700 mb-3 uppercase tracking-wider">{g.category}</h2>
            <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-4">
              {g.items.map((it) => (
                <button
                  key={it.name}
                  onClick={() => setSelected(it)}
                  className="text-left bg-white border border-slate-200 rounded-2xl p-4 flex items-start gap-3 shadow-sm hover:shadow-md hover:-translate-y-0.5 transition-all opacity-70 hover:opacity-100"
                >
                  <div className="text-2xl flex-shrink-0">{it.icon}</div>
                  <div className="flex-1 min-w-0">
                    <div className="flex items-center justify-between gap-2 mb-1">
                      <p className="font-semibold text-slate-900 text-sm truncate">{it.name}</p>
                      <span className="text-[10px] font-semibold px-1.5 py-0.5 rounded-full bg-amber-100 text-amber-700 flex-shrink-0">
                        Coming Soon
                      </span>
                    </div>
                    <p className="text-xs text-slate-500 leading-snug">{it.description}</p>
                  </div>
                </button>
              ))}
            </div>
          </section>
        ))}

        {/* Suggest box */}
        <section className="bg-white border border-slate-200 rounded-2xl p-5">
          <div className="flex items-center gap-2.5 mb-3">
            <div className="w-7 h-7 rounded-lg bg-indigo-100 text-indigo-700 flex items-center justify-center">
              <Plug className="h-4 w-4" />
            </div>
            <div>
              <h3 className="text-sm font-semibold text-slate-900">Suggest an integration</h3>
              <p className="text-xs text-slate-500">Which tool would you like us to integrate next?</p>
            </div>
          </div>
          <div className="flex gap-2">
            <Input
              value={suggestion}
              onChange={(e) => setSuggestion(e.target.value)}
              onKeyDown={(e) => e.key === "Enter" && submitSuggestion()}
              placeholder="e.g. Linear, Vercel, Plaid…"
              className="h-9 text-sm"
              disabled={submitting}
            />
            <Button
              onClick={submitSuggestion}
              disabled={submitting || !suggestion.trim()}
              className="h-9 bg-indigo-600 hover:bg-indigo-700 text-xs gap-1.5"
            >
              {submitting ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <Send className="h-3.5 w-3.5" />}
              Submit
            </Button>
          </div>
        </section>
      </div>

      {/* Modal */}
      {selected && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/40 p-4">
          <div className="bg-white rounded-2xl shadow-2xl max-w-md w-full p-6">
            <div className="flex items-center justify-between mb-4">
              <div className="flex items-center gap-3">
                <div className="text-3xl">{selected.icon}</div>
                <div>
                  <h3 className="font-bold text-slate-900">{selected.name}</h3>
                  <span className="text-[10px] font-semibold px-1.5 py-0.5 rounded-full bg-amber-100 text-amber-700">
                    Coming Soon
                  </span>
                </div>
              </div>
              <button onClick={() => setSelected(null)} className="text-slate-400 hover:text-slate-700">
                <X className="h-5 w-5" />
              </button>
            </div>
            <p className="text-sm text-slate-700 mb-2">
              {selected.name} integration is on our roadmap.
            </p>
            <p className="text-xs text-slate-500 mb-5">
              We are working hard to bring you the best business tools for your AgentForge-built apps.
            </p>
            <Button onClick={() => setSelected(null)} className="w-full bg-indigo-600 hover:bg-indigo-700">
              Close
            </Button>
          </div>
        </div>
      )}
    </AppShell>
  );
}
