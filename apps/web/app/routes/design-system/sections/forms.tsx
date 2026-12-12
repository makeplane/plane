/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { useState } from "react";
// propel
import {
  Autocomplete,
  AutocompleteContent,
  AutocompleteEmpty,
  AutocompleteInputGroup,
  AutocompleteItem,
  AutocompleteList,
} from "@makeplane/propel/components/autocomplete";
import { AutocompleteField } from "@makeplane/propel/components/autocomplete-field";
import { Button } from "@makeplane/propel/components/button";
import { Calendar } from "@makeplane/propel/components/calendar";
import { Checkbox } from "@makeplane/propel/components/checkbox";
import { CheckboxField } from "@makeplane/propel/components/checkbox-field";
import { CheckboxGroup } from "@makeplane/propel/components/checkbox-group";
import { CheckboxGroupField, CheckboxGroupFieldOption } from "@makeplane/propel/components/checkbox-group-field";
import {
  Combobox,
  ComboboxContent,
  ComboboxEmpty,
  ComboboxItem,
  ComboboxList,
  ComboboxSearch,
  ComboboxTrigger,
} from "@makeplane/propel/components/combobox";
import { ComboboxField } from "@makeplane/propel/components/combobox-field";
import { ExpandableSearch } from "@makeplane/propel/components/expandable-search";
import { Field, FieldControl, FieldDescription, FieldLabel } from "@makeplane/propel/components/field";
import { Fieldset, FieldsetBody } from "@makeplane/propel/components/fieldset";
import { Form, FormActions, FormBody } from "@makeplane/propel/components/form";
import { Icon } from "@makeplane/propel/components/icon";
import { IconButton } from "@makeplane/propel/components/icon-button";
import { Input, InputGroup } from "@makeplane/propel/components/input";
import { InputField } from "@makeplane/propel/components/input-field";
import { NumberField } from "@makeplane/propel/components/number-field";
import { OTPField } from "@makeplane/propel/components/otp-field";
import { Radio, RadioGroup } from "@makeplane/propel/components/radio";
import { RadioGroupField, RadioGroupFieldOption } from "@makeplane/propel/components/radio-group-field";
import { Select, SelectContent, SelectItem, SelectList, SelectTrigger } from "@makeplane/propel/components/select";
import { SelectField } from "@makeplane/propel/components/select-field";
import { Slider } from "@makeplane/propel/components/slider";
import { Switch } from "@makeplane/propel/components/switch";
import { SwitchField } from "@makeplane/propel/components/switch-field";
import { TextArea } from "@makeplane/propel/components/text-area";
import { TextAreaField } from "@makeplane/propel/components/text-area-field";
import { AddOutline, ChevronDownOutline, CloseOutline, MinusOutline, SearchOutline } from "@makeplane/propel/icons";
// local
import { DSComponent, DSGroup, DSVariant } from "../shared";

const PRIORITY_OPTIONS = [
  { value: "urgent", label: "Urgent" },
  { value: "high", label: "High" },
  { value: "medium", label: "Medium" },
  { value: "low", label: "Low" },
];

const FRAMEWORKS = ["Next.js", "React Router", "Remix", "Astro", "Vite"];

export function FormsGroup() {
  const [checked, setChecked] = useState(true);
  const [switchOn, setSwitchOn] = useState(true);
  const [radio, setRadio] = useState("email");
  const [sliderValue, setSliderValue] = useState(40);
  const [numberValue, setNumberValue] = useState(3);
  const [priority, setPriority] = useState<string>("high");
  const [framework, setFramework] = useState<string>("Vite");
  const [frameworkQuery, setFrameworkQuery] = useState("");
  const [groupValues, setGroupValues] = useState<string[]>(["email"]);

  return (
    <DSGroup
      id="forms"
      title="Inputs & forms"
      description="Text, number and OTP inputs, selection controls, selects, comboboxes, sliders, calendars and the field, fieldset and form wrappers that hold them together."
    >
      <DSComponent
        name="Input / InputGroup"
        importPath="@makeplane/propel/components/input"
        description="Single-line text input. InputGroup joins an input with leading and trailing addons."
      >
        <DSVariant label="sizes">
          <Input size="md" placeholder="Small" aria-label="Small input" />
          <Input size="md" placeholder="Medium" aria-label="Medium input" />
          <Input size="lg" placeholder="Large" aria-label="Large input" />
        </DSVariant>
        <DSVariant label="group">
          <InputGroup size="md">
            <Input size="md" placeholder="plane.so/" aria-label="Workspace URL" />
          </InputGroup>
        </DSVariant>
        <DSVariant label="disabled">
          <Input size="md" placeholder="Disabled" disabled aria-label="Disabled input" />
        </DSVariant>
      </DSComponent>

      <DSComponent
        name="InputField"
        importPath="@makeplane/propel/components/input-field"
        description="Input with label, description, hint and error, wired for accessibility."
      >
        <DSVariant label="orientation">
          <InputField
            name="ds-title"
            label="Title"
            size="md"
            orientation="vertical"
            placeholder="Work item title"
            required
          />
          <InputField
            name="ds-owner"
            label="Owner"
            size="md"
            orientation="horizontal"
            description="Who answers for this."
          />
        </DSVariant>
        <DSVariant label="error">
          <InputField
            name="ds-error"
            label="Email"
            size="md"
            orientation="vertical"
            error="Enter a valid email address."
            defaultValue="not-an-email"
          />
        </DSVariant>
      </DSComponent>

      <DSComponent
        name="TextArea"
        importPath="@makeplane/propel/components/text-area"
        description="Multi-line input. Set surface to match its container; autoResize grows it up to maxRows."
      >
        <DSVariant label="surface">
          <TextArea size="md" surface="field" placeholder="Field surface" aria-label="Field surface" />
          <TextArea size="md" surface="embedded" placeholder="Embedded surface" aria-label="Embedded surface" />
          <TextArea size="md" surface="inline" placeholder="Inline surface" aria-label="Inline surface" />
        </DSVariant>
        <DSVariant label="autoResize">
          <TextArea
            size="md"
            surface="field"
            autoResize
            maxRows={4}
            placeholder="Type several lines…"
            aria-label="Auto resize"
          />
        </DSVariant>
      </DSComponent>

      <DSComponent
        name="TextAreaField"
        importPath="@makeplane/propel/components/text-area-field"
        description="TextArea with label, description, hint and error."
      >
        <DSVariant label="states">
          <TextAreaField
            name="ds-description"
            label="Description"
            size="lg"
            description="Shown to every viewer."
            placeholder="Write something"
          />
          <TextAreaField name="ds-notes" label="Notes" size="lg" error="Notes are required." />
        </DSVariant>
      </DSComponent>

      <DSComponent
        name="Checkbox / CheckboxField"
        importPath="@makeplane/propel/components/checkbox"
        description="Boolean control. CheckboxField adds the label, description and error chrome."
      >
        <DSVariant label="checkbox">
          <Checkbox label="Notify me" checked={checked} onCheckedChange={(value) => setChecked(value)} />
          <Checkbox label="Indeterminate" indeterminate />
          <Checkbox label="Disabled" disabled />
        </DSVariant>
        <DSVariant label="checkbox field">
          <CheckboxField name="ds-terms" label="Accept the terms" size="md" description="You can change this later." />
          <CheckboxField name="ds-error-check" label="Required" size="md" error="You must accept to continue." />
        </DSVariant>
      </DSComponent>

      <DSComponent
        name="CheckboxGroup / CheckboxGroupField"
        importPath="@makeplane/propel/components/checkbox-group-field"
        description="A set of related checkboxes with a shared label. density controls row spacing."
      >
        <DSVariant label="field">
          <CheckboxGroupField
            name="ds-channels"
            label="Channels"
            size="md"
            density="comfortable"
            description="Pick every channel you want."
            value={groupValues}
            onValueChange={setGroupValues}
          >
            <CheckboxGroupFieldOption value="email" label="Email" />
            <CheckboxGroupFieldOption value="push" label="Push" />
            <CheckboxGroupFieldOption value="slack" label="Slack" />
          </CheckboxGroupField>
        </DSVariant>
        <DSVariant label="plain group · compact">
          <CheckboxGroup density="compact" aria-label="Compact checkboxes">
            <Checkbox label="Compact one" />
            <Checkbox label="Compact two" />
          </CheckboxGroup>
        </DSVariant>
      </DSComponent>

      <DSComponent
        name="Radio / RadioGroup / RadioGroupField"
        importPath="@makeplane/propel/components/radio-group-field"
        description="Single choice from a small set. RadioGroup is the bare group; RadioGroupField wraps it with a label and description."
      >
        <DSVariant label="radio group">
          <RadioGroup value={radio} onValueChange={setRadio} aria-label="Notify by" density="comfortable">
            <div className="flex items-center gap-2 text-13 text-primary">
              <Radio value="email" aria-label="Email" />
              <span>Email</span>
            </div>
            <div className="flex items-center gap-2 text-13 text-primary">
              <Radio value="sms" aria-label="SMS" />
              <span>SMS</span>
            </div>
          </RadioGroup>
        </DSVariant>
        <DSVariant label="radio group field">
          <RadioGroupField
            name="ds-radio-field"
            label="Notify by"
            size="md"
            density="comfortable"
            orientation="horizontal"
            value={radio}
            onValueChange={setRadio}
          >
            <RadioGroupFieldOption value="email" label="Email" />
            <RadioGroupFieldOption value="sms" label="SMS" />
            <RadioGroupFieldOption value="none" label="None" />
          </RadioGroupField>
        </DSVariant>
      </DSComponent>

      <DSComponent
        name="Switch / SwitchField"
        importPath="@makeplane/propel/components/switch"
        description="On/off control. SwitchField adds label and description; it is the form version of Switch."
      >
        <DSVariant label="sizes">
          <Switch size="sm" aria-label="Small switch" checked={switchOn} onCheckedChange={setSwitchOn} />
          <Switch size="md" aria-label="Medium switch" checked={switchOn} onCheckedChange={setSwitchOn} />
          <Switch size="sm" aria-label="Disabled switch" disabled />
        </DSVariant>
        <DSVariant label="switch field">
          <SwitchField
            name="ds-auto-save"
            label="Auto-save drafts"
            switchSize="md"
            size="md"
            description="Save every few seconds."
          />
        </DSVariant>
      </DSComponent>

      <DSComponent
        name="Slider"
        importPath="@makeplane/propel/components/slider"
        description="Pick a numeric value within a range, with an optional header label."
      >
        <DSVariant label="size">
          <Slider
            label="Capacity"
            size="md"
            value={sliderValue}
            onValueChange={(value) => setSliderValue(Number(value))}
            aria-label="Capacity"
          />
        </DSVariant>
      </DSComponent>

      <DSComponent
        name="NumberField"
        importPath="@makeplane/propel/components/number-field"
        description="Numeric input with increment and decrement controls."
      >
        <DSVariant label="size">
          <NumberField
            size="md"
            value={numberValue}
            onValueChange={(value) => setNumberValue(value ?? 0)}
            aria-label="Hours"
            decrement={
              <IconButton
                aria-label="Decrease hours"
                icon={<Icon icon={MinusOutline} />}
                variant="secondary"
                size="sm"
              />
            }
            increment={
              <IconButton aria-label="Increase hours" icon={<Icon icon={AddOutline} />} variant="secondary" size="sm" />
            }
          />
          <NumberField
            size="lg"
            defaultValue={8}
            aria-label="Estimate"
            decrement={
              <IconButton
                aria-label="Decrease estimate"
                icon={<Icon icon={MinusOutline} />}
                variant="secondary"
                size="md"
              />
            }
            increment={
              <IconButton
                aria-label="Increase estimate"
                icon={<Icon icon={AddOutline} />}
                variant="secondary"
                size="md"
              />
            }
          />
        </DSVariant>
      </DSComponent>

      <DSComponent
        name="OTPField"
        importPath="@makeplane/propel/components/otp-field"
        description="One-time-code input: one cell per digit, optionally split into groups."
      >
        <DSVariant label="length 6 · groups 3+3">
          <OTPField length={6} size="lg" groups={[3, 3]} aria-label="Verification code" />
        </DSVariant>
      </DSComponent>

      <DSComponent
        name="Select / SelectField"
        importPath="@makeplane/propel/components/select-field"
        description="Single choice from a list. Select is the composable form; SelectField is the labelled, form-ready version."
      >
        <DSVariant label="Select">
          <Select<string>
            items={PRIORITY_OPTIONS}
            value={priority}
            onValueChange={(value) => {
              if (value) setPriority(value);
            }}
          >
            <SelectTrigger size="md" variant="ghost" placeholder="Priority" />
            <SelectContent side="bottom" align="start">
              <SelectList>
                {PRIORITY_OPTIONS.map((option) => (
                  <SelectItem key={option.value} value={option.value} label={option.label} size="md" />
                ))}
              </SelectList>
            </SelectContent>
          </Select>
        </DSVariant>
        <DSVariant label="SelectField">
          <SelectField<string>
            label="Priority"
            size="md"
            options={PRIORITY_OPTIONS}
            value={priority}
            onValueChange={(value) => value && setPriority(value)}
          />
        </DSVariant>
      </DSComponent>

      <DSComponent
        name="Combobox / ComboboxField"
        importPath="@makeplane/propel/components/combobox-field"
        description="Searchable single selection. Combobox is the composable form; ComboboxField adds the field chrome and virtualises long lists."
      >
        <DSVariant label="ComboboxField">
          <ComboboxField<string>
            label="Framework"
            size="md"
            variant="secondary"
            empty="No framework found"
            items={FRAMEWORKS}
            value={framework}
            onValueChange={(value) => {
              if (value) setFramework(value);
            }}
            placeholder="Choose a framework"
          />
        </DSVariant>
        <DSVariant label="Combobox (composed)">
          <Combobox value={framework} onValueChange={(value) => typeof value === "string" && setFramework(value)}>
            <ComboboxTrigger size="md" variant="ghost" placeholder="Framework" />
            <ComboboxContent
              sizing="auto"
              aria-label="Frameworks"
              search={
                <ComboboxSearch
                  placeholder="Search frameworks"
                  aria-label="Search frameworks"
                  value={frameworkQuery}
                  onChange={(event) => setFrameworkQuery(event.target.value)}
                />
              }
            >
              <ComboboxList aria-label="Frameworks">
                {FRAMEWORKS.map((name) => (
                  <ComboboxItem key={name} value={name} label={name} />
                ))}
                <ComboboxEmpty>No match</ComboboxEmpty>
              </ComboboxList>
            </ComboboxContent>
          </Combobox>
        </DSVariant>
      </DSComponent>

      <DSComponent
        name="Autocomplete / AutocompleteField"
        importPath="@makeplane/propel/components/autocomplete-field"
        description="Free-text input with suggestions. The value can be any string, not only an option."
      >
        <DSVariant label="AutocompleteField">
          <AutocompleteField
            name="ds-autocomplete"
            label="Tag"
            size="md"
            items={FRAMEWORKS}
            placeholder="Type a tag"
            empty="No suggestion"
            clear={
              <IconButton aria-label="Clear tag" icon={<Icon icon={CloseOutline} />} variant="secondary" size="sm" />
            }
            trigger={
              <IconButton
                aria-label="Show tags"
                icon={<Icon icon={ChevronDownOutline} />}
                variant="secondary"
                size="sm"
              />
            }
          />
        </DSVariant>
        <DSVariant label="Autocomplete (composed)">
          <Autocomplete items={FRAMEWORKS}>
            <AutocompleteInputGroup size="md" placeholder="Suggestions…" aria-label="Suggestions" />
            <AutocompleteContent side="bottom" align="start">
              <AutocompleteList>
                {(item: string) => <AutocompleteItem key={item} value={item} size="md" />}
              </AutocompleteList>
              <AutocompleteEmpty>No suggestion</AutocompleteEmpty>
            </AutocompleteContent>
          </Autocomplete>
        </DSVariant>
      </DSComponent>

      <DSComponent
        name="ExpandableSearch"
        importPath="@makeplane/propel/components/expandable-search"
        description="A search affordance that opens into a full input on click, to save toolbar space."
      >
        <DSVariant label="size">
          <ExpandableSearch size="md" placeholder="Search work items" clearLabel="Clear search" aria-label="Search" />
        </DSVariant>
      </DSComponent>

      <DSComponent
        name="Calendar"
        importPath="@makeplane/propel/components/calendar"
        description="Month calendar for picking a single date. Date pickers in @plane/blocks are built on it."
      >
        <DSVariant label="month">
          <Calendar aria-label="Calendar" />
        </DSVariant>
      </DSComponent>

      <DSComponent
        name="Field / FieldLabel / FieldControl / FieldDescription"
        importPath="@makeplane/propel/components/field"
        description="Low-level field structure that the labelled form components are built from. Use it for custom controls."
      >
        <DSVariant label="composed">
          <Field name="ds-custom" size="md">
            <FieldLabel size="lg" inset={false}>
              Custom control
            </FieldLabel>
            <FieldControl render={<Input size="md" placeholder="Any control" />} />
            <FieldDescription size="md">Rendered with the same label and description rhythm.</FieldDescription>
          </Field>
        </DSVariant>
      </DSComponent>

      <DSComponent
        name="Fieldset / FieldsetLegend"
        importPath="@makeplane/propel/components/fieldset"
        description="Groups related fields under a legend and description."
      >
        <Fieldset
          bordered={false}
          legend="Notifications"
          legendSize="md"
          description="Choose how you want to hear about changes."
        >
          <FieldsetBody>
            <Checkbox label="Mentions" />
            <Checkbox label="Assignments" />
          </FieldsetBody>
        </Fieldset>
      </DSComponent>

      <DSComponent
        name="Form / FormBody / FormActions"
        importPath="@makeplane/propel/components/form"
        description="Form shell with a body region and an action row. Submit buttons live in FormActions."
        wide
      >
        <Form
          onSubmit={(event) => {
            event.preventDefault();
          }}
        >
          <FormBody layout="single">
            <InputField name="ds-form-name" label="Name" size="md" orientation="vertical" placeholder="Project name" />
            <TextAreaField name="ds-form-description" label="Description" size="lg" placeholder="Short summary" />
          </FormBody>
          <FormActions layout="inline">
            <Button stretch="auto" label="Cancel" variant="secondary" size="md" />
            <Button
              stretch="auto"
              label="Save"
              variant="primary"
              size="md"
              type="submit"
              icon={<Icon icon={SearchOutline} />}
            />
          </FormActions>
        </Form>
      </DSComponent>
    </DSGroup>
  );
}
