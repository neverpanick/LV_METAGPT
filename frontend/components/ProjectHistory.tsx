"use client";
import { useEffect, useState } from "react";
import Link from "next/link";
import { Download, ExternalLink, Clock, CheckCircle2, AlertCircle, Loader2, StopCircle, Trash2 } from "lucide-react";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { api } from "@/lib/api";
import { Project, PipelineStage } from "@/types";
import { cn } from "@/lib/utils";
import { useToast } from "@/hooks/use-toast";

const STATUS_STYLE: Record<PipelineStage, string> = {
  idle:              "bg-slate-100 text-slate-600",
  pending:           "bg-slate-100 text-slate-600",
  screen_analysis:   "bg-cyan-100 text-cyan-700",
  app_understanding: "bg-cyan-100 text-cyan-700",
  flowchart_review:  "bg-cyan-100 text-cyan-700",
  planning:          "bg-blue-100 text-blue-700",
  awaiting_approval: "bg-amber-100 text-amber-700",
  building:          "bg-indigo-100 text-indigo-700",
  testing:           "bg-purple-100 text-purple-700",
  documenting:       "bg-purple-100 text-purple-700",
  previewing:        "bg-teal-100 text-teal-700",
  done:              "bg-green-100 text-green-700",
  stopped:           "bg-amber-100 text-amber-700",
  error:             "bg-red-100 text-red-700",
};

function StatusIcon({ status }: { status: PipelineStage }) {
  if (status === "done")    return <CheckCircle2 className="h-3.5 w-3.5" />;
  if (status === "error")   return <AlertCircle  className="h-3.5 w-3.5" />;
  if (status === "stopped") return <StopCircle     className="h-3.5 w-3.5" />;
  if (["planning", "building", "testing", "awaiting_approval"].includes(status))
    return <Loader2 className="h-3.5 w-3.5 animate-spin" />;
  return <Clock className="h-3.5 w-3.5" />;
}

function timeAgo(dateStr: string) {
  try {
    const diff = Date.now() - new Date(dateStr).getTime();
    const mins = Math.floor(diff / 60000);
    if (mins < 1) return "just now";
    if (mins < 60) return `${mins}m ago`;
    const hrs = Math.floor(mins / 60);
    if (hrs < 24) return `${hrs}h ago`;
    return `${Math.floor(hrs / 24)}d ago`;
  } catch {
    return "";
  }
}

export default function ProjectHistory() {
  const [projects, setProjects] = useState<Project[]>([]);
  const [loading, setLoading] = useState(true);
  const [deletingId, setDeletingId] = useState<number | null>(null);
  const { toast } = useToast();

  useEffect(() => {
    api.getProjects()
      .then(setProjects)
      .catch(() => {})
      .finally(() => setLoading(false));
  }, []);

  const handleDelete = async (e: React.MouseEvent, projectId: number) => {
    e.preventDefault();
    e.stopPropagation();
    if (!confirm("Delete this project permanently?")) return;
    setDeletingId(projectId);
    try {
      await api.deleteProject(projectId);
      setProjects((ps) => ps.filter((p) => p.id !== projectId));
      toast({ title: "Project deleted" });
    } catch {
      toast({ title: "Could not delete project", variant: "destructive" });
    } finally {
      setDeletingId(null);
    }
  };

  if (loading) return null;
  if (projects.length === 0) return null;

  return (
    <Card>
      <CardHeader className="pb-3">
        <CardTitle className="text-base">Previous Builds</CardTitle>
      </CardHeader>
      <CardContent>
        <ul className="divide-y">
          {projects.slice(0, 8).map((p) => (
            <li key={p.id} className="py-3 flex items-center gap-3">
              <div className="flex-1 min-w-0">
                <div className="flex items-center gap-2 mb-0.5">
                  <span className="text-sm font-medium text-slate-800 truncate">{p.name}</span>
                  <span
                    className={cn(
                      "flex items-center gap-1 text-xs px-2 py-0.5 rounded-full font-medium",
                      STATUS_STYLE[p.status] || STATUS_STYLE.idle
                    )}
                  >
                    <StatusIcon status={p.status} />
                    {p.status.replace("_", " ")}
                  </span>
                </div>
                <p className="text-xs text-slate-400 truncate">{p.requirement.slice(0, 80)}</p>
                <p className="text-[10px] text-slate-300 mt-0.5">{timeAgo(p.created_at)}</p>
              </div>

              <div className="flex items-center gap-1.5 flex-shrink-0">
                <Link href={`/project/${p.id}`}>
                  <Button variant="ghost" size="sm" className="h-7 gap-1 text-xs">
                    <ExternalLink className="h-3.5 w-3.5" />
                    Open
                  </Button>
                </Link>
                {p.status === "done" && p.code_data && (
                  <a href={api.downloadUrl(p.id)} target="_blank" rel="noreferrer">
                    <Button variant="outline" size="sm" className="h-7 gap-1 text-xs">
                      <Download className="h-3.5 w-3.5" />
                      ZIP
                    </Button>
                  </a>
                )}
                <Button
                  variant="ghost"
                  size="sm"
                  className="h-7 w-7 p-0 text-slate-400 hover:text-red-500 hover:bg-red-50"
                  onClick={(e) => handleDelete(e, p.id)}
                  disabled={deletingId === p.id}
                >
                  <Trash2 className="h-3.5 w-3.5" />
                </Button>
              </div>
            </li>
          ))}
        </ul>
      </CardContent>
    </Card>
  );
}
