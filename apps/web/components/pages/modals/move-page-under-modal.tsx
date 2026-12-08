/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { useMemo, useState } from "react";
import { sortBy } from "lodash-es";
import { observer } from "mobx-react";
import { PagesOutline, SearchOutline } from "@makeplane/propel/icons";
// plane imports
import { Button } from "@makeplane/propel/components/button";
import {
  Dialog,
  DialogActions,
  DialogBody,
  DialogContent,
  DialogHeader,
  DialogHeading,
  DialogMain,
  DialogTitle,
} from "@makeplane/propel/components/dialog";
import { Icon } from "@makeplane/propel/components/icon";
import { Input, InputGroup } from "@makeplane/propel/components/input";
import { setToast } from "@plane/blocks/toast";
import { getPageName } from "@plane/utils";
// hooks
import type { EPageStoreType } from "@/hooks/store";
import { usePageStore } from "@/hooks/store";
// store
import type { TPageInstance } from "@/store/pages/base-page";

type Props = {
  isOpen: boolean;
  onClose: () => void;
  page: TPageInstance;
  storeType: EPageStoreType;
};

export const MovePageUnderModal = observer(function MovePageUnderModal(props: Props) {
  const { isOpen, onClose, page, storeType } = props;
  // states
  const [searchQuery, setSearchQuery] = useState("");
  const [movingTo, setMovingTo] = useState<string | null>(null);
  // store hooks
  const { data, getPageDescendantIds } = usePageStore(storeType);
  // derived values
  const projectId = page.project_ids?.[0];
  const isOpenAndReady = isOpen && !!page.id && !!projectId;
  // The server rejects the same targets (cycles, archived, other projects, hidden pages);
  // leaving them out here just keeps the list to choices that can work.
  const candidates = useMemo(() => {
    if (!isOpenAndReady || !page.id || !projectId) return [];
    const excludedIds = getPageDescendantIds(page.id);
    excludedIds.add(page.id);
    if (page.parent) excludedIds.add(page.parent);
    const query = searchQuery.trim().toLowerCase();
    const matches = Object.values(data).filter(
      (candidate) =>
        !!candidate.id &&
        !excludedIds.has(candidate.id) &&
        !candidate.archived_at &&
        candidate.project_ids?.includes(projectId) &&
        getPageName(candidate.name).toLowerCase().includes(query)
    );
    return sortBy(matches, (candidate) => getPageName(candidate.name).toLowerCase());
  }, [data, getPageDescendantIds, isOpenAndReady, page.id, page.parent, projectId, searchQuery]);

  const handleClose = () => {
    setSearchQuery("");
    setMovingTo(null);
    onClose();
  };

  const handleMove = async (parentId: string) => {
    setMovingTo(parentId);
    try {
      await page.setParent(parentId);
      setToast({ type: "success", title: "Success!", message: "Page moved." });
      handleClose();
    } catch (error) {
      const message = (error as { error?: string } | undefined)?.error;
      setToast({ type: "error", title: "Error!", message: message || "Page could not be moved. Please try again." });
      setMovingTo(null);
    }
  };

  return (
    <Dialog
      open={isOpen}
      onOpenChange={(open) => {
        if (!open) handleClose();
      }}
    >
      <DialogContent size="md">
        <DialogMain>
          <DialogHeader>
            <DialogHeading>
              <DialogTitle>{`Move "${getPageName(page.name)}" under`}</DialogTitle>
            </DialogHeading>
          </DialogHeader>
          <DialogBody tabIndex={0}>
            <InputGroup size="lg">
              <Icon icon={SearchOutline} tint="tertiary" />
              <Input
                size="lg"
                aria-label="Search pages"
                placeholder="Search pages"
                value={searchQuery}
                onChange={(e) => setSearchQuery(e.target.value)}
              />
            </InputGroup>
            <ul className="mt-3 flex max-h-80 flex-col overflow-y-auto" aria-label="Pages">
              {candidates.length === 0 && (
                <li className="px-2 py-3 text-body-xs-regular text-tertiary">No pages to move under</li>
              )}
              {candidates.map((candidate) => (
                <li key={candidate.id}>
                  <button
                    type="button"
                    className="flex w-full items-center gap-2 rounded-md px-2 py-2 text-left text-body-xs-medium hover:bg-layer-transparent-hover disabled:opacity-60"
                    disabled={movingTo !== null}
                    onClick={() => candidate.id && handleMove(candidate.id)}
                  >
                    <Icon icon={PagesOutline} tint="tertiary" />
                    <span className="truncate">{getPageName(candidate.name)}</span>
                  </button>
                </li>
              ))}
            </ul>
          </DialogBody>
        </DialogMain>
        <DialogActions>
          <Button variant="secondary" size="sm" stretch="auto" label="Cancel" onClick={handleClose} />
        </DialogActions>
      </DialogContent>
    </Dialog>
  );
});
