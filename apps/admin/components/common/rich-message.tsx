/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { Fragment, type ReactNode } from "react";

type Props = {
  /** A translated sentence with `{name}` placeholders. */
  template: string;
  parts: Record<string, ReactNode>;
};

/**
 * Renders a translated sentence that has links or code inside it. Each language decides where the
 * placeholders go, so the word order stays natural in both.
 */
export function RichMessage({ template, parts }: Props) {
  // splitting on a capturing group leaves the placeholder names at the odd positions
  const chunks = template.split(/\{(\w+)\}/);

  return (
    <>
      {chunks.map((chunk, index) => {
        const node = index % 2 === 0 ? chunk : chunk in parts ? parts[chunk] : `{${chunk}}`;
        // oxlint-disable-next-line react/no-array-index-key -- the chunks of one sentence never reorder
        return <Fragment key={index}>{node}</Fragment>;
      })}
    </>
  );
}
