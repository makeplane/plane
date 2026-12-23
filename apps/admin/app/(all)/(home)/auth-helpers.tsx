/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import Link from "next/link";
// plane packages
import type { TAdminAuthErrorInfo } from "@plane/constants";
import { SUPPORT_EMAIL, EAdminAuthErrorCodes } from "@plane/constants";
import { RichMessage } from "@/components/common/rich-message";
import type { useAdminLanguage } from "@/hooks/use-admin-language";
import type { TAdminMessageKey } from "@/i18n/admin-messages";

export enum EErrorAlertType {
  BANNER_ALERT = "BANNER_ALERT",
  INLINE_FIRST_NAME = "INLINE_FIRST_NAME",
  INLINE_EMAIL = "INLINE_EMAIL",
  INLINE_PASSWORD = "INLINE_PASSWORD",
  INLINE_EMAIL_CODE = "INLINE_EMAIL_CODE",
}

type TTranslate = ReturnType<typeof useAdminLanguage>["t"];

/** A sentence that ends in a link back to the sign-in page. */
const withSignInLink = (t: TTranslate, key: TAdminMessageKey) => (
  <RichMessage
    template={t(key)}
    parts={{
      link: (
        <Link className="font-medium underline underline-offset-4 transition-all hover:font-bold" href={`/admin`}>
          {t("admin_error.sign_in_link")}
        </Link>
      ),
    }}
  />
);

const errorCodeMessages: {
  [key in EAdminAuthErrorCodes]: { title: TAdminMessageKey; message: (t: TTranslate) => React.ReactNode };
} = {
  // admin
  [EAdminAuthErrorCodes.ADMIN_ALREADY_EXIST]: {
    title: "admin_error.exists_title",
    message: (t) => t("admin_error.exists"),
  },
  [EAdminAuthErrorCodes.REQUIRED_ADMIN_EMAIL_PASSWORD_FIRST_NAME]: {
    title: "admin_error.name_required_title",
    message: (t) => t("admin_error.name_required"),
  },
  [EAdminAuthErrorCodes.INVALID_ADMIN_EMAIL]: {
    title: "admin_error.invalid_email_title",
    message: (t) => t("admin_error.invalid_email"),
  },
  [EAdminAuthErrorCodes.INVALID_ADMIN_PASSWORD]: {
    title: "admin_error.invalid_password_title",
    message: (t) => t("admin_error.invalid_password"),
  },
  [EAdminAuthErrorCodes.REQUIRED_ADMIN_EMAIL_PASSWORD]: {
    title: "admin_error.credentials_required_title",
    message: (t) => t("admin_error.credentials_required"),
  },
  [EAdminAuthErrorCodes.ADMIN_AUTHENTICATION_FAILED]: {
    title: "admin_error.auth_failed_title",
    message: (t) => t("admin_error.auth_failed"),
  },
  [EAdminAuthErrorCodes.ADMIN_USER_ALREADY_EXIST]: {
    title: "admin_error.user_exists_title",
    message: (t) => <div>{withSignInLink(t, "admin_error.user_exists")}</div>,
  },
  [EAdminAuthErrorCodes.ADMIN_USER_DOES_NOT_EXIST]: {
    title: "admin_error.user_missing_title",
    message: (t) => <div>{withSignInLink(t, "admin_error.user_missing")}</div>,
  },
  [EAdminAuthErrorCodes.ADMIN_USER_DEACTIVATED]: {
    title: "admin_error.deactivated_title",
    message: (t) => t("admin_error.deactivated", { contact: SUPPORT_EMAIL || t("admin_error.administrator") }),
  },
};

export const authErrorHandler = (errorCode: EAdminAuthErrorCodes, t: TTranslate): TAdminAuthErrorInfo | undefined => {
  const bannerAlertErrorCodes = [
    EAdminAuthErrorCodes.ADMIN_ALREADY_EXIST,
    EAdminAuthErrorCodes.REQUIRED_ADMIN_EMAIL_PASSWORD_FIRST_NAME,
    EAdminAuthErrorCodes.INVALID_ADMIN_EMAIL,
    EAdminAuthErrorCodes.INVALID_ADMIN_PASSWORD,
    EAdminAuthErrorCodes.REQUIRED_ADMIN_EMAIL_PASSWORD,
    EAdminAuthErrorCodes.ADMIN_AUTHENTICATION_FAILED,
    EAdminAuthErrorCodes.ADMIN_USER_ALREADY_EXIST,
    EAdminAuthErrorCodes.ADMIN_USER_DOES_NOT_EXIST,
    EAdminAuthErrorCodes.ADMIN_USER_DEACTIVATED,
  ];

  if (bannerAlertErrorCodes.includes(errorCode))
    return {
      type: EErrorAlertType.BANNER_ALERT,
      code: errorCode,
      title: t(errorCodeMessages[errorCode]?.title ?? "admin_error.fallback_title"),
      message: errorCodeMessages[errorCode]?.message(t) || t("admin_error.fallback"),
    };

  return undefined;
};
