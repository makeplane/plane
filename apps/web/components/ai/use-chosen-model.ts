/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import useSWR from "swr";
import { AIModelService } from "@plane/services";
import type { TAIChatModel } from "@plane/types";
import useLocalStorage from "@/hooks/use-local-storage";

export const aiModelService = new AIModelService();

/**
 * The member's choice among the models open to them, kept per workspace in this browser.
 * An empty choice means automatic; so does a remembered model that is no longer open.
 */
export function useChosenModel(workspaceSlug: string, models?: TAIChatModel[]) {
  const { data } = useSWR(!models && workspaceSlug ? ["AI_MODELS", workspaceSlug] : null, () =>
    aiModelService.mine(workspaceSlug)
  );
  const open = models ?? data ?? [];
  const { storedValue, setValue } = useLocalStorage<string>(`ai_model_${workspaceSlug}`, "");
  const chosen = open.some((model) => model.id === storedValue) ? (storedValue ?? "") : "";
  return { models: open, model: chosen || undefined, setModel: setValue };
}
