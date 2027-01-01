/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

/**
 * Input Validation Utilities
 * Following OWASP Input Validation best practices using allowlist approach
 *
 * Security: Blocks injection-risk characters: < > ' " % # { } [ ] * ^ !
 * These patterns are designed to prevent XSS, SQL injection, template injection,
 * and other security vulnerabilities while maintaining good UX
 */

// =============================================================================
// VALIDATION REGEX PATTERNS
// =============================================================================

/**
 * Person Name Pattern (for first_name, last_name)
 * Allows: Unicode letters (\p{L}), combining marks (\p{M}), spaces, hyphens, apostrophes
 * Use case: Accommodates international names like "José", "李明", "محمد", "Müller", "गोकुल"
 * Blocks: Injection-risk characters and special symbols
 */
export const PERSON_NAME_REGEX = /^(?=.*\p{L})[\p{L}\p{M}\s'-]+$/u;

/**
 * Display Name Pattern (for display_name, usernames)
 * Allows: Unicode letters (\p{L}), combining marks (\p{M}), numbers (\p{N}), underscore, period, hyphen
 * Use case: International usernames like "josé_123", "李明.dev", "müller-2024"
 * Blocks: Spaces and injection-risk characters
 */
export const DISPLAY_NAME_REGEX = /^[\p{L}\p{M}\p{N}_.-]+$/u;

/**
 * Company/Organization Name Pattern (for company_name, workspace names)
 * Allows: Unicode letters (\p{L}), combining marks (\p{M}), numbers (\p{N}), spaces, underscores, hyphens
 * Use case: International business names like "Société Générale", "株式会社", "Müller GmbH"
 * Blocks: Special punctuation and injection-risk chars
 */
export const COMPANY_NAME_REGEX = /^[\p{L}\p{M}\p{N}\s_-]+$/u;

/**
 * Requires at least one Unicode letter or digit in a string.
 * Used to reject symbol-only inputs like "-_________-" in workspace/company names.
 */
export const HAS_ALPHANUMERIC_REGEX = /[\p{L}\p{N}]/u;

/**
 * URL Slug Pattern (for workspace slugs, URL-safe identifiers)
 * Allows: Unicode letters (\p{L}), numbers (\p{N}), underscores, hyphens
 * Use case: International URL-safe identifiers like "josé-workspace", "李明-project"
 * Blocks: Spaces and special characters (URL encoding will handle Unicode in actual URLs)
 */
export const SLUG_REGEX = /^[\p{L}\p{N}_-]+$/u;

// =============================================================================
// VALIDATION FUNCTIONS
// =============================================================================

// Pass as `characters` when translating a returned key: the message format reads literal braces as syntax.
export const SPECIAL_CHARACTERS = "< > ' \" { } [ ] * ^ ! # %";

/**
 * @description Validates person names (first name, last name)
 * @param {string} name - Name to validate
 * @returns {true | string} true if valid, translation key of the error if invalid
 * @example
 * validatePersonName("John") // returns true
 * validatePersonName("O'Brien") // returns true
 * validatePersonName("Jean-Paul") // returns true
 * validatePersonName("John<script>") // returns a translation key
 */
export const validatePersonName = (name: string): true | string => {
  if (!name || name.trim() === "") {
    return "validation.person_name.required";
  }

  if (name.length > 50) {
    return "validation.person_name.max_length";
  }

  if (hasInjectionRiskChars(name)) {
    return "validation.person_name.special_characters";
  }

  if (!PERSON_NAME_REGEX.test(name)) {
    return "validation.person_name.allowed_characters";
  }

  return true;
};

/**
 * @description Validates optional person names (e.g. optional last name). Returns true if empty or omitted, otherwise validates name constraints.
 * @param {string | undefined} name - Name to validate
 * @returns {true | string} true if valid or empty, translation key of the error if invalid
 * @example
 * validateOptionalPersonName("") // returns true
 * validateOptionalPersonName(undefined) // returns true
 * validateOptionalPersonName("John") // returns true
 * validateOptionalPersonName("John<script>") // returns a translation key
 */
export const validateOptionalPersonName = (name: string | undefined): true | string => {
  if (!name || name.trim() === "") {
    return true;
  }

  return validatePersonName(name);
};

/**
 * @description Validates display names and usernames
 * @param {string} displayName - Display name to validate
 * @returns {true | string} true if valid, translation key of the error if invalid
 * @example
 * validateDisplayName("john_doe") // returns true
 * validateDisplayName("john.doe-123") // returns true
 * validateDisplayName("john doe") // returns a translation key (spaces not allowed)
 * validateDisplayName("john<>doe") // returns a translation key
 */
export const validateDisplayName = (displayName: string): true | string => {
  if (!displayName || displayName.trim() === "") {
    return true; // Display name is optional in most cases
  }

  if (displayName.length > 50) {
    return "validation.display_name.max_length";
  }

  if (hasInjectionRiskChars(displayName)) {
    return "validation.display_name.special_characters";
  }

  if (!DISPLAY_NAME_REGEX.test(displayName)) {
    return "validation.display_name.allowed_characters";
  }

  return true;
};

/**
 * @description Validates company and organization names
 * @param {string} companyName - Company name to validate
 * @param {boolean} required - Whether the field is required
 * @returns {boolean | string} true if valid, error message if invalid
 * @example
 * validateCompanyName("Acme Corp") // returns true
 * validateCompanyName("Acme_Corp-123") // returns true
 * validateCompanyName("Acme{Corp}") // returns error message
 */
export const validateCompanyName = (companyName: string, required: boolean = false): boolean | string => {
  if (!companyName || companyName.trim() === "") {
    return required ? "Company name is required" : true;
  }

  if (companyName.length > 80) {
    return "Company name must be 80 characters or less";
  }

  if (hasInjectionRiskChars(companyName)) {
    return "Company name cannot contain special characters like < > ' \" { } [ ] * ^ ! # %";
  }

  if (!COMPANY_NAME_REGEX.test(companyName)) {
    return "Company name can only contain letters, numbers, spaces, hyphens, and underscores";
  }

  if (!HAS_ALPHANUMERIC_REGEX.test(companyName)) {
    return "Company name must contain at least one letter or number";
  }

  return true;
};

/**
 * @description Validates company and organization names
 * @param {string} workspaceName - Workspace name to validate
 * @param {boolean} required - Whether the field is required
 * @returns {true | string} true if valid, translation key of the error if invalid
 * @example
 * validateWorkspaceName("Acme Corp") // returns true
 * validateWorkspaceName("Acme_Corp-123") // returns true
 * validateWorkspaceName("Acme{Corp}") // returns a translation key
 */
export const validateWorkspaceName = (workspaceName: string, required: boolean = false): true | string => {
  if (!workspaceName || workspaceName.trim() === "") {
    return required ? "validation.workspace_name.required" : true;
  }

  if (workspaceName.length > 80) {
    return "validation.workspace_name.max_length";
  }

  if (hasInjectionRiskChars(workspaceName)) {
    return "validation.workspace_name.special_characters";
  }

  if (!COMPANY_NAME_REGEX.test(workspaceName)) {
    return "validation.workspace_name.allowed_characters";
  }

  if (!HAS_ALPHANUMERIC_REGEX.test(workspaceName)) {
    return "validation.workspace_name.alphanumeric";
  }

  return true;
};

/**
 * @description Validates URL slugs and identifiers
 * @param {string} slug - Slug to validate
 * @returns {true | string} true if valid, translation key of the error if invalid
 * @example
 * validateSlug("my-workspace") // returns true
 * validateSlug("my_workspace_123") // returns true
 * validateSlug("my workspace") // returns a translation key (spaces not allowed)
 */
export const validateSlug = (slug: string): true | string => {
  if (!slug || slug.trim() === "") {
    return "validation.slug.required";
  }

  if (slug.length > 48) {
    return "validation.slug.max_length";
  }

  if (hasInjectionRiskChars(slug)) {
    return "validation.slug.special_characters";
  }

  if (!SLUG_REGEX.test(slug)) {
    return "validation.slug.allowed_characters";
  }

  return true;
};

/**
 * @description Checks if a string contains any injection-risk characters
 * @param {string} input - String to check
 * @returns {boolean} true if injection-risk characters found
 * @example
 * hasInjectionRiskChars("Hello World") // returns false
 * hasInjectionRiskChars("Hello<script>") // returns true
 */
export const hasInjectionRiskChars = (input: string): boolean => {
  const injectionRiskPattern = /[<>'"{}[\]*^!#%]/;
  return injectionRiskPattern.test(input);
};
