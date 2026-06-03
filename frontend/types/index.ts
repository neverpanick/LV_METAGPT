export interface SkillItem {
  name: string;
  expertise: "beginner" | "intermediate" | "expert";
}

export interface AgentSkillProfile {
  agent_name: string;
  display_name: string;
  color: string;
  system_prompt: string;
  skills: SkillItem[];
  custom_instructions: string;
  tone: "professional" | "friendly" | "technical" | "creative";
  is_default: boolean;
  updated_at: string | null;
}

export type PipelineStage =
  | "idle"
  | "pending"
  | "screen_analysis"
  | "app_understanding"
  | "flowchart_review"
  | "planning"
  | "awaiting_approval"
  | "building"
  | "testing"
  | "documenting"
  | "previewing"
  | "done"
  | "stopped"
  | "error";

export interface DocIndexEntry {
  name: string;
  path: string;
  size: number;
}

export interface AdbDevice {
  serial: string;
  model: string;
  state: string;
}

export interface PreviewInfo {
  preview_type: string;
  preview_url: string | null;
  local_url?: string | null;
  lan_url?: string | null;
  qr_code: string | null;
  port: number | null;
  status: "starting" | "ready" | "failed" | "stopped";
  message: string;
  instructions: string[];
  devices?: AdbDevice[];
  uptime_secs?: number;
  running?: boolean;
}

export type BuildType = "debug_apk" | "release_apk" | "aab" | "web";

export interface BuildArtifactInfo {
  build_type: BuildType | string;
  status: "pending" | "building" | "success" | "failed" | string;
  file_size?: string;
  file_size_bytes?: number;
  error?: string;
  duration_secs?: number;
  available?: boolean;
  percent?: number;
}

export interface KeystoreInfo {
  app_id: string;
  app_name: string;
  keystore_path: string;
  alias: string;
  created: boolean;
}

export type AgentRole =
  | "CEO"
  | "CTO"
  | "ProductManager"
  | "FrontendDeveloper"
  | "BackendDeveloper"
  | "QATester"
  | "SeniorQA"
  | "DocumentationAgent"
  | "system";

export type MessageType =
  | "message"
  | "thinking"
  | "token"
  | "token_end"
  | "producing"
  | "user"
  | "stage_change"
  | "approval_needed"
  | "info"
  | "error"
  | "system";

export interface AgentMessage {
  id: string;
  type: MessageType;
  agent_name: string;
  agent_role: AgentRole | string;
  message: string;
  color: string;
  timestamp: string;
  data?: Record<string, unknown>;
}

export interface CodeFile {
  path: string;
  content: string;
  language: string;
}

export interface Feature {
  name: string;
  description: string;
  priority: "High" | "Medium" | "Low";
  user_story?: string;
}

export interface CEOOutput {
  business_scope: string;
  goals: string[];
  target_users: string;
  constraints: string[];
  complexity: string;
  success_metrics: string[];
  summary: string;
  message: string;
}

export interface CTOOutput {
  frontend_tech: string;
  backend_tech: string;
  database: string;
  architecture: string;
  auth_approach: string;
  key_libraries: string[];
  deployment_target: string;
  api_design: string;
  folder_structure: string;
  summary: string;
  message: string;
}

export interface ScreenBreakdown {
  screen_name: string;
  purpose: string;
  key_components: string[];
  route: string;
}

export interface DataModel {
  model_name: string;
  fields: string[];
  relationships: string[];
}

export interface ApiEndpoint {
  method: string;
  path: string;
  description: string;
}

export interface PMOutput {
  features: Feature[];
  user_stories: string[];
  acceptance_criteria: string[];
  screen_breakdown: ScreenBreakdown[];
  data_models: DataModel[];
  api_endpoints: ApiEndpoint[];
  out_of_scope: string[];
  summary: string;
  message: string;
}

export interface PlanData {
  ceo?: CEOOutput;
  cto?: CTOOutput;
  pm?: PMOutput;
  screens_context?: string;
}

export interface QATestCase {
  id: string;
  category: string;
  name: string;
  steps: string[];
  expected_result: string;
  status: "Pass" | "Fail" | "Warning" | "Untestable";
}

export interface QAIssue {
  severity: "Critical" | "High" | "Medium" | "Low";
  file: string;
  description: string;
  recommendation: string;
}

export interface QAOutput {
  test_cases: QATestCase[];
  issues_found: QAIssue[];
  coverage_score: number;
  files: CodeFile[];
  summary: string;
  message: string;
}

export interface SeniorQAOutput {
  overall_score: number;
  production_ready: boolean;
  strengths: string[];
  critical_gaps: string[];
  recommendations: string[];
  approval_verdict: string;
  verdict_rationale: string;
  next_steps: string[];
  summary: string;
  message: string;
}

export interface TestFailure {
  test_name: string;
  node_id?: string;
  file: string;
  line?: number | null;
  error: string;
}

export interface TestSuiteResult {
  total: number;
  passed: number;
  failed: number;
  skipped: number;
  failures: TestFailure[];
  duration?: number;
  skipped_reason?: string;
}

export interface BuildValidation {
  success: boolean;
  ran: boolean;
  warnings: string[];
  error: string;
}

export interface TestResults {
  install?: Record<string, unknown>;
  backend_tests: TestSuiteResult;
  frontend_tests: TestSuiteResult;
  integration_tests: TestSuiteResult;
  platform_tests: TestSuiteResult;
  build_validation: BuildValidation;
  overall: { total: number; passed: number; failed: number; pass_rate: string };
}

export interface TestOutputLine {
  message: string;
  level: string;
  suite?: string;
  phase?: string;
}

export interface CodeData {
  files: CodeFile[];
  frontend?: { files: CodeFile[]; summary: string };
  backend?: { files: CodeFile[]; summary: string };
  qa?: QAOutput;
  senior_qa?: SeniorQAOutput;
  test_results?: TestResults;
  build_results?: { output_path?: string; builds?: Record<string, BuildArtifactInfo> };
  keystore?: KeystoreInfo | null;
}

export interface ScreenSummaryPoint {
  screen_type: string;
  main_purpose: string;
  ui_components: string[];
  navigation_elements: string[];
  user_actions: string[];
  data_displayed: string[];
  data_collected: string[];
  connections: string[];
  visual_style: string[];
  special_features: string[];
  screen_name?: string;
  screen_number?: number;
}

export interface ScreenSummary {
  id: number;
  project_id: number;
  screen_number: number;
  screen_name: string;
  image_path: string;
  summary: ScreenSummaryPoint;
  confirmed: boolean;
  correction: string;
  updated_at: string | null;
}

export interface AppUnderstandingQuestion {
  id: string;
  question: string;
}

export interface AppUnderstandingChecklist {
  item: string;
  done: boolean;
}

export interface AppUnderstanding {
  app_overview?: { description: string; target_users: string; problem_solved: string };
  user_journey?: Array<{ step: number; screen: string; action: string; result: string }>;
  screen_inventory?: Array<{ number: number; name: string; purpose: string; entry_from: string; exits_to: string[] }>;
  component_inventory?: { shared: string[]; screen_specific: Record<string, string[]>; total_estimate: number };
  data_inventory?: { user_data: string[]; app_data: string[]; relationships: string[] };
  api_inventory?: Array<{ category: string; endpoints: string[] }>;
  navigation_map?: Array<{ from: string; to: string; via: string }>;
  potential_challenges?: string[];
  questions?: AppUnderstandingQuestion[];
  checklist?: AppUnderstandingChecklist[];
}

export interface StoredMessage {
  id: number;
  project_id: number;
  agent_role: string;
  agent_name: string;
  message: string;
  type: MessageType;
  color: string;
  data?: Record<string, unknown>;
  timestamp: string | null;
}

export type Platform = "web" | "mobile" | "desktop" | "mobile_web" | "desktop_web" | "all";

export type TechStack =
  | "auto"
  | "nextjs_react"
  | "vuejs_nuxt"
  | "angular"
  | "react_django"
  | "html_php"
  | "html_css_js"
  | "flutter_fastapi"
  | "react_native_node"
  | "electron_react"
  | "tauri_react"
  | "python_tkinter"
  | "python_pyqt"
  | "api_fastapi"
  | "api_node_express"
  | "api_django_rest"
  | "full_custom";

export interface SubOptions {
  mobile_debug_apk?: boolean;
  mobile_release_apk?: boolean;
  mobile_aab?: boolean;
  desktop_exe_installer?: boolean;
  desktop_portable_exe?: boolean;
  web_tech?: TechStack;
}

export interface Project {
  id: number;
  name: string;
  requirement: string;
  status: PipelineStage;
  created_at: string;
  completed_at?: string | null;
  plan_data?: PlanData | null;
  code_data?: CodeData | null;
  screen_paths?: string[];
  platform: Platform;
  tech_stack: TechStack;
  sub_options: SubOptions;
  app_id: string;
  version_name: string;
  version_code: number;
  backend_language: string;
  frontend_language: string;
  file_count: number;
  tests_passed: number;
  tests_total: number;
}

export interface AppSettings {
  anthropic_api_key: string;
  default_model: string;
  max_tokens_per_agent: number;
  default_platform: Platform;
  default_backend: string;
  default_frontend: string;
  flutter_sdk_path: string;
  android_sdk_path: string;
  default_app_id_prefix: string;
  theme: "light" | "dark" | "system";
  conversation_speed: "fast" | "natural" | "slow";
  auto_approve_brainstorm: boolean;
  max_bug_fix_iterations: number;
  notification_sound: boolean;
  save_conversation_history: boolean;
  auto_save_interval_secs: number;
  updated_at: string | null;
}

export interface TestConnectionResult {
  ok: boolean;
  model: string;
  id?: string;
  stop_reason?: string;
  error?: string;
}

export interface VerifyToolResult {
  ok: boolean;
  path?: string;
  exit_code?: number;
  stdout?: string;
  stderr?: string;
  error?: string;
}

export interface IntegrationSuggestion {
  id: number;
  text: string;
  created_at: string | null;
}
