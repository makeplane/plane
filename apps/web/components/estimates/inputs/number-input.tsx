import { useTranslation } from "@plane/i18n";
import { InputField } from "@makeplane/propel/components/input-field";
type TEstimateNumberInputProps = {
  value?: number;
  size?: "lg" | "xl";
  handleEstimateInputValue: (value: string) => void;
};

export function EstimateNumberInput(props: TEstimateNumberInputProps) {
  const { value, handleEstimateInputValue, size = "xl" } = props;

  // i18n
  const { t } = useTranslation();

  return (
    <div className="w-full">
      <InputField
        size={size}
        orientation="vertical"
        value={value}
        onChange={(e) => handleEstimateInputValue(e.target.value)}
        placeholder={t("project_settings.estimates.create.enter_estimate_point")}
        aria-label={t("project_settings.estimates.create.enter_estimate_point")}
        autoFocus
        step="any"
      />
    </div>
  );
}
