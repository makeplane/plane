import { PAGE_NAVIGATION_PANE_TABS_LIST } from "@/components/pages/navigation-pane/tab-panels";

export * from "./root";
export * from "./types";

export const PAGE_NAVIGATION_PANE_WIDTH = 294;

export const PAGE_NAVIGATION_PANE_TABS_QUERY_PARAM = "paneTab";
export const PAGE_NAVIGATION_PANE_VERSION_QUERY_PARAM = "version";

export const PAGE_NAVIGATION_PANE_TAB_KEYS = Object.values(PAGE_NAVIGATION_PANE_TABS_LIST).map((tab) => tab.key);
