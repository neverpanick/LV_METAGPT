"use client";

import { useEffect, useMemo, useState } from "react";
import Link from "next/link";
import {
  Download,
  Eye,
  FileText,
  FlaskConical,
  Loader2,
  Plus,
  Search,
  Sparkles,
  Trash2,
} from "lucide-react";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import AppShell from "@/components/AppShell";
import DeleteDialog from "@/components/DeleteDialog";
import { api } from "@/lib/api";
import { useToast } from "@/hooks/use-toast";
import { cn } from "@/lib/utils";
import type { PipelineStage, Platform, Project } from "@/types";

const API_BASE = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";

const PLATFORM_LABEL: Record<Platform, string> = {
  web: "Web",
  mobile: "Mobile",
  desktop: "Desktop",
  mobile_web: "Mobile + Web",
  desktop_web: "Desktop + Web",
  all: "All Platforms",
};

const PLATFORM_ICON: Record<Platform, string> = {
  web: "🌐",
  mobile: "📱",
  desktop: "🖥️",
  mobile_web: "📱🌐",
  desktop_web: "🖥️🌐",
  all: "🌐📱🖥️",
};

type StatusBucket = "all" | "completed" | "running" | "stopped" | "failed";
type PlatformFilter = "all" | "web" | "mobile" | "desktop";
type SortKey = "newest" | "oldest" | "platform";

function statusBucket(s: PipelineStage): StatusBucket {
  if (s === "done") return "completed";
  if (s === "stopped") return "stopped";
  if (s === "error") return "failed";
  if (s === "idle" || s === "pending") return "running";
  return "running";
}

function statusBadge(s: PipelineStage) {
  const bucket = statusBucket(s);
  switch (bucket) {
    case "completed": return { label: "Completed", cls: "bg-emerald-100 text-emerald-700", dot: "bg-emerald-500" };
    case "stopped":   return { label: "Stopped",   cls: "bg-amber-100 text-amber-700",   dot: "bg-amber-500" };
    case "failed":    return { label: "Failed",    cls: "bg-red-100 text-red-700",       dot: "bg-red-500" };
    default:          return { label: "Running",   cls: "bg-blue-100 text-blue-700",     dot: "bg-blue-500 animate-pulse" };
  }
}

function formatDuration(start?: string | null, end?: string | null) {
  if (!start || !end) return null;
  const ms = new Date(end).getTime() - new Date(start).getTime();
  if (ms <= 0 || !Number.isFinite(ms)) return null;
  const s = Math.round(ms / 1000);
  if (s < 60) return `${s}s`;
  const m = Math.floor(s / 60);
  const r = s % 60;
  if (m < 60) return r > 0 ? `${m}m ${r}s` : `${m}m`;
  const h = Math.floor(m / 60);
  return `${h}h ${m % 60}m`;
}

function projectThumb(p: Project): string | null {
  const path = p.screen_paths?.[0];
  if (!path) return null;
  const normalised = path.replace(/\\/g, "/").replace(/^uploads\//, "");
  return `${API_BASE}/uploads/${normalised}`;
}

export default function HistoryPage() {
  const { toast } = useToast();
  const [projects, setProjects] = useState<Project[]>([]);
  const [loading, setLoading] = useState(true);
  const [query, setQuery] = useState("");
  const [platformFilter, setPlatformFilter] = useState<PlatformFilter>("all");
  const [statusFilter, setStatusFilter] = useState<StatusBucket>("all");
  const [sort, setSort] = useState<SortKey>("newest");
  const [pendingDelete, setPendingDelete] = useState<Project | null>(null);
  const [deleting, setDeleting] = useState(false);

  const load = async () => {
    setLoading(true);
    try {
      const data = await api.getProjects();
      setProjects(data);
    } catch {
      toast({ title: "Could not load projects", variant: "destructive" });
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => { load(); }, []);  // eslint-disable-line react-hooks/exhaustive-deps

  const filtered = useMemo(() => {
    let xs = projects.slice();

    if (platformFilter !== "all") {
      xs = xs.filter((p) => {
        if (platformFilter === "web")     return p.platform === "web" || p.platform === "mobile_web" || p.platform === "desktop_web" || p.platform === "all";
        if (platformFilter === "mobile")  return p.platform === "mobile" || p.platform === "mobile_web" || p.platform === "all";
        if (platformFilter === "desktop") return p.platform === "desktop" || p.platform === "desktop_web" || p.platform === "all";
        return true;
      });
    }
    if (statusFilter !== "all") {
      xs = xs.filter((p) => statusBucket(p.status) === statusFilter);
    }
    if (query.trim()) {
      const q = query.trim().toLowerCase();
      xs = xs.filter((p) => p.name.toLowerCase().includes(q) || p.requirement.toLowerCase().includes(q));
    }

    if (sort === "newest") xs.sort((a, b) => new Date(b.created_at).getTime() - new Date(a.created_at).getTime());
    else if (sort === "oldest") xs.sort((a, b) => new Date(a.created_at).getTime() - new Date(b.created_at).getTime());
    else if (sort === "platform") xs.sort((a, b) => a.platform.localeCompare(b.platform));

    return xs;
  }, [projects, platformFilter, statusFilter, query, sort]);

  const handleDelete = async () => {
    if (!pendingDelete) return;
    setDeleting(true);
    try {
      await api.deleteProject(pendingDelete.id);
      toast({ title: "Project deleted" });
      setPendingDelete(null);
      load();
    } catch {
      toast({ title: "Could not delete project", variant: "destructive" });
    } finally {
      setDeleting(false);
    }
  };

  return (
    <AppShell title="Project History" subtitle={`${projects.length} ${projects.length === 1 ? "project" : "projects"}`}>
      <div className="max-w-7xl mx-auto px-6 py-6">
        {/* Filters */}
        <div className="bg-white border border-slate-200 rounded-2xl px-4 py-3 mb-6 flex flex-wrap gap-3 items-center">
          <div className="relative flex-1 min-w-[200px]">
            <Search className="absolute left-2.5 top-1/2 -translate-y-1/2 h-3.5 w-3.5 text-slate-400" />
            <Input
              placeholder="Search projects…"
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              className="h-9 pl-8 text-sm"
            />
          </div>
          <FilterChips
            label="Platform"
            value={platformFilter}
            options={[
              { v: "all",     l: "All" },
              { v: "web",     l: "Web" },
              { v: "mobile",  l: "Mobile" },
              { v: "desktop", l: "Desktop" },
            ]}
            onChange={(v) => setPlatformFilter(v as PlatformFilter)}
          />
          <FilterChips
            label="Status"
            value={statusFilter}
            options={[
              { v: "all",       l: "All" },
              { v: "completed", l: "Completed" },
              { v: "running",   l: "Running" },
              { v: "stopped",   l: "Stopped" },
              { v: "failed",    l: "Failed" },
            ]}
            onChange={(v) => setStatusFilter(v as StatusBucket)}
          />
          <div className="flex items-center gap-2">
            <span className="text-xs text-slate-500">Sort</span>
            <select
              value={sort}
              onChange={(e) => setSort(e.target.value as SortKey)}
              className="h-9 text-sm border border-slate-200 rounded-md px-2 bg-white focus:outline-none focus:ring-2 focus:ring-indigo-300"
            >
              <option value="newest">Newest</option>
              <option value="oldest">Oldest</option>
              <option value="platform">Platform</option>
            </select>
          </div>
        </div>

        {/* Content */}
        {loading ? (
          <div className="flex items-center justify-center py-20">
            <Loader2 className="h-8 w-8 animate-spin text-slate-400" />
          </div>
        ) : filtered.length === 0 ? (
          <EmptyState hasAny={projects.length > 0} />
        ) : (
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-4">
            {filtered.map((p) => (
              <ProjectCard key={p.id} project={p} onDelete={() => setPendingDelete(p)} />
            ))}
          </div>
        )}
      </div>

      <DeleteDialog
        open={!!pendingDelete}
        projectName={pendingDelete?.name || ""}
        onConfirm={handleDelete}
        onCancel={() => setPendingDelete(null)}
        loading={deleting}
      />
    </AppShell>
  );
}

// ── pieces ────────────────────────────────────────────────────────────────────

function FilterChips({ label, value, options, onChange }: {
  label: string;
  value: string;
  options: Array<{ v: string; l: string }>;
  onChange: (v: string) => void;
}) {
  return (
    <div className="flex items-center gap-1.5">
      <span className="text-xs text-slate-500">{label}</span>
      <div className="flex gap-1 bg-slate-100 rounded-lg p-1">
        {options.map((o) => (
          <button
            key={o.v}
            onClick={() => onChange(o.v)}
            className={cn(
              "px-2.5 py-1 rounded-md text-xs font-medium transition-colors",
              value === o.v ? "bg-white shadow-sm text-slate-900" : "text-slate-500 hover:text-slate-700"
            )}
          >
            {o.l}
          </button>
        ))}
      </div>
    </div>
  );
}

function ProjectCard({ project: p, onDelete }: { project: Project; onDelete: () => void }) {
  const badge = statusBadge(p.status);
  const duration = formatDuration(p.created_at, p.completed_at);
  const thumb = projectThumb(p);
  const created = new Date(p.created_at);
  const platformLabel = PLATFORM_LABEL[p.platform] || p.platform;
  const platformIcon = PLATFORM_ICON[p.platform] || "📦";
  const hasCode = p.file_count > 0;

  return (
    <div className="bg-white border border-slate-200 rounded-2xl overflow-hidden shadow-sm hover:shadow-md hover:-translate-y-0.5 transition-all">
      {/* Thumbnail */}
      <Link href={`/project/${p.id}`} className="block aspect-[16/10] bg-slate-100 relative overflow-hidden">
        {thumb ? (
          // eslint-disable-next-line @next/next/no-img-element
          <img src={thumb} alt={p.name} className="w-full h-full object-cover" />
        ) : (
          <div className="w-full h-full flex items-center justify-center text-5xl bg-gradient-to-br from-slate-50 to-slate-100">
            {platformIcon}
          </div>
        )}
        <span className={cn("absolute top-2 left-2 inline-flex items-center gap-1 px-2 py-0.5 text-[10px] font-semibold rounded-full", badge.cls)}>
          <span className={cn("w-1.5 h-1.5 rounded-full", badge.dot)} />
          {badge.label}
        </span>
        <span className="absolute top-2 right-2 inline-flex items-center gap-1 px-2 py-0.5 text-[10px] font-medium rounded-full bg-white/90 text-slate-700 border border-slate-200">
          {platformIcon} {platformLabel}
        </span>
      </Link>

      {/* Body */}
      <div className="p-4">
        <h3 className="font-semibold text-slate-900 text-sm leading-snug line-clamp-2 mb-1">
          {p.name.slice(0, 80)}
        </h3>
        <p className="text-xs text-slate-500">
          {created.toLocaleDateString()} · {created.toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" })}
          {duration && <> · {duration}</>}
        </p>

        <div className="flex items-center gap-3 mt-3 text-[11px] text-slate-500">
          <span className="inline-flex items-center gap-1">
            <FileText className="h-3 w-3" />
            {p.file_count} files
          </span>
          {p.tests_total > 0 && (
            <span className="inline-flex items-center gap-1">
              <FlaskConical className="h-3 w-3" />
              {p.tests_passed}/{p.tests_total} tests
            </span>
          )}
        </div>

        <div className="flex gap-1.5 mt-4">
          <Link href={`/project/${p.id}`} className="flex-1">
            <Button variant="outline" size="sm" className="w-full h-8 text-xs gap-1">
              <Eye className="h-3.5 w-3.5" />
              View
            </Button>
          </Link>
          {hasCode ? (
            <a href={`${API_BASE}/projects/${p.id}/download`} target="_blank" rel="noreferrer" className="flex-1">
              <Button variant="outline" size="sm" className="w-full h-8 text-xs gap-1">
                <Download className="h-3.5 w-3.5" />
                Download
              </Button>
            </a>
          ) : (
            <Button variant="outline" size="sm" className="flex-1 h-8 text-xs gap-1" disabled>
              <Download className="h-3.5 w-3.5" />
              Download
            </Button>
          )}
          <Button
            variant="outline"
            size="sm"
            className="h-8 px-2 text-red-600 hover:bg-red-50 border-red-100"
            onClick={onDelete}
            aria-label="Delete project"
          >
            <Trash2 className="h-3.5 w-3.5" />
          </Button>
        </div>
      </div>
    </div>
  );
}

function EmptyState({ hasAny }: { hasAny: boolean }) {
  return (
    <div className="bg-white border border-dashed border-slate-200 rounded-2xl px-6 py-16 text-center">
      <div className="text-6xl mb-4">🛠️</div>
      <h3 className="text-lg font-semibold text-slate-900 mb-1">
        {hasAny ? "No matching projects" : "No projects yet"}
      </h3>
      <p className="text-sm text-slate-500 max-w-md mx-auto mb-6">
        {hasAny
          ? "Try widening your filters."
          : "Start your first project and AgentForge will build it for you."}
      </p>
      <Link href="/">
        <Button className="bg-indigo-600 hover:bg-indigo-700 gap-2">
          {hasAny ? <Plus className="h-4 w-4" /> : <Sparkles className="h-4 w-4" />}
          Start Building
        </Button>
      </Link>
    </div>
  );
}
