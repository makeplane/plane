/**
 * Translated messages for the state-rollup refusals the API returns when a manual move would leave
 * open sub-work. The message follows the user's UI language instead of the server's English text.
 */
import { i18nInstance } from "@plane/i18n";

// Mirrors ERROR_CODES in apps/api/plane/utils/error_codes.py.
const ISSUE_OPEN_SUB_ITEMS_ERROR_CODE = 4109;
const MODULE_OPEN_WORK_ERROR_CODE = 4110;

const MESSAGE_KEY_BY_CODE: Record<number, string> = {
  [ISSUE_OPEN_SUB_ITEMS_ERROR_CODE]: "issue.states.open_sub_items.error.message",
  [MODULE_OPEN_WORK_ERROR_CODE]: "module.errors.open_work.message",
};

/**
 * Returns the translated message when the error body carries a state-rollup code, else undefined.
 * Accepts the bare response body the stores rethrow, or an Axios-style error wrapping it.
 */
export const getStateRollupErrorMessage = (error: unknown): string | undefined => {
  const wrapped = (error as { response?: { data?: unknown } } | null)?.response?.data;
  const body = (wrapped ?? error) as { error_code?: unknown } | null;
  if (!body || typeof body !== "object" || body.error_code === undefined) return undefined;

  const codes = Array.isArray(body.error_code) ? body.error_code : [body.error_code];
  for (const code of codes) {
    const key = MESSAGE_KEY_BY_CODE[Number(code)];
    if (key) return i18nInstance.t(key);
  }
  return undefined;
};
