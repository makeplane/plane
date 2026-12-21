import { observer } from "mobx-react";
// components
import { MemberFilterSubmenu } from "@/components/common/filters/member-filter-submenu";

type Props = {
  appliedFilters: string[] | null;
  handleUpdate: (val: string) => void;
  memberIds: string[] | undefined;
};

export const FilterMembers = observer(function FilterMembers(props: Props) {
  const { appliedFilters, handleUpdate, memberIds } = props;

  return (
    <MemberFilterSubmenu
      label="Members"
      memberIds={memberIds}
      appliedFilters={appliedFilters}
      onToggle={handleUpdate}
    />
  );
});
