import { observer } from "mobx-react";
import { NETWORK_CHOICES } from "@plane/constants";
import { useTranslation } from "@plane/i18n";
// components
import { FilterSubmenu } from "@/components/common/filters/filter-submenu";
// local imports
import { ProjectNetworkIcon } from "../../project-network-icon";

type Props = {
  appliedFilters: string[] | null;
  handleUpdate: (val: string) => void;
};

export const FilterAccess = observer(function FilterAccess(props: Props) {
  const { appliedFilters, handleUpdate } = props;
  const { t } = useTranslation();
  // derived values
  const options = NETWORK_CHOICES.map((access) => ({
    value: `${access.key}`,
    label: t(access.i18n_label),
    icon: <ProjectNetworkIcon iconKey={access.iconKey} />,
  }));

  return <FilterSubmenu label="Access" options={options} appliedFilters={appliedFilters} onToggle={handleUpdate} />;
});
