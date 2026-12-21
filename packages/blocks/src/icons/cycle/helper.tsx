export type CycleGroup = "current" | "upcoming" | "completed" | "draft";

/** @deprecated Use CycleGroup instead. */
export type TCycleGroups = CycleGroup;

export const CYCLE_GROUP_COLORS: {
  [key in CycleGroup]: string;
} = {
  current: "#F59E0B",
  upcoming: "#3F76FF",
  completed: "#16A34A",
  draft: "#525252",
};

export const CYCLE_GROUP_I18N_LABELS: {
  [key in CycleGroup]: string;
} = {
  current: "current",
  upcoming: "common.upcoming",
  completed: "common.completed",
  draft: "project_cycles.status.draft",
};
