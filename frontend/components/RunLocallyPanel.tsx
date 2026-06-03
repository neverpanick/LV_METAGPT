"use client";

import { useEffect, useState } from "react";
import {
  AlertTriangle,
  Copy,
  ExternalLink,
  FolderOpen,
  Loader2,
  Terminal,
} from "lucide-react";
import { Button } from "@/components/ui/button";
import { api } from "@/lib/api";
import { useToast } from "@/hooks/use-toast";

interface Step {
  id: string;
  title: string;
  cwd: string;
  commands: string[];
  open_url: string | null;
}

export default function RunLocallyPanel({ projectId }: { projectId: number }) {
  const { toast } = useToast();
  const [loading, setLoading] = useState(true);
  const [workspace, setWorkspace] = useState<string>("");
  const [steps, setSteps] = useState<Step[]>([]);
  const [pythonNote, setPythonNote] = useState<string | null>(null);

  useEffect(() => {
    api.runLocally(projectId)
      .then((data) => {
        setWorkspace(data.workspace);
        setSteps(data.steps);
        setPythonNote(data.python_note);
      })
      .catch((err) => {
        toast({ title: "Could not load run instructions", description: String(err), variant: "destructive" });
      })
      .finally(() => setLoading(false));
  }, [projectId, toast]);

  const copy = (text: string) => {
    navigator.clipboard.writeText(text);
    toast({ title: "Copied" });
  };

  const openFolder = async () => {
    try {
      await api.openFolder(projectId);
      toast({ title: "Folder opened" });
    } catch (err) {
      toast({ title: "Could not open folder", description: String(err), variant: "destructive" });
    }
  };

  const openTerminal = async (step?: string) => {
    try {
      await api.openTerminal(projectId, step);
      toast({ title: "Terminal opened" });
    } catch (err) {
      toast({ title: "Could not open terminal", description: String(err), variant: "destructive" });
    }
  };

  if (loading) {
    return (
      <div className="h-full flex items-center justify-center">
        <Loader2 className="h-8 w-8 animate-spin text-slate-400" />
      </div>
    );
  }

  return (
    <div className="h-full overflow-y-auto bg-slate-50">
      <div className="max-w-2xl mx-auto px-5 py-6 space-y-5">
        <header>
          <h2 className="text-base font-bold text-slate-900">Run on your PC</h2>
          <p className="text-xs text-slate-500">No port conflicts, no fragile previews — you run it, you control it.</p>
        </header>

        <div className="bg-white border border-slate-200 rounded-2xl p-4">
          <p className="text-[10px] font-semibold text-slate-400 uppercase tracking-wider mb-1">Project folder</p>
          <div className="flex items-center gap-2">
            <code className="flex-1 text-xs font-mono text-slate-700 bg-slate-50 rounded-md px-2 py-1.5 truncate">
              {workspace}
            </code>
            <Button size="sm" variant="outline" className="h-8 text-xs gap-1.5 flex-shrink-0" onClick={() => copy(workspace)}>
              <Copy className="h-3.5 w-3.5" />
              Copy
            </Button>
            <Button size="sm" variant="outline" className="h-8 text-xs gap-1.5 flex-shrink-0" onClick={openFolder}>
              <FolderOpen className="h-3.5 w-3.5" />
              Open
            </Button>
            <Button size="sm" variant="outline" className="h-8 text-xs gap-1.5 flex-shrink-0" onClick={() => openTerminal("workspace")}>
              <Terminal className="h-3.5 w-3.5" />
              Terminal
            </Button>
          </div>
        </div>

        {pythonNote && (
          <div className="bg-amber-50 border border-amber-200 rounded-xl px-3 py-2 flex items-start gap-2 text-[11px] text-amber-900">
            <AlertTriangle className="h-4 w-4 text-amber-600 flex-shrink-0 mt-0.5" />
            <p>{pythonNote}</p>
          </div>
        )}

        {steps.map((step, i) => (
          <div key={i} className="bg-white border border-slate-200 rounded-2xl p-4">
            <div className="flex items-center justify-between mb-3 gap-2 flex-wrap">
              <h3 className="text-sm font-semibold text-slate-900">{step.title}</h3>
              <div className="flex items-center gap-1.5">
                <Button size="sm" variant="outline" className="h-7 text-xs gap-1" onClick={() => openTerminal(step.id)}>
                  <Terminal className="h-3 w-3" />
                  Open terminal here
                </Button>
                {step.open_url && (
                  <a href={step.open_url} target="_blank" rel="noreferrer">
                    <Button size="sm" variant="outline" className="h-7 text-xs gap-1">
                      <ExternalLink className="h-3 w-3" />
                      {step.open_url}
                    </Button>
                  </a>
                )}
              </div>
            </div>
            {step.cwd && (
              <div className="mb-2 text-[10px] text-slate-400">
                Working dir: <code className="font-mono">{step.cwd}</code>
              </div>
            )}
            <div className="space-y-1.5">
              {step.commands.map((cmd, j) => (
                <div key={j} className="flex items-center gap-2 group">
                  <span className="text-[10px] text-slate-400 font-mono w-5 text-right">{j + 1}.</span>
                  <code className="flex-1 text-xs font-mono bg-slate-900 text-emerald-300 rounded-md px-2 py-1.5 truncate">
                    {cmd}
                  </code>
                  <button
                    onClick={() => copy(cmd)}
                    className="opacity-0 group-hover:opacity-100 transition text-slate-400 hover:text-slate-700 flex-shrink-0"
                    aria-label="Copy"
                  >
                    <Copy className="h-3.5 w-3.5" />
                  </button>
                </div>
              ))}
            </div>
          </div>
        ))}

        <div className="bg-amber-50 border border-amber-200 rounded-xl px-3 py-2 text-[11px] text-amber-800">
          💡 Once both terminals are running, open the URL from Terminal 2 in your browser. Press Ctrl+C in each terminal to stop.
        </div>
      </div>
    </div>
  );
}
