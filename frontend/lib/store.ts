"use client";
import { create } from "zustand";
import {
  AdbDevice,
  AgentMessage,
  AgentRole,
  AgentSkillProfile,
  AppSettings,
  BuildArtifactInfo,
  KeystoreInfo,
  PipelineStage,
  PlanData,
  PreviewInfo,
  Project,
  TestOutputLine,
  TestResults,
} from "@/types";

interface Store {
  // agents
  agentProfiles: AgentSkillProfile[];
  setAgentProfiles: (profiles: AgentSkillProfile[]) => void;
  updateAgentProfile: (updated: AgentSkillProfile) => void;

  // project
  currentProject: Project | null;
  projects: Project[];

  // pipeline
  pipelineStage: PipelineStage;
  messages: AgentMessage[];

  // approval
  planData: PlanData | null;
  awaitingApproval: boolean;

  // chat
  activeAgentChat: AgentRole | null;

  // ws
  wsConnected: boolean;

  // streaming token buffers (agent_role -> accumulated text)
  streamingTokens: Record<string, string>;

  // settings
  settings: AppSettings | null;
  setSettings: (s: AppSettings | null) => void;

  // preview (Day 8)
  preview: PreviewInfo | null;
  setPreview: (p: PreviewInfo | null) => void;
  previewScreenshot: string | null;
  setPreviewScreenshot: (img: string | null) => void;
  previewFixes: Array<{ description: string; at: string }>;
  appendPreviewFix: (description: string) => void;

  // requirement analysis (Day 8)
  requirementAnalysis: Record<string, unknown> | null;
  setRequirementAnalysis: (a: Record<string, unknown> | null) => void;

  // mobile build (Day 10)
  buildArtifacts: Record<string, BuildArtifactInfo>;
  setBuildArtifacts: (a: Record<string, BuildArtifactInfo>) => void;
  updateBuildArtifact: (buildType: string, patch: Partial<BuildArtifactInfo>) => void;
  clearBuildArtifacts: () => void;
  keystore: KeystoreInfo | null;
  setKeystore: (k: KeystoreInfo | null) => void;
  adbDevices: AdbDevice[];
  setAdbDevices: (d: AdbDevice[]) => void;

  // real test execution
  testResults: TestResults | null;
  setTestResults: (r: TestResults | null) => void;
  testOutput: TestOutputLine[];
  appendTestOutput: (line: TestOutputLine) => void;
  clearTestOutput: () => void;

  // actions
  setCurrentProject: (p: Project | null) => void;
  updateCurrentProject: (partial: Partial<Project>) => void;
  setProjects: (ps: Project[]) => void;
  addMessage: (m: AgentMessage) => void;
  clearMessages: () => void;
  setPipelineStage: (s: PipelineStage) => void;
  setPlanData: (d: PlanData | null) => void;
  setAwaitingApproval: (v: boolean) => void;
  setActiveAgentChat: (role: AgentRole | null) => void;
  setWsConnected: (v: boolean) => void;
  appendToken: (role: string, token: string) => void;
  clearStreamingToken: (role: string) => void;
}

export const useStore = create<Store>((set) => ({
  agentProfiles: [],
  setAgentProfiles: (profiles) => set({ agentProfiles: profiles }),
  updateAgentProfile: (updated) =>
    set((s) => ({
      agentProfiles: s.agentProfiles.map((p) =>
        p.agent_name === updated.agent_name ? updated : p
      ),
    })),

  currentProject: null,
  projects: [],
  pipelineStage: "idle",
  messages: [],
  planData: null,
  awaitingApproval: false,
  activeAgentChat: null,
  wsConnected: false,

  streamingTokens: {},

  settings: null,
  setSettings: (s) => set({ settings: s }),

  preview: null,
  setPreview: (p) => set({ preview: p }),
  previewScreenshot: null,
  setPreviewScreenshot: (img) => set({ previewScreenshot: img }),
  previewFixes: [],
  appendPreviewFix: (description) =>
    set((s) => ({ previewFixes: [...s.previewFixes, { description, at: new Date().toISOString() }] })),

  requirementAnalysis: null,
  setRequirementAnalysis: (a) => set({ requirementAnalysis: a }),

  buildArtifacts: {},
  setBuildArtifacts: (a) => set({ buildArtifacts: a }),
  updateBuildArtifact: (buildType, patch) =>
    set((s) => ({
      buildArtifacts: {
        ...s.buildArtifacts,
        [buildType]: { ...(s.buildArtifacts[buildType] || { build_type: buildType, status: "pending" }), ...patch },
      },
    })),
  clearBuildArtifacts: () => set({ buildArtifacts: {} }),
  keystore: null,
  setKeystore: (k) => set({ keystore: k }),
  adbDevices: [],
  setAdbDevices: (d) => set({ adbDevices: d }),

  testResults: null,
  setTestResults: (r) => set({ testResults: r }),
  testOutput: [],
  appendTestOutput: (line) =>
    set((s) => ({ testOutput: [...s.testOutput.slice(-499), line] })),
  clearTestOutput: () => set({ testOutput: [] }),

  appendToken: (role, token) =>
    set((s) => ({
      streamingTokens: {
        ...s.streamingTokens,
        [role]: (s.streamingTokens[role] || "") + token,
      },
    })),
  clearStreamingToken: (role) =>
    set((s) => {
      const next = { ...s.streamingTokens };
      delete next[role];
      return { streamingTokens: next };
    }),

  setCurrentProject: (p) => set({ currentProject: p }),
  updateCurrentProject: (partial) =>
    set((s) => ({
      currentProject: s.currentProject ? { ...s.currentProject, ...partial } : null,
    })),
  setProjects: (ps) => set({ projects: ps }),
  addMessage: (m) =>
    set((s) =>
      // Idempotent by id — React StrictMode (dev) mounts effects twice, which would
      // otherwise load the persisted history twice and create duplicate React keys.
      s.messages.some((x) => x.id === m.id) ? {} : { messages: [...s.messages, m] }
    ),
  clearMessages: () => set({ messages: [] }),
  setPipelineStage: (stage) => set({ pipelineStage: stage }),
  setPlanData: (d) => set({ planData: d }),
  setAwaitingApproval: (v) => set({ awaitingApproval: v }),
  setActiveAgentChat: (role) => set({ activeAgentChat: role }),
  setWsConnected: (v) => set({ wsConnected: v }),
}));
