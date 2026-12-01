/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import type { Page } from "@playwright/test";
import type { ProjectFixture } from "./fixtures";
import { addMemberWithContext, createWorkItems, expect, fetchWorkItem, stateId, test } from "./fixtures";
import type { TWorkItem } from "./helpers/plane";
import { getArchivedWorkItem } from "./helpers/plane";
import { bulkBar, toggleWorkItem, workItem } from "./helpers/ui";
import { projectIssuesUrl } from "./helpers/urls";

/** Opens the project's work items (list layout by default) and selects the given ones. */
async function openAndSelect(page: Page, project: ProjectFixture, items: TWorkItem[]): Promise<void> {
  await page.goto(projectIssuesUrl(project.workspaceSlug, project.projectId));
  for (const item of items) {
    // oxlint-disable-next-line no-await-in-loop
    await toggleWorkItem(page, item.id);
  }
  await expect(bulkBar(page)).toContainText(`${items.length} selected`);
}

test.describe("bulk archive and delete (list layout)", () => {
  test("archives the selected Completed and Cancelled work items after confirmation", async ({ page, project }) => {
    const items = await createWorkItems(project, [
      { name: "Shipped", state_id: stateId(project, "Done") },
      { name: "Dropped", state_id: stateId(project, "Cancelled") },
    ]);
    const kept = (await createWorkItems(project, ["Still open"]))[0];

    await openAndSelect(page, project, items);
    await bulkBar(page).getByRole("button", { name: "Archive", exact: true }).click();
    const dialog = page.getByRole("dialog");
    await expect(dialog).toContainText("Archive 2 work items?");
    await dialog.getByRole("button", { name: "Archive", exact: true }).click();

    await expect(page.getByText("2 work items archived")).toBeVisible();
    await expect(bulkBar(page)).toBeHidden();
    for (const item of items) {
      // oxlint-disable-next-line no-await-in-loop
      await expect(workItem(page, item.id)).toBeHidden();
      // oxlint-disable-next-line no-await-in-loop
      const archived = await getArchivedWorkItem(project.session, project.workspaceSlug, project.projectId, item.id);
      expect(archived.archived_at).toBeTruthy();
    }
    await expect(workItem(page, kept.id)).toBeVisible();
  });

  test("keeps Archive disabled while the selection holds a work item that is not Completed or Cancelled", async ({
    page,
    project,
  }) => {
    const items = await createWorkItems(project, [{ name: "Shipped", state_id: stateId(project, "Done") }, "Open"]);

    await openAndSelect(page, project, items);
    await expect(bulkBar(page).getByRole("button", { name: "Archive", exact: true })).toBeDisabled();

    // unselecting the open work item leaves only archivable ones
    await toggleWorkItem(page, items[1].id);
    await expect(bulkBar(page).getByRole("button", { name: "Archive", exact: true })).toBeEnabled();
  });

  test("deletes the selected work items after confirmation", async ({ page, project }) => {
    const items = await createWorkItems(project, ["Duplicate", "Obsolete"]);

    await openAndSelect(page, project, items);
    await bulkBar(page).getByRole("button", { name: "Delete", exact: true }).click();
    const dialog = page.getByRole("dialog");
    await expect(dialog).toContainText("Delete 2 work items?");
    await expect(dialog).toContainText("cannot be undone");
    await dialog.getByRole("button", { name: "Delete", exact: true }).click();

    await expect(page.getByText("2 work items deleted")).toBeVisible();
    await expect(bulkBar(page)).toBeHidden();
    for (const item of items) {
      // oxlint-disable-next-line no-await-in-loop
      await expect(workItem(page, item.id)).toBeHidden();
      // oxlint-disable-next-line no-await-in-loop
      await expect(fetchWorkItem(project, item)).rejects.toThrow(/404/);
    }
  });

  test("cancelling the confirmation changes nothing", async ({ page, project }) => {
    const items = await createWorkItems(project, ["Keep me"]);

    await openAndSelect(page, project, items);
    await bulkBar(page).getByRole("button", { name: "Delete", exact: true }).click();
    await page.getByRole("dialog").getByRole("button", { name: "Cancel" }).click();

    await expect(page.getByRole("dialog")).toBeHidden();
    await expect(bulkBar(page)).toContainText("1 selected");
    expect((await fetchWorkItem(project, items[0])).name).toBe("Keep me");
  });

  test("a project member can archive but not delete", async ({ browser, project }) => {
    const items = await createWorkItems(project, [{ name: "Shipped", state_id: stateId(project, "Done") }]);
    const { context } = await addMemberWithContext(browser, project);
    const page = await context.newPage();

    await openAndSelect(page, project, items);
    await expect(bulkBar(page).getByRole("button", { name: "Archive", exact: true })).toBeEnabled();
    await expect(bulkBar(page).getByRole("button", { name: "Delete", exact: true })).toHaveCount(0);

    await context.close();
  });
});
