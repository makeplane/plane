/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { useState } from "react";
import { observer } from "mobx-react";
import { useTranslation } from "@plane/i18n";
// hooks
import { useMember } from "@/hooks/store/use-member";
// local
import { ChatAvatar } from "./avatar";

type Props = {
  workspaceSlug: string;
  excluded: string[];
  selected: string[];
  onChange: (selected: string[]) => void;
};

/** Picks any number of people of the workspace. */
export const ChatMemberPicker = observer(function ChatMemberPicker(props: Props) {
  const { workspaceSlug, excluded, selected, onChange } = props;
  const { t } = useTranslation();
  const {
    getUserDetails,
    workspace: { getWorkspaceMemberIds },
  } = useMember();
  const [query, setQuery] = useState("");
  const needle = query.trim().toLowerCase();

  const people = getWorkspaceMemberIds(workspaceSlug)
    .filter((id) => !excluded.includes(id))
    .map((id) => getUserDetails(id))
    .filter((user) => !!user && !user.is_bot && user.display_name.toLowerCase().includes(needle));

  return (
    <div className="flex flex-col gap-2">
      <input
        type="search"
        value={query}
        onChange={(e) => setQuery(e.target.value)}
        placeholder={t("chat.search_people")}
        aria-label={t("chat.search_people")}
        className="w-full rounded-md border border-subtle bg-surface-1 px-2 py-1.5 text-body-xs-regular outline-none"
      />
      {!people.length && !needle && <p className="text-body-xs-regular text-tertiary">{t("chat.nobody")}</p>}
      <ul className="max-h-56 overflow-y-auto">
        {people.map((user) => (
          <li key={user!.id}>
            <label className="flex cursor-pointer items-center gap-2 rounded-sm px-1 py-1 text-body-xs-regular text-primary hover:bg-layer-1">
              <input
                type="checkbox"
                checked={selected.includes(user!.id)}
                onChange={(e) =>
                  onChange(e.target.checked ? [...selected, user!.id] : selected.filter((id) => id !== user!.id))
                }
              />
              <ChatAvatar userId={user!.id} />
              <span className="truncate">{user!.display_name}</span>
            </label>
          </li>
        ))}
      </ul>
    </div>
  );
});
