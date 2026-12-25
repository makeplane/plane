/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

export type TAIWorkerState = "pending" | "active" | "draining" | "disabled";

export type TAIWorkerStatus = "waiting" | "expired" | "online" | "offline" | "draining" | "disabled" | "outdated";

export type TAIWorker = {
  id: string;
  name: string;
  state: TAIWorkerState;
  status: TAIWorkerStatus;
  slots: number;
  running: number;
  version: string;
  builtin: boolean;
  last_seen_at: string | null;
  created_at: string;
};

export type TAIWorkerList = {
  workers: TAIWorker[];
  queue: { queued: number; running: number };
};

export type TAIWorkerAdded = { worker: TAIWorker; token: string; command: string };

export type TAIJob = {
  id: string;
  kind: string;
  state: "queued" | "running" | "done" | "failed";
  output: Record<string, unknown> | null;
  error: string;
  created_at: string;
  started_at: string | null;
  finished_at: string | null;
};

export type TAIModelCapabilities = {
  context_length: number;
  supports_tools: boolean;
  supports_vision: boolean;
  supports_video: boolean;
  supports_documents: boolean;
};

/** A model as a member sees it: a name and what it can do. */
export type TAIChatModel = TAIModelCapabilities & { id: string; label: string };

/** Whether the assistant asks before each change, changes at once, or only plans. */
export type TAIAssistantMode = "ask" | "auto" | "plan";

export type TAIChatUsage = {
  tokens_in: number;
  tokens_out: number;
  context_tokens: number;
  context_limit: number;
  answered_by: string;
  compactions: number;
};

export type TAIModelAccess = {
  models: (TAIChatModel & { allowed: boolean })[];
  members: { id: string; name: string; email: string; blocked: string[] }[];
};

export type TAIModel = {
  id: string;
  provider: string;
  model_id: string;
  label: string;
  supports_vision: boolean;
  supports_video: boolean;
  supports_documents: boolean;
  context_length: number;
  max_output: number;
  supports_tools: boolean;
  enabled: boolean;
  default_rank: number | null;
  small_rank: number | null;
};

export type TAIProvider = {
  id: string;
  name: string;
  base_url: string;
  has_key: boolean;
  enabled: boolean;
  allow_internal: boolean;
  max_concurrency: number;
  requests_per_minute: number;
  models: TAIModel[];
};

/** `api_key` is only ever sent, never received. */
export type TAIProviderPayload = Partial<Omit<TAIProvider, "id" | "has_key" | "models">> & {
  api_key?: string;
  /** Only when the service is first added: it and its models are written together. */
  models?: TAIModelPayload[];
};

export type TAIModelPayload = Partial<Omit<TAIModel, "id" | "provider">>;

export type TAIModelTest = { ok: boolean; error?: string; reply?: string; ms?: number };

export type TAIQuotaWindow = "5h" | "daily" | "weekly";

export type TAIWindowUsage = {
  limit: number | null;
  used: number;
  remaining: number | null;
  resets_at: string | null;
};

export type TAIUsage = Record<TAIQuotaWindow, TAIWindowUsage>;

export type TAITokens = Record<TAIQuotaWindow, number>;

/** A null figure means none was set. */
export type TAICap = Record<`tokens_${TAIQuotaWindow}`, number | null>;

export type TAIWorkspaceUsage = {
  can_manage: boolean;
  me: TAIUsage;
  blocked: Partial<Record<TAIQuotaWindow, string | null>>;
  workspace?: TAIUsage;
  default_cap?: TAICap;
  packs?: TAIPurchase[];
  shop?: { balance_toman: number; packs: TAIPackOffer[] };
  members?: { id: string; name: string; cap: TAICap; used: TAITokens }[];
};

export type TAIQuotaSettings = Record<`capacity_${TAIQuotaWindow}`, number | null> &
  Record<`default_${TAIQuotaWindow}`, number> & {
    timezone: string;
    week_start: number;
    plan_policy: TAISalesPolicy;
    pack_policy: TAISalesPolicy;
    congestion_policy: TAICongestionPolicy;
    sales_factor: number;
    usage_days: number;
    usage_percent: number;
    alert_percent: number;
    workspace_concurrency: number;
  };

export type TAIQuotaOverview = {
  settings: TAIQuotaSettings;
  usage: TAIUsage;
  models: { model_id: string; used: TAITokens }[];
  unsettled: number;
  sold: TAITokens;
  peak: { daily: number; weekly: number };
  alerts: TAIQuotaWindow[];
  workspaces: { id: string; name: string; slug: string; own: TAICap; limits: TAITokens; used: TAITokens }[];
};

export type TAISalesPolicy = "strict" | "factor" | "usage" | "open" | "stopped";
export type TAICongestionPolicy = "fair" | "priority" | "reject";

export type TAIPackTerms = {
  name: string;
  tokens: number;
  price_toman: number;
  valid_days: number | null;
  starts: "purchase" | "first_use";
  consume: "after_plan" | "before_plan" | "buyer";
  windows: "free" | "only_5h";
  member_cap_applies: boolean;
  monthly_limit: number | null;
};

export type TAIPackOffer = TAIPackTerms & { id: string };

export type TAIPack = TAIPackOffer & {
  plans: string[];
  sort_order: number;
  is_active: boolean;
  sold_count: number;
};

export type TAIPackCatalog = { packs: TAIPack[]; plans: { code: string; name: string }[] };

export type TAIPurchase = {
  id: string;
  name: string;
  tokens: number;
  remaining: number;
  price_toman: number;
  before_plan: boolean;
  buyer_chooses: boolean;
  expires_at: string | null;
  valid_days: number | null;
  bought_at: string;
};

export type TAIConversationState = "idle" | "running" | "awaiting" | "failed";

export type TAIConversationSummary = {
  id: string;
  title: string;
  state: TAIConversationState;
  updated_at: string;
};

export type TAIAssistantMessage = {
  id: number;
  role: "user" | "assistant";
  content: string;
  tools: string[];
  /** web pages a search found for this answer */
  sources: { title: string; url: string }[];
};

export type TAIActionChange = { field: string; from?: string | null; to?: string | null };

export type TAIAction = {
  id: string;
  message_id: number;
  tool: string;
  preview: { target: string; changes: TAIActionChange[] };
  state: "pending" | "executing" | "done" | "failed" | "rejected" | "expired";
  result: { error?: string; key?: string } | null;
  expires_at: string;
};

export type TAIPlanStep = { text: string; status: "pending" | "in_progress" | "done" };

export type TAIConversation = TAIConversationSummary & {
  error: string;
  retry_at: string | null;
  model: string | null;
  mode: TAIAssistantMode;
  usage: TAIChatUsage;
  /** the skills chosen for this chat */
  skills: string[];
  memories: { number: number; note: string }[];
  /** the checklist the assistant ticks as it works */
  plan: TAIPlanStep[];
  messages: TAIAssistantMessage[];
  actions: TAIAction[];
};

export type TAIAssistantStatus = {
  enabled: boolean;
  configured: boolean;
  conversations: TAIConversationSummary[];
  project_keys?: string[];
  models?: TAIChatModel[];
  modes?: TAIAssistantMode[];
  skills?: TAIChatSkill[];
  web_search?: boolean;
};

export type TAISkillScope = "system" | "instance" | "workspace" | "user";

export type TAIChatSkill = {
  id: string;
  name: string;
  description: string;
  scope: TAISkillScope;
  /** set by the workspace: the chat carries it whether chosen or not */
  forced: boolean;
};

export type TAISkill = TAIChatSkill & {
  enabled: boolean;
  everyone: boolean;
  body?: string;
  editable?: boolean;
  members?: string[];
};

export type TAISkillDraft = {
  name: string;
  description: string;
  body: string;
  enabled: boolean;
  forced?: boolean;
  everyone?: boolean;
  members?: string[];
};

export type TAIWorkspaceSkills = {
  can_manage: boolean;
  skills: TAISkill[];
  members?: { id: string; name: string }[];
};

export type TAIInstructions = {
  workspace: string;
  max_length: number;
  projects: { id: string; name: string; identifier: string; text: string }[];
};

export type TAIScreenContext = { project_id?: string; work_item?: string };
