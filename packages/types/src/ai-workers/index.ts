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
