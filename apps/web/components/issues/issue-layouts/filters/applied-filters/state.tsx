import { observer } from "mobx-react";
// icons
import { EIconSize } from "@plane/constants";
import { StateGroupIcon } from "@plane/blocks/icons";
import type { IState } from "@plane/types";
import { RemovableChip } from "@/components/common/removable-chip";

type Props = {
  handleRemove: (val: string) => void;
  states: IState[];
  values: string[];
  editable: boolean | undefined;
};

export const AppliedStateFilters = observer(function AppliedStateFilters(props: Props) {
  const { handleRemove, states, values, editable } = props;

  return (
    <>
      {values.map((stateId) => {
        const stateDetails = states?.find((s) => s.id === stateId);

        if (!stateDetails) return null;

        return (
          <RemovableChip
            key={stateId}
            variant="soft"
            icon={
              <StateGroupIcon
                color={stateDetails.color}
                stateGroup={stateDetails.group}
                size={EIconSize.SM}
                percentage={stateDetails?.order}
              />
            }
            label={stateDetails.name}
            ariaLabel={stateDetails.name}
            onRemove={editable ? () => handleRemove(stateId) : undefined}
          />
        );
      })}
    </>
  );
});
