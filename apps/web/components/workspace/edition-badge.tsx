/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { observer } from "mobx-react";
// ui
import { useTranslation } from "@plane/i18n";
import Link from "next/link";
import { useParams } from "next/navigation";
import { Tooltip } from "@makeplane/propel/components/tooltip";
// hooks
import { usePlatformOS } from "@/hooks/use-platform-os";
import packageJson from "package.json";
// local components
import { Button } from "@makeplane/propel/components/button";

export const WorkspaceEditionBadge = observer(function WorkspaceEditionBadge() {
  const { workspaceSlug } = useParams();
  // translation
  const { t } = useTranslation();
  // platform
  const { isMobile } = usePlatformOS();

  return (
    <>
      <Tooltip label={`Version: v${packageJson.version}`} disabled={isMobile}>
        <Button
          variant="tertiary"
          size="md"
          stretch="auto"
          label={t("upgrade")}
          nativeButton={false}
          render={<Link href={`/${workspaceSlug}/settings/billing`} />}
          aria-label={t("aria_labels.projects_sidebar.edition_badge")}
        />
      </Tooltip>
    </>
  );
});
