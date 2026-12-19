/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { observer } from "mobx-react";
import Link from "next/link";
import { useParams } from "next/navigation";
import useSWR from "swr";
// plane utils
import { useTranslation } from "@plane/i18n";
import { cn } from "@plane/utils";
// hooks
import { useSticky } from "@/hooks/use-stickies";
// components
import { ContentOverflowWrapper } from "../../core/content-overflow-HOC";
import { StickiesLayout } from "./stickies-list";
import { StickiesTiles } from "./stickies-tiles";

type StickiesTruncatedProps = {
  handleClose?: () => void;
  /** `tiles`: small squares, as on the Home page. `masonry`: the full, editable notes. */
  layout?: "masonry" | "tiles";
};

export const StickiesTruncated = observer(function StickiesTruncated(props: StickiesTruncatedProps) {
  const { handleClose = () => {}, layout = "masonry" } = props;
  // navigation
  const { workspaceSlug } = useParams();
  // store hooks
  const { fetchWorkspaceStickies } = useSticky();
  const { t } = useTranslation();

  useSWR(
    workspaceSlug ? `WORKSPACE_STICKIES_${workspaceSlug}` : null,
    workspaceSlug ? () => fetchWorkspaceStickies(workspaceSlug.toString()) : null,
    { revalidateIfStale: false, revalidateOnFocus: false }
  );

  return (
    <ContentOverflowWrapper
      maxHeight={620}
      containerClassName="pb-2 box-border"
      fallback={null}
      customButton={
        <Link
          href={`/${workspaceSlug}/stickies`}
          className={cn(
            "w-full gap-1 bg-surface-2/20 text-body-xs-medium text-accent-primary transition-opacity duration-300"
          )}
          onClick={handleClose}
        >
          {t("show_all")}
        </Link>
      }
    >
      {layout === "tiles" ? (
        <StickiesTiles workspaceSlug={workspaceSlug?.toString() ?? ""} />
      ) : (
        <StickiesLayout workspaceSlug={workspaceSlug?.toString()} />
      )}
    </ContentOverflowWrapper>
  );
});
