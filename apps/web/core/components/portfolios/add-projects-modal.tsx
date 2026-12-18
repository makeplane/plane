/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { useMemo, useState } from "react";
import { observer } from "mobx-react";
// plane imports
import { Button } from "@plane/propel/button";
import { SearchIcon } from "@plane/propel/icons";
import { Logo } from "@plane/propel/emoji-icon-picker";
import { TOAST_TYPE, setToast } from "@plane/propel/toast";
import { EModalPosition, EModalWidth, ModalCore } from "@plane/ui";
// hooks
import { useProject } from "@/hooks/store/use-project";
import { portfolioService } from "@/services/bih-portfolio.service";
// local imports
import type { TPortfolio } from "./types";
import { mutatePortfolios } from "./use-portfolios";

type Props = { isOpen: boolean; onClose: () => void; workspaceSlug: string; portfolio: TPortfolio };

export const AddProjectsModal = observer(function AddProjectsModal(props: Props) {
  const { isOpen, onClose, workspaceSlug, portfolio } = props;
  const { joinedProjectIds, getProjectById } = useProject();
  const [query, setQuery] = useState("");
  const [selected, setSelected] = useState<string[]>([]);
  const [isSubmitting, setIsSubmitting] = useState(false);

  const candidates = useMemo(() => {
    const q = query.trim().toLowerCase();
    return joinedProjectIds
      .filter((id) => !portfolio.project_ids.includes(id))
      .map((id) => getProjectById(id))
      .filter((p) => !!p && !p.archived_at && (!q || `${p.name} ${p.identifier}`.toLowerCase().includes(q)));
  }, [joinedProjectIds, getProjectById, portfolio.project_ids, query]);

  const handleClose = () => {
    setSelected([]);
    setQuery("");
    onClose();
  };

  const toggle = (id: string) => setSelected((s) => (s.includes(id) ? s.filter((x) => x !== id) : [...s, id]));

  const submit = async () => {
    if (selected.length === 0) return;
    setIsSubmitting(true);
    try {
      await portfolioService.addProjects(workspaceSlug, portfolio.id, selected);
      await mutatePortfolios(workspaceSlug, { portfolioId: portfolio.id });
      setToast({ type: TOAST_TYPE.SUCCESS, title: "Thành công", message: `Đã thêm ${selected.length} dự án` });
      handleClose();
    } catch (err: any) {
      setToast({ type: TOAST_TYPE.ERROR, title: "Lỗi", message: err?.error ?? "Không thể thêm dự án." });
    } finally {
      setIsSubmitting(false);
    }
  };

  return (
    <ModalCore isOpen={isOpen} handleClose={handleClose} position={EModalPosition.TOP} width={EModalWidth.XL}>
      <div className="flex flex-col">
        <div className="space-y-3 p-5">
          <h3 className="text-16 font-medium text-primary">Thêm dự án</h3>
          <div className="flex h-8 items-center gap-2 rounded-md border border-subtle px-2">
            <SearchIcon className="text-secondary" width={14} height={14} strokeWidth={2} />
            <input
              aria-label="Tìm dự án"
              className="w-full bg-transparent text-13 text-secondary placeholder:text-placeholder focus:outline-none"
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              placeholder="Tìm theo tên hoặc mã dự án"
            />
          </div>
          <ul className="vertical-scrollbar scrollbar-sm max-h-80 overflow-y-auto">
            {candidates.length === 0 && (
              <li className="py-4 text-center text-13 text-tertiary">Không có dự án nào để thêm.</li>
            )}
            {candidates.map(
              (p) =>
                p && (
                  <li key={p.id}>
                    <label className="flex cursor-pointer items-center gap-3 rounded-md px-2 py-2 hover:bg-layer-transparent-hover">
                      <input type="checkbox" checked={selected.includes(p.id)} onChange={() => toggle(p.id)} />
                      <Logo logo={p.logo_props} size={16} />
                      <span className="truncate text-13 text-primary">{p.name}</span>
                      <span className="text-11 text-tertiary">{p.identifier}</span>
                    </label>
                  </li>
                )
            )}
          </ul>
        </div>
        <div className="flex items-center justify-end gap-2 border-t-[0.5px] border-subtle px-5 py-4">
          <Button variant="secondary" size="lg" onClick={handleClose}>
            Huỷ
          </Button>
          <Button variant="primary" size="lg" onClick={submit} loading={isSubmitting} disabled={selected.length === 0}>
            Thêm ({selected.length})
          </Button>
        </div>
      </div>
    </ModalCore>
  );
});
