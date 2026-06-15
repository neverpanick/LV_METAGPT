import {
  Project,
  AgentSkillProfile,
  SkillItem,
  StoredMessage,
  ScreenSummary,
  AppUnderstanding,
  AppSettings,
  TestConnectionResult,
  VerifyToolResult,
  IntegrationSuggestion,
  PreviewInfo,
  BuildArtifactInfo,
  AdbDevice,
} from "@/types";

const BASE = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`${BASE}${path}`, init);
  if (!res.ok) {
    let msg = `Request failed: ${res.status}`;
    try {
      const body = await res.json();
      msg = body.detail || msg;
    } catch {}
    throw new Error(msg);
  }
  return res.json() as Promise<T>;
}

export const api = {
  getProjects: () => request<Project[]>("/projects"),

  getProject: (id: number) => request<Project>(`/projects/${id}`),

  createProject: (formData: FormData) =>
    request<Project>("/projects", { method: "POST", body: formData }),

  approveProject: (id: number) =>
    request<{ ok: boolean }>(`/projects/${id}/approve`, { method: "POST" }),

  reviseProject: (id: number, notes: string) => {
    const fd = new FormData();
    fd.append("notes", notes);
    return request<{ ok: boolean }>(`/projects/${id}/revise`, { method: "POST", body: fd });
  },

  stopProject: (id: number) =>
    request<{ ok: boolean }>(`/projects/${id}/stop`, { method: "POST" }),

  resumeProject: (id: number) =>
    request<{ ok: boolean; resumed: boolean; from_status: string }>(
      `/projects/${id}/resume`,
      { method: "POST" },
    ),

  deleteProject: (id: number) =>
    request<{ ok: boolean }>(`/projects/${id}`, { method: "DELETE" }),

  getMessages: (id: number) =>
    request<StoredMessage[]>(`/projects/${id}/messages`),

  sendMessage: (id: number, agentRole: string, message: string) => {
    const fd = new FormData();
    fd.append("agent_role", agentRole);
    fd.append("message", message);
    return request<{ response: string }>(`/projects/${id}/message`, {
      method: "POST",
      body: fd,
    });
  },

  downloadUrl: (id: number) => `${BASE}/projects/${id}/download`,

  // ── Screen analysis ──────────────────────────────────────────────────────
  listScreens: (id: number) =>
    request<ScreenSummary[]>(`/projects/${id}/screens`),

  analyseOneScreen: (id: number, screenNumber: number) =>
    request<ScreenSummary>(`/projects/${id}/screens/analyse-one`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ screen_number: screenNumber }),
    }),

  confirmScreen: (id: number, n: number) =>
    request<ScreenSummary>(`/projects/${id}/screens/${n}/confirm`, { method: "POST" }),

  renameScreen: (id: number, n: number, name: string) =>
    request<ScreenSummary>(`/projects/${id}/screens/${n}/rename?name=${encodeURIComponent(name)}`, { method: "POST" }),

  correctScreen: (id: number, n: number, correction: string) =>
    request<{ old_summary: Record<string, unknown>; new_summary: Record<string, unknown>; screen: ScreenSummary }>(
      `/projects/${id}/screens/${n}/correct`,
      { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ correction }) }
    ),

  connectScreens: (id: number) =>
    request<{ document: AppUnderstanding; questions: Array<{id: string; question: string}> }>(
      `/projects/${id}/screens/connect`, { method: "POST" }
    ),

  answerQuestions: (id: number, answers: Record<string, string>) =>
    request<{ ok: boolean }>(`/projects/${id}/screens/answer-questions`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ answers }),
    }),

  confirmUnderstanding: (id: number) =>
    request<{ ok: boolean }>(`/projects/${id}/screens/confirm-understanding`, { method: "POST" }),

  getAppUnderstanding: (id: number) =>
    request<{ document: AppUnderstanding; questions: Array<{id: string; question: string}>; answers: Record<string, string>; confirmed: boolean }>(
      `/projects/${id}/app-understanding`
    ),

  generateFlowchart: (id: number) =>
    request<{ mermaid_code: string }>(`/projects/${id}/screens/generate-flowchart`, { method: "POST" }),

  confirmFlowchart: (id: number, mermaid_code: string) =>
    request<{ ok: boolean }>(`/projects/${id}/screens/confirm-flowchart`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ mermaid_code }),
    }),

  getFlowchart: (id: number) =>
    request<{ mermaid_code: string; confirmed: boolean }>(`/projects/${id}/flowchart`),

  // ── Agents ────────────────────────────────────────────────────────────────
  getAgents: () => request<AgentSkillProfile[]>("/agents"),

  getAgent: (name: string) => request<AgentSkillProfile>(`/agents/${name}`),

  updateAgent: (name: string, data: {
    system_prompt?: string;
    skills?: SkillItem[];
    custom_instructions?: string;
    tone?: string;
  }) =>
    request<AgentSkillProfile>(`/agents/${name}`, {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(data),
    }),

  resetAgent: (name: string) =>
    request<AgentSkillProfile>(`/agents/${name}/reset`, { method: "POST" }),

  // ── Settings ─────────────────────────────────────────────────────────────
  getSettings: () => request<AppSettings>("/settings"),

  updateSettings: (patch: Partial<AppSettings>) =>
    request<AppSettings>("/settings", {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(patch),
    }),

  testConnection: (apiKey?: string, model?: string) =>
    request<TestConnectionResult>("/settings/test-connection", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ api_key: apiKey, model }),
    }),

  verifyFlutter: () =>
    request<VerifyToolResult>("/settings/verify-flutter", { method: "POST" }),

  verifyAndroid: () =>
    request<VerifyToolResult>("/settings/verify-android", { method: "POST" }),

  // ── Integrations ─────────────────────────────────────────────────────────
  suggestIntegration: (text: string) =>
    request<IntegrationSuggestion>("/integrations/suggest", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ text }),
    }),

  // ── Preview (Day 8) ──────────────────────────────────────────────────────
  startPreview: (id: number) =>
    request<PreviewInfo>(`/projects/${id}/preview/start`, { method: "POST" }),

  stopPreview: (id: number) =>
    request<{ stopped: boolean }>(`/projects/${id}/preview/stop`, { method: "POST" }),

  restartPreview: (id: number) =>
    request<PreviewInfo>(`/projects/${id}/preview/restart`, { method: "POST" }),

  previewStatus: (id: number) =>
    request<PreviewInfo>(`/projects/${id}/preview/status`),

  takeScreenshot: (id: number) =>
    request<{ ok: boolean; image?: string; error?: string }>(`/projects/${id}/preview/screenshot`, { method: "POST" }),

  // ── Run on local machine (no auto-spawn) ────────────────────────────────
  runLocally: (id: number) =>
    request<{
      workspace: string;
      frontend_dir: string | null;
      backend_dir: string | null;
      python_command: string;
      python_note: string | null;
      backend_port: number | null;
      frontend_port: number | null;
      port_note: string | null;
      steps: Array<{
        id: string;
        title: string;
        cwd: string;
        commands: string[];
        open_url: string | null;
      }>;
    }>(`/projects/${id}/run-locally`),

  openFolder: (id: number) =>
    request<{ ok: boolean; workspace: string }>(`/projects/${id}/open-folder`, { method: "POST" }),

  openTerminal: (id: number, step?: string) => {
    const qs = step ? `?step=${encodeURIComponent(step)}` : "";
    return request<{ ok: boolean; cwd: string }>(`/projects/${id}/open-terminal${qs}`, { method: "POST" });
  },

  // ── Mobile build (Day 10) ──────────────────────────────────────────────────
  buildFlutter: (id: number, buildTypes?: string[]) =>
    request<{ build_id: number; status: string; build_types: string[] }>(`/projects/${id}/build/flutter`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ build_types: buildTypes ?? null }),
    }),

  buildDesktop: (id: number, buildTypes?: string[]) =>
    request<{ build_id: number; status: string; build_types: string[] }>(`/projects/${id}/build/desktop`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ build_types: buildTypes ?? null }),
    }),

  buildResults: (id: number) =>
    request<{ builds: Record<string, BuildArtifactInfo>; running: boolean }>(`/projects/${id}/build/results`),

  buildStatusInfo: (id: number) =>
    request<{ build_status: string; running: boolean; output_path: string }>(`/projects/${id}/build/status`),

  listDevices: (id: number) =>
    request<{ adb_available: boolean; devices: AdbDevice[] }>(`/projects/${id}/build/devices`),

  installOnDevice: (id: number, serial?: string) =>
    request<{ ok: boolean; serial: string; model: string; message: string }>(`/projects/${id}/install-device`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ serial: serial ?? null }),
    }),

  downloadApkDebugUrl: (id: number) => `${BASE}/projects/${id}/download/apk/debug`,
  downloadApkReleaseUrl: (id: number) => `${BASE}/projects/${id}/download/apk/release`,
  downloadAabUrl: (id: number) => `${BASE}/projects/${id}/download/aab`,
  downloadPortableExeUrl: (id: number) => `${BASE}/projects/${id}/download/exe/portable`,
  downloadInstallerExeUrl: (id: number) => `${BASE}/projects/${id}/download/exe/installer`,
  downloadSourceUrl: (id: number) => `${BASE}/projects/${id}/download/source`,
};
