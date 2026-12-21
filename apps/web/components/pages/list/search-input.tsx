import { ExpandableSearch } from "@makeplane/propel/components/expandable-search";
import { useTranslation } from "@plane/i18n";

type Props = {
  searchQuery: string;
  updateSearchQuery: (val: string) => void;
};

export function PageSearchInput(props: Props) {
  const { searchQuery, updateSearchQuery } = props;
  const { t } = useTranslation();

  return (
    <ExpandableSearch
      aria-label={t("search")}
      clearLabel={t("common.clear")}
      size="md"
      placeholder="Search pages"
      value={searchQuery}
      onValueChange={(value) => updateSearchQuery(value)}
    />
  );
}
