import { observer } from "mobx-react";
// ui
import { useTranslation } from "@plane/i18n";
import { Tooltip } from "@makeplane/propel/components/tooltip";
// hooks
import { usePlatformOS } from "@/hooks/use-platform-os";
import packageJson from "package.json";

export const WorkspaceEditionBadge = observer(function WorkspaceEditionBadge() {
  // translation
  const { t } = useTranslation();
  // platform
  const { isMobile } = usePlatformOS();

  return (
    <Tooltip label={`Version: v${packageJson.version}`} disabled={isMobile}>
      <span
        aria-label={t("aria_labels.projects_sidebar.edition_badge")}
        className="inline-flex h-8 cursor-default items-center rounded-md px-2.5 text-body-xs-medium text-secondary"
      >
        Community
      </span>
    </Tooltip>
  );
});
