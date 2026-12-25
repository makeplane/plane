/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { AIWorkerService } from "@plane/services";
import type { TAIJob, TAIWorkerStatus } from "@plane/types";

export const AI_WORKERS_KEY = "INSTANCE_AI_WORKERS";

export const aiWorkerService = new AIWorkerService();

export const STATUS_VARIANT: Record<TAIWorkerStatus, "success" | "warning" | "neutral" | "info"> = {
  online: "success",
  waiting: "info",
  draining: "warning",
  outdated: "warning",
  offline: "warning",
  expired: "neutral",
  disabled: "neutral",
};

/** Follows a test job until it ends; the hub fails a job no server takes within a minute. */
export async function followJob(jobId: string): Promise<TAIJob> {
  const until = Date.now() + 75_000;
  let job = await aiWorkerService.job(jobId);
  while ((job.state === "queued" || job.state === "running") && Date.now() < until) {
    await new Promise((resolve) => setTimeout(resolve, 500));
    job = await aiWorkerService.job(jobId);
  }
  return job;
}
