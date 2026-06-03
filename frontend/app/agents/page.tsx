"use client";
import { useEffect, useState } from "react";
import { Loader2, Pencil } from "lucide-react";
import { Badge } from "@/components/ui/badge";
import AgentEditorPanel from "@/components/AgentEditorPanel";
import AppShell from "@/components/AppShell";
import { api } from "@/lib/api";
import { useStore } from "@/lib/store";
import { AgentSkillProfile } from "@/types";
import { cn } from "@/lib/utils";

const AVATAR_BG: Record<string, string> = {
  purple: "bg-purple-600", teal: "bg-teal-600", blue: "bg-blue-600",
  amber: "bg-amber-500",  pink: "bg-pink-600",  orange: "bg-orange-500",
  green: "bg-green-600",  slate: "bg-slate-500", gray: "bg-slate-500",
};

const BORDER: Record<string, string> = {
  purple: "border-purple-200 hover:border-purple-400",
  teal:   "border-teal-200   hover:border-teal-400",
  blue:   "border-blue-200   hover:border-blue-400",
  amber:  "border-amber-200  hover:border-amber-400",
  pink:   "border-pink-200   hover:border-pink-400",
  orange: "border-orange-200 hover:border-orange-400",
  green:  "border-green-200  hover:border-green-400",
};

function initials(name: string) {
  return name.split(" ").map((w) => w[0]).join("").toUpperCase().slice(0, 2);
}

function AgentCard({
  profile,
  selected,
  onClick,
}: {
  profile: AgentSkillProfile;
  selected: boolean;
  onClick: () => void;
}) {
  return (
    <button
      onClick={onClick}
      className={cn(
        "w-full text-left p-4 rounded-xl border-2 bg-white transition-all shadow-sm hover:shadow-md",
        selected
          ? "border-indigo-500 ring-2 ring-indigo-100"
          : (BORDER[profile.color] || "border-slate-200 hover:border-slate-400")
      )}
    >
      <div className="flex items-start gap-3">
        <div className={cn("w-10 h-10 rounded-full flex items-center justify-center text-white font-bold text-sm flex-shrink-0", AVATAR_BG[profile.color] || "bg-slate-500")}>
          {initials(profile.display_name)}
        </div>
        <div className="flex-1 min-w-0">
          <div className="flex items-center gap-2 flex-wrap">
            <span className="text-sm font-semibold text-slate-900">{profile.display_name}</span>
            {!profile.is_default && (
              <Badge className="text-[10px] px-1.5 py-0 h-4 bg-amber-100 text-amber-700 border-amber-200">
                Customized
              </Badge>
            )}
          </div>
          <p className="text-xs text-slate-500 mt-0.5">{profile.agent_name}</p>
          <div className="flex flex-wrap gap-1 mt-2">
            {profile.skills.slice(0, 3).map((s, i) => (
              <span key={i} className="text-[10px] bg-slate-100 text-slate-600 px-2 py-0.5 rounded-full">
                {s.name}
              </span>
            ))}
            {profile.skills.length > 3 && (
              <span className="text-[10px] text-slate-400">+{profile.skills.length - 3}</span>
            )}
          </div>
        </div>
        <Pencil className={cn("h-3.5 w-3.5 flex-shrink-0 mt-1", selected ? "text-indigo-500" : "text-slate-300")} />
      </div>
    </button>
  );
}

export default function AgentsPage() {
  const { agentProfiles, setAgentProfiles } = useStore();
  const [loading, setLoading] = useState(true);
  const [selected, setSelected] = useState<AgentSkillProfile | null>(null);

  useEffect(() => {
    api.getAgents()
      .then((profiles) => {
        setAgentProfiles(profiles);
        setLoading(false);
      })
      .catch(() => setLoading(false));
  }, []);

  // Keep selected in sync when store updates (e.g. after save/reset)
  useEffect(() => {
    if (!selected) return;
    const updated = agentProfiles.find((p) => p.agent_name === selected.agent_name);
    if (updated) setSelected(updated);
  }, [agentProfiles]);

  return (
    <AppShell title="Agent Skills" subtitle="Customise each agent's behaviour, skills and tone">
      <div className="max-w-7xl mx-auto px-6 py-6">
        {loading ? (
          <div className="flex items-center justify-center h-64">
            <Loader2 className="h-8 w-8 animate-spin text-slate-400" />
          </div>
        ) : (
          <div className="flex gap-6 items-start">
            {/* Agent cards grid */}
            <div className={cn("grid gap-3 flex-shrink-0", selected ? "w-80 grid-cols-1" : "flex-1 grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4")}>
              {agentProfiles.map((profile) => (
                <AgentCard
                  key={profile.agent_name}
                  profile={profile}
                  selected={selected?.agent_name === profile.agent_name}
                  onClick={() => setSelected(profile.agent_name === selected?.agent_name ? null : profile)}
                />
              ))}
            </div>

            {/* Editor panel */}
            {selected && (
              <div className="flex-1 bg-white rounded-xl border shadow-sm p-5 min-w-0 sticky top-20 max-h-[calc(100vh-100px)] overflow-y-auto">
                <AgentEditorPanel
                  profile={selected}
                  onClose={() => setSelected(null)}
                />
              </div>
            )}
          </div>
        )}
      </div>
    </AppShell>
  );
}
