import { useId } from "react";
import type { Control, FieldPath, FieldValues } from "react-hook-form";
import { Controller } from "react-hook-form";
import { Switch } from "@makeplane/propel/components/switch";

type Props<T extends FieldValues = FieldValues> = {
  control: Control<T>;
  field: TControllerSwitchFormField<T>;
};

export type TControllerSwitchFormField<T extends FieldValues = FieldValues> = {
  name: FieldPath<T>;
  label: string;
};

export function ControllerSwitch<T extends FieldValues>(props: Props<T>) {
  const {
    control,
    field: { name, label },
  } = props;
  const labelId = useId();

  return (
    <div className="flex items-center justify-between gap-4 py-1">
      <span id={labelId} className="min-w-0 text-body-sm-medium text-primary">
        Refresh user attributes from {label} during sign in
      </span>
      <div className="shrink-0">
        <Controller
          control={control}
          name={name as FieldPath<T>}
          render={({ field: { value, onChange } }) => {
            const parsedValue = Number.parseInt(typeof value === "string" ? value : String(value ?? "0"), 10);
            const isOn = !Number.isNaN(parsedValue) && parsedValue !== 0;
            return (
              <Switch
                checked={isOn}
                onCheckedChange={() => onChange(isOn ? "0" : "1")}
                size="sm"
                aria-labelledby={labelId}
              />
            );
          }}
        />
      </div>
    </div>
  );
}
