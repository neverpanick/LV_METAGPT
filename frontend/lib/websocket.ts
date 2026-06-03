"use client";
import { AgentMessage, AgentRole } from "@/types";
import { useStore } from "./store";

const WS_BASE = process.env.NEXT_PUBLIC_WS_URL || "ws://localhost:8000";

let ws: WebSocket | null = null;
let projectId: number | null = null;
let reconnectTimer: ReturnType<typeof setTimeout> | null = null;
let intentionallyClosed = false;

export function connectWS(id: number): void {
  if (
    ws &&
    projectId === id &&
    (ws.readyState === WebSocket.OPEN || ws.readyState === WebSocket.CONNECTING)
  ) {
    return;
  }
  intentionallyClosed = false;
  projectId = id;
  _connect();
}

export function disconnectWS(): void {
  intentionallyClosed = true;
  if (reconnectTimer) clearTimeout(reconnectTimer);
  ws?.close();
  ws = null;
  useStore.getState().setWsConnected(false);
}

function _connect(): void {
  if (!projectId) return;
  ws = new WebSocket(`${WS_BASE}/ws/${projectId}`);

  ws.onopen = () => {
    useStore.getState().setWsConnected(true);
  };

  ws.onmessage = (event) => {
    try {
      const raw = JSON.parse(event.data as string);
      _handleMessage(raw);
    } catch {}
  };

  ws.onerror = () => {
    useStore.getState().setWsConnected(false);
  };

  ws.onclose = () => {
    useStore.getState().setWsConnected(false);
    if (!intentionallyClosed) {
      reconnectTimer = setTimeout(() => _connect(), 2500);
    }
  };
}

let _msgCounter = 0;

function _handleMessage(raw: Record<string, unknown>): void {
  const store = useStore.getState();
  const msgType = raw.type as string;
  const agentRole = (raw.agent_role as string) || "system";

  // Streaming token — accumulate in buffer, don't add to message list
  if (msgType === "token") {
    store.appendToken(agentRole, (raw.message as string) || "");
    return;
  }

  // Token stream ended — clear buffer; the full message will follow
  if (msgType === "token_end") {
    store.clearStreamingToken(agentRole);
    return;
  }

  // Preview events (Day 8)
  if (msgType === "preview_ready" || msgType === "preview_failed") {
    const preview = raw.preview as Record<string, unknown> | undefined;
    if (preview) {
      store.setPreview(preview as never);
    }
    return;
  }
  if (msgType === "preview_restarting") {
    const cur = store.preview;
    if (cur) store.setPreview({ ...cur, status: "starting", message: "Restarting preview…" });
    return;
  }
  if (msgType === "preview_screenshot") {
    store.setPreviewScreenshot((raw.image as string) || null);
    return;
  }

  if (msgType === "requirement_analysis") {
    store.setRequirementAnalysis((raw.data as Record<string, unknown>) || null);
    return;
  }

  // ── Mobile build events (Day 10) ───────────────────────────────────────────
  if (msgType === "keystore_ready") {
    store.setKeystore((raw.keystore as never) || null);
    return;
  }
  if (msgType === "build_started") {
    store.updateBuildArtifact(raw.build_type as string, { status: "building", percent: 0 });
    return;
  }
  if (msgType === "build_progress") {
    const bt = raw.build_type as string;
    store.updateBuildArtifact(bt, {
      status: "building",
      percent: typeof raw.percent === "number" ? (raw.percent as number) : undefined,
    });
    return;
  }
  if (msgType === "build_complete") {
    const bt = raw.build_type as string;
    store.updateBuildArtifact(bt, {
      status: "success",
      percent: 100,
      file_size: (raw.file_size as string) || undefined,
      file_size_bytes: (raw.file_size_bytes as number) || undefined,
      duration_secs: (raw.duration_secs as number) || undefined,
      available: true,
    });
    return;
  }
  if (msgType === "build_failed") {
    store.updateBuildArtifact(raw.build_type as string, {
      status: "failed",
      error: (raw.error as string) || "Build failed",
    });
    return;
  }
  if (msgType === "build_status" || msgType === "build_fixed" || msgType === "build_all_complete") {
    // Surface as a system feed line so the user sees stage transitions.
    const text =
      msgType === "build_fixed" ? `🛠️ ${raw.fix_description || "Applied a fix; rebuilding…"}` :
      msgType === "build_all_complete" ? "📦 All builds finished." :
      `📱 ${raw.message || ""}`;
    if (text.trim()) {
      store.addMessage({
        id: `${Date.now()}-${++_msgCounter}`,
        type: "info",
        agent_name: "AgentForge",
        agent_role: "system",
        message: text,
        color: "indigo",
        timestamp: new Date().toISOString(),
        data: raw,
      });
    }
    return;
  }
  if (msgType === "build_log") {
    // High-signal build log lines go to the live test/build output stream.
    const level = (raw.level as string) || "log";
    if (level === "error" || level === "warn") {
      store.appendTestOutput({ message: (raw.message as string) || "", level, suite: "build" });
    }
    return;
  }
  if (msgType === "adb_install_started" || msgType === "adb_install_complete") {
    const text =
      msgType === "adb_install_started"
        ? `📲 Installing on device ${raw.serial}…`
        : (raw.success
            ? `✅ App installed on ${raw.model || raw.serial}`
            : `❌ Install failed on ${raw.model || raw.serial}`);
    store.addMessage({
      id: `${Date.now()}-${++_msgCounter}`,
      type: "info",
      agent_name: "AgentForge",
      agent_role: "system",
      message: text,
      color: raw.success === false ? "orange" : "green",
      timestamp: new Date().toISOString(),
      data: raw,
    });
    return;
  }

  // Real test execution (live output log)
  if (msgType === "test_output") {
    const data = (raw.data as Record<string, unknown>) || {};
    store.appendTestOutput({
      message: (raw.message as string) || "",
      level: (data.level as string) || "log",
      suite: data.suite as string | undefined,
      phase: data.phase as string | undefined,
    });
    return;
  }

  // Structured results object — drives the summary cards + tabs
  if (msgType === "test_results") {
    store.setTestResults((raw.results as never) || null);
    return;
  }

  // Preview monitor / auto-fix events (Day 8)
  if (
    msgType === "preview_monitor_started" ||
    msgType === "preview_log_error" ||
    msgType === "preview_fix_starting" ||
    msgType === "preview_fix_applied" ||
    msgType === "preview_fix_failed"
  ) {
    const fixesAppend = store.appendPreviewFix;
    if (msgType === "preview_fix_applied") {
      const summary = (raw.fix_summary as string) || (raw.diagnosis as string) || "Applied fix";
      fixesAppend(summary);
    }
    // Add a synthetic system message so the user sees it in the agent feed
    const text =
      msgType === "preview_monitor_started" ? `🔍 ${raw.message || "Monitoring the preview…"}` :
      msgType === "preview_log_error"       ? `⚠️ Error detected (${raw.kind}): ${raw.line}` :
      msgType === "preview_fix_starting"    ? `🛠️ ${raw.agent} is investigating: ${raw.error}` :
      msgType === "preview_fix_applied"     ? `✅ ${raw.agent} applied a fix — ${raw.fix_summary || raw.diagnosis} (files: ${(raw.files_changed as string[] || []).join(", ")})` :
                                              `❌ ${raw.agent || "Agent"} could not fix it: ${raw.error || raw.diagnosis || "no diagnosis"}`;
    store.addMessage({
      id: `${Date.now()}-${++_msgCounter}`,
      type: "info",
      agent_name: (raw.agent as string) || "AgentForge",
      agent_role: ((raw.agent as string) || "system") as AgentRole,
      message: text,
      color: msgType === "preview_fix_applied" ? "green" : msgType === "preview_fix_failed" ? "orange" : "indigo",
      timestamp: new Date().toISOString(),
      data: raw,
    });
    return;
  }

  const msg: AgentMessage = {
    id: `${Date.now()}-${++_msgCounter}`,
    type: msgType as AgentMessage["type"],
    agent_name: (raw.agent_name as string) || "System",
    agent_role: (raw.agent_role as AgentRole) || "system",
    message: (raw.message as string) || "",
    color: (raw.color as string) || "gray",
    timestamp: (raw.timestamp as string) || new Date().toISOString(),
    data: (raw.data as Record<string, unknown>) || {},
  };

  store.addMessage(msg);

  // Update pipeline stage from status messages
  if (raw.agent_role === "system") {
    if (msgType === "stage_change" || msgType === "approval_needed") {
      // Derive stage from message content
      if (msg.message.includes("Starting")) store.setPipelineStage("planning");
      if (msg.message.includes("Analysing") || msg.message.includes("Analyzing")) store.setPipelineStage("planning");
      if (msg.message.includes("approved") || msg.message.includes("Generating")) store.setPipelineStage("building");
      if (msg.message.includes("QA") || msg.message.includes("quality")) store.setPipelineStage("testing");
      if (msg.message.includes("Done") || msg.message.includes("done")) store.setPipelineStage("done");
    }

    if (msgType === "approval_needed") {
      store.setPipelineStage("awaiting_approval");
      store.setAwaitingApproval(true);
      if (raw.data && (raw.data as Record<string, unknown>).plan) {
        store.setPlanData((raw.data as Record<string, unknown>).plan as never);
      }
    }

    if (msgType === "stage_change" && msg.message.toLowerCase().includes("approved")) {
      store.setAwaitingApproval(false);
    }

    if (msgType === "error") {
      store.setPipelineStage("error");
    }

    if (msgType === "stage_change" && msg.message.includes("Done")) {
      store.setPipelineStage("done");
      store.setAwaitingApproval(false);
    }
  }
}
