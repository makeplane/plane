/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { useLayoutEffect, useRef } from "react";
import { Button } from "@makeplane/propel/components/button";
import { useTranslation } from "@plane/i18n";
import type { TAIAssistantMode, TAIChatModel } from "@plane/types";
import { AIModelPicker } from "@/components/ai/model-picker";

const MAX_HEIGHT = 220;

type TProps = {
  text: string;
  onTextChange: (text: string) => void;
  onSend: () => void;
  disabled: boolean;
  busy: boolean;
  models: TAIChatModel[];
  model: string | undefined;
  onModelChange: (model: string) => void;
  modes: TAIAssistantMode[];
  mode: TAIAssistantMode;
  onModeChange: (mode: TAIAssistantMode) => void;
  /** further controls of the button row */
  children?: React.ReactNode;
};

/** The message box, which grows with what is written, and the choices that go with a message. */
export function AssistantComposer(props: TProps) {
  const {
    text,
    onTextChange,
    onSend,
    disabled,
    busy,
    models,
    model,
    onModelChange,
    modes,
    mode,
    onModeChange,
    children,
  } = props;
  const { t } = useTranslation();
  const box = useRef<HTMLTextAreaElement>(null);

  useLayoutEffect(() => {
    const element = box.current;
    if (!element) return;
    element.style.height = "auto";
    // the border is not part of scrollHeight
    element.style.height = `${Math.min(element.scrollHeight + 2, MAX_HEIGHT)}px`;
  }, [text]);

  return (
    <form
      className="relative flex flex-col gap-2 border-t border-subtle p-3"
      onSubmit={(event) => {
        event.preventDefault();
        onSend();
      }}
    >
      <textarea
        ref={box}
        dir="auto"
        rows={2}
        maxLength={4000}
        value={text}
        placeholder={t("assistant.placeholder")}
        aria-label={t("assistant.placeholder")}
        disabled={disabled}
        className="w-full shrink-0 resize-none overflow-y-auto rounded-md border border-subtle bg-surface-1 px-2 py-1.5 text-body-sm-regular text-primary outline-none focus:border-accent-strong"
        onChange={(event) => onTextChange(event.target.value)}
        onKeyDown={(event) => {
          // Enter sends; Shift+Enter is a new line; an input method may be composing
          if (event.key === "Enter" && !event.shiftKey && !event.nativeEvent.isComposing) {
            event.preventDefault();
            onSend();
          }
          // the application's keyboard shortcuts must not act on what is typed here
          event.stopPropagation();
        }}
      />
      <div className="flex flex-wrap items-center gap-2">
        <label className="flex items-center gap-1.5 text-body-xs-regular text-tertiary">
          <span className="shrink-0">{t("assistant.mode.label")}</span>
          <select
            className="rounded-md border border-subtle bg-surface-1 px-1.5 py-1 text-body-xs-medium text-secondary"
            value={mode}
            onChange={(event) => onModeChange(event.target.value as TAIAssistantMode)}
            onKeyDown={(event) => event.stopPropagation()}
          >
            {modes.map((item) => (
              <option key={item} value={item}>
                {t(`assistant.mode.${item}`)}
              </option>
            ))}
          </select>
        </label>
        <AIModelPicker models={models} value={model} onChange={onModelChange} />
        <span className="ms-auto flex items-center gap-1">
          {children}
          <Button
            type="submit"
            variant="primary"
            stretch="auto"
            size="sm"
            label={t("assistant.send")}
            disabled={disabled || busy || !text.trim()}
          />
        </span>
      </div>
      <p className={`text-body-xs-regular ${mode === "auto" ? "text-danger-primary" : "text-tertiary"}`}>
        {t(`assistant.mode.${mode}_hint`)}
      </p>
    </form>
  );
}
