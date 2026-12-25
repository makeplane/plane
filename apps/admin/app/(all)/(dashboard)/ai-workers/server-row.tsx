/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { useState } from "react";
import { Badge } from "@makeplane/propel/components/badge";
import { Button } from "@makeplane/propel/components/button";
import { Input } from "@makeplane/propel/components/input";
import type { TAIWorker } from "@plane/types";

import { useBillingFormat } from "../billing/use-billing-format";
import { getErrorMessage } from "../billing/utils";
import { aiWorkerService, followJob, STATUS_VARIANT } from "./shared";

export function ServerRow({ worker, onChanged }: { worker: TAIWorker; onChanged: () => Promise<unknown> }) {
  const { t, formatNumber, formatDateTime } = useBillingFormat();
  const [busy, setBusy] = useState(false);
  const [deleting, setDeleting] = useState(false);
  const [slots, setSlots] = useState<string | null>(null);
  const [message, setMessage] = useState<string | null>(null);
  const joined = worker.state !== "pending";

  const run = async (action: () => Promise<unknown>) => {
    setBusy(true);
    setMessage(null);
    try {
      await action();
      await onChanged();
    } catch (error) {
      setMessage(getErrorMessage(error, t("ai_workers.save_failed")));
    } finally {
      setBusy(false);
      setDeleting(false);
    }
  };

  const test = async () => {
    setBusy(true);
    setMessage(t("ai_workers.testing"));
    try {
      const job = await followJob((await aiWorkerService.test(worker.id)).id);
      if (job.state === "done" && job.finished_at) {
        const took = new Date(job.finished_at).getTime() - new Date(job.created_at).getTime();
        setMessage(t("ai_workers.test_ok", { ms: formatNumber(took) }));
      } else setMessage(t("ai_workers.test_failed", { reason: job.error || job.state }));
    } catch (error) {
      setMessage(getErrorMessage(error, t("ai_workers.save_failed")));
    } finally {
      setBusy(false);
    }
  };

  const saveSlots = () => {
    const value = Number(slots);
    setSlots(null);
    if (slots !== null && value !== worker.slots) run(() => aiWorkerService.update(worker.id, { slots: value }));
  };

  return (
    <div className="flex flex-col gap-1 py-3">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex min-w-64 flex-1 flex-col gap-1">
          <div className="flex items-center gap-2">
            <span className="text-body-sm-medium text-primary">{worker.name}</span>
            <Badge size="xs" variant={STATUS_VARIANT[worker.status]} label={t(`ai_workers.status.${worker.status}`)} />
            {worker.builtin && <Badge size="xs" variant="neutral" label={t("ai_workers.builtin")} />}
          </div>
          <span className="text-body-xs-regular text-tertiary">
            {t("ai_workers.load", { running: formatNumber(worker.running), slots: formatNumber(worker.slots) })}
            {worker.version && ` · ${t("ai_workers.version", { version: worker.version })}`}
            {worker.last_seen_at &&
              ` · ${t("ai_workers.last_seen", { time: formatDateTime(worker.last_seen_at) ?? "" })}`}
          </span>
        </div>
        <div className="flex items-center gap-2">
          <div className="w-20">
            <Input
              size="md"
              type="number"
              min={1}
              max={64}
              aria-label={t("ai_workers.slots")}
              value={slots ?? String(worker.slots)}
              disabled={busy}
              onChange={(event) => setSlots(event.target.value)}
              onBlur={saveSlots}
              onKeyDown={(event) => event.key === "Enter" && saveSlots()}
            />
          </div>
          {worker.status === "online" && (
            <Button
              variant="ghost"
              stretch="auto"
              size="sm"
              label={t("ai_workers.test")}
              disabled={busy}
              onClick={test}
            />
          )}
          {joined && worker.state !== "disabled" && (
            <Button
              variant="secondary"
              stretch="auto"
              size="sm"
              label={t(worker.state === "draining" ? "ai_workers.resume" : "ai_workers.drain")}
              disabled={busy}
              onClick={() =>
                run(() =>
                  aiWorkerService.update(worker.id, { state: worker.state === "draining" ? "active" : "draining" })
                )
              }
            />
          )}
          {joined && (
            <Button
              variant="secondary"
              stretch="auto"
              size="sm"
              label={t(worker.state === "disabled" ? "ai_workers.enable" : "ai_workers.disable")}
              disabled={busy}
              onClick={() =>
                run(() =>
                  aiWorkerService.update(worker.id, { state: worker.state === "disabled" ? "active" : "disabled" })
                )
              }
            />
          )}
          {(!worker.builtin || worker.status === "offline") && (
            <Button
              variant="danger-outline"
              stretch="auto"
              size="sm"
              label={t(deleting ? "ai_workers.delete_confirm" : "ai_workers.delete")}
              disabled={busy}
              onClick={() => (deleting ? run(() => aiWorkerService.remove(worker.id)) : setDeleting(true))}
            />
          )}
        </div>
      </div>
      {message && <p className="text-body-xs-regular text-secondary">{message}</p>}
    </div>
  );
}
