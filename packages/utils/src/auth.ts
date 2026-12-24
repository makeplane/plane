/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

// plane imports
import { E_PASSWORD_STRENGTH } from "@plane/constants";

/**
 * @description Password strength levels
 */
export enum PasswordStrength {
  EMPTY = "empty",
  WEAK = "weak",
  FAIR = "fair",
  GOOD = "good",
  STRONG = "strong",
}

/**
 * Calculate password strength based on various criteria
 */
export const getPasswordStrength = (password: string): E_PASSWORD_STRENGTH => {
  if (!password || password === "" || password.length <= 0) {
    return E_PASSWORD_STRENGTH.EMPTY;
  }

  if (password.length < 8) {
    return E_PASSWORD_STRENGTH.LENGTH_NOT_VALID;
  }

  // Check all criteria
  const hasUpperCase = /[A-Z]/.test(password);
  const hasLowerCase = /[a-z]/.test(password);
  const hasDigit = /[0-9]/.test(password);
  const hasSpecialChar = /[!@#$%^&*()\-_+=[\]{}|;:'",.<>?/]/.test(password);

  if (hasUpperCase && hasLowerCase && hasDigit && hasSpecialChar) {
    return E_PASSWORD_STRENGTH.STRENGTH_VALID;
  }

  return E_PASSWORD_STRENGTH.STRENGTH_NOT_VALID;
};

export type PasswordCriteria = {
  key: string;
  i18n_label: string;
  isValid: boolean;
};

/**
 * Get password criteria for validation display
 */
export const getPasswordCriteria = (password: string): PasswordCriteria[] => [
  {
    key: "length",
    i18n_label: "auth.common.password.criteria.length",
    isValid: password.length >= 8,
  },
  {
    key: "uppercase",
    i18n_label: "auth.common.password.criteria.uppercase",
    isValid: /[A-Z]/.test(password),
  },
  {
    key: "lowercase",
    i18n_label: "auth.common.password.criteria.lowercase",
    isValid: /[a-z]/.test(password),
  },
  {
    key: "number",
    i18n_label: "auth.common.password.criteria.number",
    isValid: /[0-9]/.test(password),
  },
  {
    key: "special",
    i18n_label: "auth.common.password.criteria.special",
    isValid: /[!@#$%^&*()\-_+=[\]{}|;:'",.<>?/]/.test(password),
  },
];
