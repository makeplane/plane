import { observer } from "mobx-react";
import { CYCLE_STATUS } from "@plane/constants";
import { useTranslation } from "@plane/i18n";
import type { TCycleGroups } from "@plane/types";
// components
import { FilterSubmenu } from "@/components/common/filters/filter-submenu";

type Props = {
  appliedFilters: TCycleGroups[] | null;
  handleUpdate: (val: string) => void;
};

export const FilterStatus = observer(function FilterStatus(props: Props) {
  const { appliedFilters, handleUpdate } = props;
  const { t } = useTranslation();
  // derived values
  const options = CYCLE_STATUS.map((status) => ({ value: status.value, label: t(status.i18n_title) }));

  return (
    <FilterSubmenu
      label="Status of the cycle"
      options={options}
      appliedFilters={appliedFilters}
      onToggle={handleUpdate}
    />
  );
});
