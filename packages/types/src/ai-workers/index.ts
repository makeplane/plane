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

export type TAIModel = {
  id: string;
  provider: string;
  model_id: string;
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
export type TAIProviderPayload = Partial<Omit<TAIProvider, "id" | "has_key" | "models">> & { api_key?: string };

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
  members?: { id: string; name: string; cap: TAICap; used: TAITokens }[];
};

export type TAIQuotaSettings = Record<`capacity_${TAIQuotaWindow}`, number | null> &
  Record<`default_${TAIQuotaWindow}`, number> & { timezone: string; week_start: number };

export type TAIQuotaOverview = {
  settings: TAIQuotaSettings;
  usage: TAIUsage;
  models: { model_id: string; used: TAITokens }[];
  unsettled: number;
  workspaces: { id: string; name: string; slug: string; own: TAICap; limits: TAITokens; used: TAITokens }[];
};
