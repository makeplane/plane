/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

export function ChatUnreadBadge({ count }: { count: number }) {
  if (count <= 0) return null;
  return (
    <span className="ms-auto min-w-5 shrink-0 rounded-full bg-accent-primary px-1.5 text-center text-caption-sm-medium text-on-color">
      {count > 99 ? "99+" : count}
    </span>
  );
}
