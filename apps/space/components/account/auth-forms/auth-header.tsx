/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

// plane imports
import { useTranslation } from "@plane/i18n";
// helpers
import { EAuthModes } from "@/types/auth";

type TAuthHeader = {
  authMode: EAuthModes;
};

export function AuthHeader(props: TAuthHeader) {
  const { authMode } = props;
  const { t } = useTranslation();
  const prefix = authMode === EAuthModes.SIGN_IN ? "sign_in" : authMode === EAuthModes.SIGN_UP ? "sign_up" : "default";

  return (
    <>
      <div className="flex flex-col gap-1">
        <span className="text-h4-semibold text-primary">{t(`auth_flow.space.${prefix}_title`)}</span>
        <span className="text-h4-semibold text-placeholder">{t(`auth_flow.space.${prefix}_subtitle`)}</span>
      </div>
    </>
  );
}
