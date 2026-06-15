"use client";

import { useEffect, useRef, useState } from "react";
import { useParams, useRouter } from "next/navigation";
import Link from "next/link";
import { ArrowLeft, Download, Wifi, WifiOff, Play } from "lucide-react";

import { api } from "@/lib/api";
import { connectWS, disconnectWS } from "@/lib/websocket";
import { useStore } from "@/lib/store";
import { Button } from "@/components/ui/button";
import AgentFeed from "@/components/AgentFeed";
import ProjectSidebar from "@/components/ProjectSidebar";
import ScreensPanel from "@/components/ScreensPanel";
import CodeViewer from "@/components/CodeViewer";
import StopDialog from "@/components/StopDialog";
import DeleteDialog from "@/components/DeleteDialog";
import ScreenAnalysis from "@/components/ScreenAnalysis";
import AppUnderstandingView from "@/components/AppUnderstandingView";
import FlowchartView from "@/components/FlowchartView";
import PreviewPanel from "@/components/PreviewPanel";
import MobileDownloadPanel from "@/components/MobileDownloadPanel";
import DesktopDownloadPanel from "@/components/DesktopDownloadPanel";
import TestResultsPanel from "@/components/TestResultsPanel";
import DocsViewer from "@/components/DocsViewer";
import { BookOpen } from "lucide-react";
import { useToast } from "@/hooks/use-toast";
import { cn } from "@/lib/utils";

export default function ProjectPage() {
  const params = useParams();
  const router = useRouter();
  const { toast } = useToast();
  const id = Number(params.id);

  const pollingRef = useRef<ReturnType<typeof setInterval> | null>(null);
  const stageRef   = useRef<string>("idle");

  const {
    currentProject, setCurrentProject,
    pipelineStage,  setPipelineStage,
    wsConnected,
    clearMessages,  addMessage,
    agentProfiles,  setAgentProfiles,
    setTestResults,
    setBuildArtifacts, setKeystore,
  } = useStore();

  stageRef.current = pipelineStage;

  const [showStop,   setShowStop]   = useState(false);
  const [showDelete, setShowDelete] = useState(false);
  const [stopping,   setStopping]   = useState(false);
  const [resuming,   setResuming]   = useState(false);
  const [deleting,   setDeleting]   = useState(false);
  const [showCode,   setShowCode]   = useState(false);
  const [showDocs,   setShowDocs]   = useState(false);
  const [mobileTab,  setMobileTab]  = useState<"downloads" | "preview">("downloads");

  const isMobile = (currentProject?.platform || "web") === "mobile";
  const isDesktop = (currentProject?.platform || "web") === "desktop";
  const isScreenPhase = ["screen_analysis", "app_understanding", "flowchart_review"].includes(pipelineStage);
  const isAgentPhase  = !isScreenPhase && pipelineStage !== "idle" && pipelineStage !== "pending";

  // Load project, history, agents, connect WS
  useEffect(() => {
    if (!id) return;
    clearMessages();

    // Load agent profiles for customized badges
    if (agentProfiles.length === 0) {
      api.getAgents().then(setAgentProfiles).catch(() => {});
    }

    // Load project
    api.getProject(id).then((p) => {
      setCurrentProject(p);
      setPipelineStage(p.status);
      if (p.code_data?.test_results) setTestResults(p.code_data.test_results);
      if (p.code_data?.build_results?.builds) setBuildArtifacts(p.code_data.build_results.builds);
      if (p.code_data?.keystore) setKeystore(p.code_data.keystore);
    });

    // Load persisted messages (history / reconnect)
    api.getMessages(id).then((msgs) => {
      msgs.forEach((m) =>
        addMessage({
          id: `history-${m.id}`,
          type: m.type,
          agent_name: m.agent_name,
          agent_role: m.agent_role as never,
          message: m.message,
          color: m.color,
          timestamp: m.timestamp || new Date().toISOString(),
          data: m.data || {},
        })
      );
    }).catch(() => {});

    // Connect WebSocket always — needed for agent feed streaming AND chat panel streaming
    connectWS(id);

    pollingRef.current = setInterval(async () => {
      try {
        const p = await api.getProject(id);
        setCurrentProject(p);
        if (p.status !== stageRef.current) setPipelineStage(p.status);
        if (["done", "error", "stopped"].includes(p.status)) {
          if (pollingRef.current) clearInterval(pollingRef.current);
        }
      } catch {}
    }, 5000);

    return () => {
      disconnectWS();
      if (pollingRef.current) clearInterval(pollingRef.current);
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [id]);

  const isDone    = pipelineStage === "done"    || currentProject?.status === "done";
  const isStopped = pipelineStage === "stopped" || currentProject?.status === "stopped";
  const hasCode   = !!(currentProject?.code_data?.files?.length);
  const isOver    = isDone || isStopped || pipelineStage === "error";

  const handleStop = async () => {
    setStopping(true);
    try {
      await api.stopProject(id);
      setPipelineStage("stopped");
      setCurrentProject({ ...currentProject!, status: "stopped" });
      setShowStop(false);
      toast({ title: "Project stopped", description: "Your progress has been saved." });
    } catch {
      toast({ title: "Could not stop project", variant: "destructive" });
    } finally {
      setStopping(false);
    }
  };

  const handleResume = async () => {
    setResuming(true);
    try {
      await api.resumeProject(id);
      toast({ title: "Resuming build", description: "Continuing from the last checkpoint." });
      setPipelineStage(currentProject?.plan_data ? "building" : "planning");
      // Re-open the live channel and restart polling (it was cleared when the project stopped).
      connectWS(id);
      if (pollingRef.current) clearInterval(pollingRef.current);
      pollingRef.current = setInterval(async () => {
        try {
          const p = await api.getProject(id);
          setCurrentProject(p);
          if (p.status !== stageRef.current) setPipelineStage(p.status);
          if (["done", "error", "stopped"].includes(p.status)) {
            if (pollingRef.current) clearInterval(pollingRef.current);
          }
        } catch {}
      }, 5000);
    } catch (e: any) {
      toast({
        title: "Could not resume",
        description: e?.message || "Try again in a moment.",
        variant: "destructive",
      });
    } finally {
      setResuming(false);
    }
  };

  const canResume =
    !resuming &&
    (isStopped ||
      pipelineStage === "error" ||
      currentProject?.status === "stopped" ||
      currentProject?.status === "error");

  const handleDelete = async () => {
    setDeleting(true);
    try {
      await api.deleteProject(id);
      disconnectWS();
      toast({ title: "Project deleted" });
      router.push("/");
    } catch {
      toast({ title: "Could not delete project", variant: "destructive" });
      setDeleting(false);
    }
  };

  // The right-hand result panel for the preview/done phases.
  const ResultPanel = () => {
    if (isDesktop) {
      return <DesktopDownloadPanel projectId={id} project={currentProject} />;
    }
    if (isMobile) {
      return (
        <div className="h-full flex flex-col overflow-hidden">
          <div className="flex gap-0.5 bg-slate-100 m-2 rounded-md p-0.5 flex-shrink-0 self-start">
            <button
              onClick={() => setMobileTab("downloads")}
              className={cn(
                "px-3 py-1 rounded-sm text-xs font-medium transition-colors",
                mobileTab === "downloads" ? "bg-white text-slate-900 shadow-sm" : "text-slate-500 hover:text-slate-700"
              )}
            >
              Downloads
            </button>
            <button
              onClick={() => setMobileTab("preview")}
              className={cn(
                "px-3 py-1 rounded-sm text-xs font-medium transition-colors",
                mobileTab === "preview" ? "bg-white text-slate-900 shadow-sm" : "text-slate-500 hover:text-slate-700"
              )}
            >
              Live Preview
            </button>
          </div>
          <div className="flex-1 overflow-hidden">
            {mobileTab === "downloads" ? (
              <MobileDownloadPanel projectId={id} project={currentProject} />
            ) : (
              <PreviewPanel
                projectId={id}
                platform="mobile"
                appName={currentProject?.name || "Your app"}
                hasCode={hasCode}
                fixAgents={["FrontendDeveloper", "BackendDeveloper", "QATester"]}
              />
            )}
          </div>
        </div>
      );
    }
    return (
      <PreviewPanel
        projectId={id}
        platform={currentProject?.platform || "web"}
        appName={currentProject?.name || "Your app"}
        hasCode={hasCode}
        fixAgents={["FrontendDeveloper", "BackendDeveloper", "QATester"]}
      />
    );
  };

  return (
    <div className="h-screen flex flex-col overflow-hidden bg-slate-50">
      {/* Top bar */}
      <header className="bg-white border-b flex-shrink-0 z-10">
        <div className="px-4 py-2.5 flex items-center gap-3">
          <Link href="/">
            <Button variant="ghost" size="sm" className="gap-1 h-8">
              <ArrowLeft className="h-4 w-4" />
              Back
            </Button>
          </Link>
          <div className="h-5 w-px bg-slate-200" />
          <div className="flex-1 min-w-0">
            <p className="font-semibold text-slate-900 text-sm truncate">{currentProject?.name || "Loading…"}</p>
            <p className="text-xs text-slate-400 truncate max-w-md">{currentProject?.requirement}</p>
          </div>
          <div className="flex items-center gap-2 flex-shrink-0">
            <span className="flex items-center gap-1 text-xs text-slate-500">
              {wsConnected
                ? <Wifi className="h-3.5 w-3.5 text-green-500" />
                : <WifiOff className="h-3.5 w-3.5 text-red-400" />}
              {wsConnected ? "Live" : "Reconnecting…"}
            </span>
            {hasCode && (
              <Button
                variant="outline"
                size="sm"
                className="h-8 gap-1 text-xs"
                onClick={() => setShowCode((v) => !v)}
              >
                {showCode ? "Hide Code" : "View Code"}
              </Button>
            )}
            {currentProject?.code_data?.files?.some((f) => (f.path || "").startsWith("docs/")) && (
              <Button
                variant="outline"
                size="sm"
                className="h-8 gap-1 text-xs"
                onClick={() => setShowDocs(true)}
              >
                <BookOpen className="h-3.5 w-3.5" />
                Docs
              </Button>
            )}
            {canResume && (
              <Button
                size="sm"
                disabled={resuming}
                onClick={handleResume}
                className="h-8 gap-1 text-xs bg-emerald-600 hover:bg-emerald-700"
                title="Continue this project from where it stopped"
              >
                <Play className="h-3.5 w-3.5" />
                {resuming ? "Resuming…" : "Resume"}
              </Button>
            )}
            {hasCode && (
              <a href={api.downloadUrl(id)} target="_blank" rel="noreferrer">
                <Button size="sm" className="h-8 gap-1 text-xs bg-indigo-600 hover:bg-indigo-700">
                  <Download className="h-3.5 w-3.5" />
                  Download
                </Button>
              </a>
            )}
          </div>
        </div>
      </header>

      {/* Three-column body */}
      <div className="flex-1 flex overflow-hidden">
        {/* Left sidebar */}
        <ProjectSidebar
          projectName={currentProject?.name || "…"}
          stage={pipelineStage}
          onStop={() => setShowStop(true)}
          onDelete={() => setShowDelete(true)}
        />

        {/* Center — switches based on phase */}
        <div className="flex-1 flex flex-col overflow-hidden">
          {pipelineStage === "screen_analysis" && (
            <ScreenAnalysis
              projectId={id}
              screenPaths={currentProject?.screen_paths || []}
              onAllConfirmed={() => {
                // Trigger connect endpoint to move to app_understanding
                api.connectScreens(id)
                  .then(() => setPipelineStage("app_understanding"))
                  .catch(() => toast({ title: "Could not connect screens", variant: "destructive" }));
              }}
            />
          )}

          {pipelineStage === "app_understanding" && (
            <AppUnderstandingView
              projectId={id}
              onConfirmed={() => setPipelineStage("flowchart_review")}
            />
          )}

          {pipelineStage === "flowchart_review" && (
            <FlowchartView
              projectId={id}
              onConfirmed={() => {
                setPipelineStage("planning");
                connectWS(id);
              }}
            />
          )}

          {!isScreenPhase && (showCode && hasCode ? (
            <div className="flex flex-1 overflow-hidden">
              <div className="w-1/2 flex flex-col overflow-hidden border-r">
                <AgentFeed projectId={id} />
              </div>
              <div className="w-1/2 overflow-hidden">
                <CodeViewer files={currentProject?.code_data?.files || []} />
              </div>
            </div>
          ) : pipelineStage === "testing" ? (
            <div className="flex flex-1 overflow-hidden">
              <div className="w-1/2 flex flex-col overflow-hidden border-r">
                <AgentFeed projectId={id} />
              </div>
              <div className="w-1/2 overflow-hidden">
                <TestResultsPanel live />
              </div>
            </div>
          ) : (pipelineStage === "previewing" || pipelineStage === "done" || pipelineStage === "documenting") && hasCode ? (
            <div className="flex flex-1 overflow-hidden">
              <div className="w-2/5 flex flex-col overflow-hidden border-r">
                <AgentFeed projectId={id} />
              </div>
              <div className="w-3/5 overflow-hidden">
                <ResultPanel />
              </div>
            </div>
          ) : (
            <AgentFeed projectId={id} />
          ))}
        </div>

        {/* Right screens panel — only during pre-build agent phases */}
        {!isScreenPhase && pipelineStage !== "previewing" && pipelineStage !== "done" && pipelineStage !== "documenting" && pipelineStage !== "testing" && (
          <ScreensPanel screenPaths={currentProject?.screen_paths || []} />
        )}
      </div>

      {/* Dialogs */}
      <StopDialog
        open={showStop}
        onConfirm={handleStop}
        onCancel={() => setShowStop(false)}
        loading={stopping}
      />
      <DeleteDialog
        open={showDelete}
        projectName={currentProject?.name || ""}
        onConfirm={handleDelete}
        onCancel={() => setShowDelete(false)}
        loading={deleting}
      />

      {showDocs && (
        <DocsViewer
          docs={(currentProject?.code_data?.files || []).filter((f) => (f.path || "").startsWith("docs/"))}
          onClose={() => setShowDocs(false)}
        />
      )}
    </div>
  );
}
