/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { useEffect, useState } from "react";
import { observer } from "mobx-react";
import { useParams } from "next/navigation";
// plane imports
import { Button } from "@plane/propel/button";
import { TOAST_TYPE, setToast } from "@plane/propel/toast";
import { CustomSelect, EModalPosition, EModalWidth, Input, ModalCore, TextArea } from "@plane/ui";
import { renderFormattedPayloadDate } from "@plane/utils";
// components
import { DateDropdown } from "@/components/dropdowns/date";
import { MemberDropdown } from "@/components/dropdowns/member/dropdown";
// hooks
import { useAppRouter } from "@/hooks/use-app-router";
import { portfolioService } from "@/services/bih-portfolio.service";
// local imports
import { PortfolioStateBadge } from "./badges";
import { PORTFOLIO_STATE_OPTIONS } from "./constants";
import type { TPortfolio, TPortfolioState } from "./types";
import { mutatePortfolios } from "./use-portfolios";

type Props = {
  isOpen: boolean;
  onClose: () => void;
  /** when set the modal edits this portfolio, otherwise it creates one */
  data?: TPortfolio;
};

export const PortfolioFormModal = observer(function PortfolioFormModal({ isOpen, onClose, data }: Props) {
  const { workspaceSlug } = useParams();
  const router = useAppRouter();
  const slug = workspaceSlug?.toString() ?? "";
  const [name, setName] = useState("");
  const [description, setDescription] = useState("");
  const [state, setState] = useState<TPortfolioState>("draft");
  const [leadId, setLeadId] = useState<string | null>(null);
  const [startDate, setStartDate] = useState<string | null>(null);
  const [targetDate, setTargetDate] = useState<string | null>(null);
  const [isSubmitting, setIsSubmitting] = useState(false);

  // reset the form each time the modal opens
  useEffect(() => {
    if (!isOpen) return;
    setName(data?.name ?? "");
    setDescription(data?.description ?? "");
    setState(data?.state ?? "draft");
    setLeadId(data?.lead?.id ?? null);
    setStartDate(data?.start_date ?? null);
    setTargetDate(data?.target_date ?? null);
  }, [isOpen, data]);

  const trimmed = name.trim();
  const nameError = !trimmed ? "Vui lòng nhập tên" : trimmed.length > 255 ? "Tên tối đa 255 ký tự" : "";
  const dateError = startDate && targetDate && startDate > targetDate ? "Ngày bắt đầu phải trước hạn hoàn thành" : "";

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (nameError || dateError || !slug) return;
    setIsSubmitting(true);
    const payload = {
      name: trimmed,
      description,
      state,
      lead_id: leadId,
      start_date: startDate,
      target_date: targetDate,
    };
    try {
      if (data) {
        await portfolioService.update(slug, data.id, payload);
        await mutatePortfolios(slug, { portfolioId: data.id });
        setToast({ type: TOAST_TYPE.SUCCESS, title: "Thành công", message: "Đã cập nhật danh mục." });
        onClose();
      } else {
        const created = await portfolioService.create(slug, payload);
        await mutatePortfolios(slug, { portfolioId: created.id });
        setToast({ type: TOAST_TYPE.SUCCESS, title: "Thành công", message: "Đã tạo danh mục." });
        onClose();
        router.push(`/${slug}/portfolios/${created.id}`);
      }
    } catch (err: any) {
      setToast({
        type: TOAST_TYPE.ERROR,
        title: "Lỗi",
        message: err?.error ?? "Không thể lưu danh mục. Vui lòng thử lại.",
      });
    } finally {
      setIsSubmitting(false);
    }
  };

  const labelClass = "mb-1 block text-11 font-medium text-secondary";

  return (
    <ModalCore isOpen={isOpen} handleClose={onClose} position={EModalPosition.TOP} width={EModalWidth.XXL}>
      <form onSubmit={handleSubmit} className="flex flex-col">
        <div className="space-y-4 p-5">
          <h3 className="text-16 font-medium text-primary">{data ? "Sửa danh mục" : "Tạo danh mục"}</h3>
          <div>
            <label htmlFor="portfolio-name" className={labelClass}>
              Tên <span className="text-danger-primary">*</span>
            </label>
            <Input
              id="portfolio-name"
              value={name}
              onChange={(e) => setName(e.target.value)}
              maxLength={255}
              placeholder="Tên danh mục"
              className="w-full text-14"
              hasError={!!nameError && name.length > 0}
              autoFocus
            />
            {name.length > 0 && nameError && <p className="mt-1 text-11 text-danger-primary">{nameError}</p>}
          </div>
          <div>
            <label htmlFor="portfolio-description" className={labelClass}>
              Mô tả
            </label>
            <TextArea
              id="portfolio-description"
              value={description}
              onChange={(e) => setDescription(e.target.value)}
              placeholder="Mô tả"
              className="min-h-24 w-full resize-none text-14"
            />
          </div>
          <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
            <div>
              <span className={labelClass}>Trạng thái</span>
              <CustomSelect
                value={state}
                onChange={(v: TPortfolioState) => setState(v)}
                label={<PortfolioStateBadge state={state} />}
                buttonClassName="w-full"
                input
              >
                {PORTFOLIO_STATE_OPTIONS.map((o) => (
                  <CustomSelect.Option key={o.value} value={o.value}>
                    <PortfolioStateBadge state={o.value} />
                  </CustomSelect.Option>
                ))}
              </CustomSelect>
            </div>
            <div>
              <span className={labelClass}>Người phụ trách</span>
              <div className="h-8">
                <MemberDropdown
                  value={leadId}
                  onChange={(v: string | null) => setLeadId(v)}
                  multiple={false}
                  buttonVariant="border-with-text"
                  placeholder="Chọn người phụ trách"
                />
              </div>
            </div>
            <div>
              <span className={labelClass}>Ngày bắt đầu</span>
              <div className="h-8">
                <DateDropdown
                  value={startDate}
                  onChange={(d) => setStartDate(d ? (renderFormattedPayloadDate(d) ?? null) : null)}
                  buttonVariant="border-with-text"
                  placeholder="Ngày bắt đầu"
                />
              </div>
            </div>
            <div>
              <span className={labelClass}>Hạn hoàn thành</span>
              <div className="h-8">
                <DateDropdown
                  value={targetDate}
                  onChange={(d) => setTargetDate(d ? (renderFormattedPayloadDate(d) ?? null) : null)}
                  buttonVariant="border-with-text"
                  placeholder="Hạn hoàn thành"
                />
              </div>
            </div>
          </div>
          {dateError && (
            <p role="alert" className="text-11 text-danger-primary">
              {dateError}
            </p>
          )}
        </div>
        <div className="flex items-center justify-end gap-2 border-t-[0.5px] border-subtle px-5 py-4">
          <Button variant="secondary" size="lg" type="button" onClick={onClose}>
            Huỷ
          </Button>
          <Button
            variant="primary"
            size="lg"
            type="submit"
            loading={isSubmitting}
            disabled={!!nameError || !!dateError}
          >
            {data ? "Lưu" : "Tạo danh mục"}
          </Button>
        </div>
      </form>
    </ModalCore>
  );
});
