/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

type FrameMouseEvent = {
  button: number;
  defaultPrevented: boolean;
  target: EventTarget;
  preventDefault: () => void;
};

// Native text selection must not start while dragging. Editable fields keep their normal behaviour.
// A child that already called preventDefault on this press (module picker option, link delete button) keeps the
// focused field as it is: blurring it here would close the picker before the click lands.
export function handleFrameMouseDown(e: FrameMouseEvent) {
  if (e.button !== 0 || e.defaultPrevented) return;
  if ((e.target as HTMLElement).closest("input, textarea")) return;
  e.preventDefault();
  window.getSelection()?.removeAllRanges();
  // preventDefault stops the focus change, so release a focused field the way a normal click would.
  const active = document.activeElement;
  if (active instanceof HTMLElement && active.matches("input, textarea")) active.blur();
}
