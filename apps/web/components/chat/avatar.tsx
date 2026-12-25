/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { observer } from "mobx-react";
import { Avatar } from "@makeplane/propel/components/avatar";
import { getFileURL } from "@plane/utils";
// hooks
import { useMember } from "@/hooks/store/use-member";

export const ChatAvatar = observer(function ChatAvatar(props: { userId: string; size?: "xs" | "md" }) {
  const { userId, size = "xs" } = props;
  const { getUserDetails } = useMember();
  const user = getUserDetails(userId);
  return (
    <Avatar
      alt={user?.display_name ?? ""}
      fallback={user?.display_name?.[0]?.toUpperCase()}
      src={getFileURL(user?.avatar_url ?? "")}
      size={size}
    />
  );
});
