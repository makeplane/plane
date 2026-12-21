import { observer } from "mobx-react";
import { ExpandableSearch } from "@makeplane/propel/components/expandable-search";
import { useTranslation } from "@plane/i18n";
// hooks
import { useProjectFilter } from "@/hooks/store/use-project-filter";

export const ProjectSearch = observer(function ProjectSearch() {
  // i18n
  const { t } = useTranslation();
  // hooks
  const { searchQuery, updateSearchQuery } = useProjectFilter();

  return (
    <ExpandableSearch
      size="md"
      aria-label={t("common.search.label")}
      clearLabel={t("common.clear")}
      placeholder={t("common.search.label")}
      value={searchQuery}
      onValueChange={(value) => updateSearchQuery(value)}
    />
  );
});
