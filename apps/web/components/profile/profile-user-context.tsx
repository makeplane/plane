/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { createContext, useContext, useMemo } from "react";
import { useParams } from "next/navigation";

type TProfileUserContext = {
  userId: string;
  /** Opens a section of the profile (`assigned`, `created`, ...). Without it, a link to the profile page is used. */
  openSection?: (route: string) => void;
};

const ProfileUserContext = createContext<TProfileUserContext | null>(null);

/**
 * Says whose work a profile view shows when the view is not on a profile page, such as the Home
 * "My work" tab. On a profile page the route names the user, so no provider is needed there.
 */
export function ProfileUserProvider(props: TProfileUserContext & { children: React.ReactNode }) {
  const { children, userId, openSection } = props;
  const value = useMemo(() => ({ userId, openSection }), [userId, openSection]);
  return <ProfileUserContext.Provider value={value}>{children}</ProfileUserContext.Provider>;
}

/** The workspace and user a profile view is about: from the provider if there is one, otherwise from the route. */
export function useProfileUser() {
  const provided = useContext(ProfileUserContext);
  const { workspaceSlug, userId: routeUserId } = useParams();
  return {
    workspaceSlug: workspaceSlug?.toString(),
    userId: provided?.userId ?? routeUserId?.toString(),
    openSection: provided?.openSection,
  };
}
