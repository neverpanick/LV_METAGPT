"use client";
import { useEffect, useState } from "react";
import { Plus, RotateCcw, Save, Trash2, X } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Textarea } from "@/components/ui/textarea";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import {
  Select, SelectContent, SelectItem, SelectTrigger, SelectValue,
} from "@/components/ui/select";
import { Badge } from "@/components/ui/badge";
import { useStore } from "@/lib/store";
import { api } from "@/lib/api";
import { AgentSkillProfile, SkillItem } from "@/types";
import { cn } from "@/lib/utils";
import { useToast } from "@/hooks/use-toast";

const AVATAR_BG: Record<string, string> = {
  purple: "bg-purple-600", teal: "bg-teal-600", blue: "bg-blue-600",
  amber: "bg-amber-500",  pink: "bg-pink-600",  orange: "bg-orange-500",
  green: "bg-green-600",  slate: "bg-slate-500", gray: "bg-slate-500",
};

const TONES = [
  { value: "professional", label: "Professional" },
  { value: "friendly",     label: "Friendly"     },
  { value: "technical",    label: "Technical"    },
  { value: "creative",     label: "Creative"     },
];

const EXPERTISE = ["beginner", "intermediate", "expert"] as const;

function initials(name: string) {
  return name.split(" ").map((w) => w[0]).join("").toUpperCase().slice(0, 2);
}

function buildPreview(profile: AgentSkillProfile, skills: SkillItem[], tone: string, custom: string) {
  const skillStr = skills.length
    ? skills.map((s) => s.name).join(", ")
    : "various disciplines";
  const toneDesc: Record<string, string> = {
    professional: "professional and authoritative",
    friendly: "warm and collaborative",
    technical: "precise and technical",
    creative: "innovative and creative",
  };
  let preview = `Hi, I'm ${profile.display_name}, your ${profile.agent_name} at AgentForge.\n`;
  preview += `I specialise in: ${skillStr}.\n`;
  preview += `I'll approach this project in a ${toneDesc[tone] || tone} manner.`;
  if (custom.trim()) preview += `\n\nNote: ${custom.trim()}`;
  return preview;
}

interface Props {
  profile: AgentSkillProfile;
  onClose: () => void;
}

export default function AgentEditorPanel({ profile, onClose }: Props) {
  const { updateAgentProfile } = useStore();
  const { toast } = useToast();

  const [systemPrompt, setSystemPrompt]   = useState(profile.system_prompt);
  const [skills, setSkills]               = useState<SkillItem[]>(profile.skills);
  const [customInstr, setCustomInstr]     = useState(profile.custom_instructions);
  const [tone, setTone]                   = useState(profile.tone);
  const [saving, setSaving]               = useState(false);
  const [resetting, setResetting]         = useState(false);
  const [showPreview, setShowPreview]     = useState(false);

  // Re-init when a different agent is selected
  useEffect(() => {
    setSystemPrompt(profile.system_prompt);
    setSkills(profile.skills);
    setCustomInstr(profile.custom_instructions);
    setTone(profile.tone);
    setShowPreview(false);
  }, [profile.agent_name]);

  const isDirty =
    systemPrompt !== profile.system_prompt ||
    JSON.stringify(skills) !== JSON.stringify(profile.skills) ||
    customInstr !== profile.custom_instructions ||
    tone !== profile.tone;

  const save = async () => {
    setSaving(true);
    try {
      const updated = await api.updateAgent(profile.agent_name, {
        system_prompt: systemPrompt,
        skills,
        custom_instructions: customInstr,
        tone,
      });
      updateAgentProfile(updated);
      toast({ title: `${profile.display_name} updated`, description: "Changes take effect on the next build." });
    } catch {
      toast({ title: "Save failed", variant: "destructive" });
    } finally {
      setSaving(false);
    }
  };

  const reset = async () => {
    setResetting(true);
    try {
      const updated = await api.resetAgent(profile.agent_name);
      updateAgentProfile(updated);
      setSystemPrompt(updated.system_prompt);
      setSkills(updated.skills);
      setCustomInstr(updated.custom_instructions);
      setTone(updated.tone);
      toast({ title: `${profile.display_name} reset to defaults` });
    } catch {
      toast({ title: "Reset failed", variant: "destructive" });
    } finally {
      setResetting(false);
    }
  };

  const addSkill = () => setSkills((s) => [...s, { name: "", expertise: "intermediate" }]);

  const updateSkill = (i: number, patch: Partial<SkillItem>) =>
    setSkills((s) => s.map((sk, idx) => idx === i ? { ...sk, ...patch } : sk));

  const removeSkill = (i: number) => setSkills((s) => s.filter((_, idx) => idx !== i));

  return (
    <div className="flex flex-col h-full">
      {/* Header */}
      <div className="flex items-center gap-3 pb-4 border-b mb-4">
        <div className={cn("w-10 h-10 rounded-full flex items-center justify-center text-white font-bold text-sm flex-shrink-0", AVATAR_BG[profile.color] || "bg-slate-500")}>
          {initials(profile.display_name)}
        </div>
        <div className="flex-1 min-w-0">
          <h2 className="font-semibold text-slate-900">{profile.display_name}</h2>
          <p className="text-xs text-slate-500">{profile.agent_name}</p>
        </div>
        {!profile.is_default && (
          <Badge className="bg-amber-100 text-amber-700 border-amber-200 text-xs">Customized</Badge>
        )}
        <button onClick={onClose} className="text-slate-400 hover:text-slate-600">
          <X className="h-5 w-5" />
        </button>
      </div>

      <div className="flex-1 overflow-y-auto space-y-5 pr-1">

        {/* System Prompt */}
        <div>
          <label className="text-xs font-semibold text-slate-700 mb-1.5 block">System Prompt</label>
          <Textarea
            value={systemPrompt}
            onChange={(e) => setSystemPrompt(e.target.value)}
            className="min-h-[120px] text-xs font-mono resize-none"
            placeholder="Define how this agent thinks and responds..."
          />
        </div>

        {/* Skills */}
        <div>
          <div className="flex items-center justify-between mb-1.5">
            <label className="text-xs font-semibold text-slate-700">Skills</label>
            <button onClick={addSkill} className="flex items-center gap-1 text-xs text-indigo-600 hover:text-indigo-800">
              <Plus className="h-3.5 w-3.5" /> Add Skill
            </button>
          </div>
          <div className="space-y-2">
            {skills.map((skill, i) => (
              <div key={i} className="flex items-center gap-2">
                <input
                  value={skill.name}
                  onChange={(e) => updateSkill(i, { name: e.target.value })}
                  placeholder="Skill name"
                  className="flex-1 h-8 px-2 text-xs border rounded-md bg-white focus:outline-none focus:ring-1 focus:ring-indigo-400"
                />
                <Select value={skill.expertise} onValueChange={(v) => updateSkill(i, { expertise: v as SkillItem["expertise"] })}>
                  <SelectTrigger className="w-32 h-8 text-xs">
                    <SelectValue />
                  </SelectTrigger>
                  <SelectContent>
                    {EXPERTISE.map((e) => (
                      <SelectItem key={e} value={e} className="text-xs capitalize">{e}</SelectItem>
                    ))}
                  </SelectContent>
                </Select>
                <button onClick={() => removeSkill(i)} className="text-slate-300 hover:text-red-500 flex-shrink-0">
                  <Trash2 className="h-3.5 w-3.5" />
                </button>
              </div>
            ))}
            {skills.length === 0 && (
              <p className="text-xs text-slate-400 italic">No skills defined — click Add Skill.</p>
            )}
          </div>
        </div>

        {/* Tone */}
        <div>
          <label className="text-xs font-semibold text-slate-700 mb-1.5 block">Tone</label>
          <div className="flex gap-2 flex-wrap">
            {TONES.map((t) => (
              <button
                key={t.value}
                onClick={() => setTone(t.value as AgentSkillProfile["tone"])}
                className={cn(
                  "px-3 py-1.5 rounded-full text-xs font-medium border transition-colors",
                  tone === t.value
                    ? "bg-indigo-600 text-white border-indigo-600"
                    : "bg-white text-slate-600 border-slate-200 hover:border-indigo-300"
                )}
              >
                {t.label}
              </button>
            ))}
          </div>
        </div>

        {/* Custom Instructions */}
        <div>
          <label className="text-xs font-semibold text-slate-700 mb-1.5 block">Custom Instructions</label>
          <Textarea
            value={customInstr}
            onChange={(e) => setCustomInstr(e.target.value)}
            className="min-h-[80px] text-xs resize-none"
            placeholder='e.g. "Always consider mobile users first" or "Prefer TypeScript over JavaScript"'
          />
        </div>

        {/* Preview */}
        <Card className="bg-slate-50 border-slate-200">
          <CardHeader className="pb-2 pt-3 px-3">
            <CardTitle className="text-xs font-semibold text-slate-600 flex items-center justify-between">
              Agent Preview
              <button onClick={() => setShowPreview((v) => !v)} className="text-indigo-500 hover:text-indigo-700 text-xs font-normal">
                {showPreview ? "Hide" : "Show"}
              </button>
            </CardTitle>
          </CardHeader>
          {showPreview && (
            <CardContent className="px-3 pb-3">
              <p className="text-xs text-slate-700 whitespace-pre-wrap leading-relaxed">
                {buildPreview(profile, skills, tone, customInstr)}
              </p>
            </CardContent>
          )}
        </Card>
      </div>

      {/* Actions */}
      <div className="pt-4 border-t mt-4 flex gap-2">
        <Button
          onClick={save}
          disabled={saving || !isDirty}
          className="flex-1 bg-indigo-600 hover:bg-indigo-700 h-9 text-sm gap-1.5"
        >
          <Save className="h-4 w-4" />
          {saving ? "Saving…" : "Save Changes"}
        </Button>
        <Button
          variant="outline"
          onClick={reset}
          disabled={resetting || profile.is_default}
          className="h-9 text-sm gap-1.5 text-red-600 border-red-200 hover:bg-red-50"
        >
          <RotateCcw className="h-4 w-4" />
          {resetting ? "Resetting…" : "Reset"}
        </Button>
      </div>
    </div>
  );
}
