import { useTranslation } from "@plane/i18n";
import { EmptyStateCompact } from "@plane/blocks/empty-state";

export function PageNavigationPaneOutlineTabEmptyState() {
  // translation
  const { t } = useTranslation();

  return (
    <EmptyStateCompact
      assetKey="page"
      title={t("page_navigation_pane.tabs.outline.empty_state.title")}
      description={t("page_navigation_pane.tabs.outline.empty_state.description")}
    />
  );
}
