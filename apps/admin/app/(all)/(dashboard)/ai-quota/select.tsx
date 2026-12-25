/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

type TProps<T extends string> = {
  label: string;
  value: T;
  options: { value: T; label: string }[];
  onChange: (value: T) => void;
};

export function LabeledSelect<T extends string>({ label, value, options, onChange }: TProps<T>) {
  return (
    <label className="flex flex-col gap-1">
      <span className="text-body-xs-regular text-tertiary">{label}</span>
      <select
        className="rounded-md border border-subtle bg-surface-1 px-2 py-1.5 text-body-xs-regular text-primary"
        value={value}
        onChange={(event) => onChange(event.target.value as T)}
      >
        {options.map((option) => (
          <option key={option.value} value={option.value}>
            {option.label}
          </option>
        ))}
      </select>
    </label>
  );
}
