import { LUCIDE_ICONS_LIST } from "./lucide-icons";

/**
 * A random icon name from {@link LUCIDE_ICONS_LIST} — the seed for a newly created entity's logo,
 * so a work item type or collection has a glyph before anyone picks one.
 *
 * It lived in the retired UI package, and its only input is the picker's own icon list,
 * should not grow one for a package slated for deletion. Import it from
 * does not pull the picker's React modules into its bundle.
 */
export const getRandomIconName = (): string =>
  LUCIDE_ICONS_LIST[Math.floor(Math.random() * LUCIDE_ICONS_LIST.length)].name;
