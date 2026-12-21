import { Tab, TabsList } from "@makeplane/propel/components/tabs";
import { useTranslation } from "@plane/i18n";
import { ORDERED_PAGE_NAVIGATION_TABS_LIST } from "@/components/pages/navigation-pane/tab-panels";

export function PageNavigationPaneTabsList() {
  // translation
  const { t } = useTranslation();

  return (
    <div className="w-full px-3.5">
      <TabsList>
        {ORDERED_PAGE_NAVIGATION_TABS_LIST.map((tab) => (
          <Tab key={tab.key} value={tab.key} label={t(tab.i18n_label)} />
        ))}
      </TabsList>
    </div>
  );
}
