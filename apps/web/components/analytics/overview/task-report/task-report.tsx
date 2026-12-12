/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { useEffect, useState } from "react";
import type { ReactNode } from "react";
import { useParams } from "react-router";
// propel
import { Button } from "@makeplane/propel/components/button";
// plane imports
import type { IEstimate } from "@plane/types";
// plane blocks
import { RadarChart as PlaneRadarChart } from "@plane/blocks/charts/radar-chart";
// local imports
import { useAnalyticAccess } from "./use-analytic-access";
// services
import { EstimateService } from "@/services/estimate.service";
import { AnalyticService } from "./analytic.service";
import type { TSpendRow } from "./analytic.service";
import { IssueService } from "@/services/issue/issue.service";
import { ProjectStateService } from "@/services/project/project-state.service";
import { ProjectService } from "@/services/project/project.service";

const projectService = new ProjectService();
const stateService = new ProjectStateService();
const estimateService = new EstimateService();
const analyticService = new AnalyticService();
const issueService = new IssueService();

type TGroup = "backlog" | "unstarted" | "started" | "completed" | "cancelled";

const GROUPS: TGroup[] = ["backlog", "unstarted", "started", "completed", "cancelled"];
const GROUP_META: Record<TGroup, { label: string; color: string }> = {
  backlog: { label: "Backlog", color: "#9ca3af" },
  unstarted: { label: "Unstarted", color: "#3b82f6" },
  started: { label: "Started", color: "#f59e0b" },
  completed: { label: "Completed", color: "#22c55e" },
  cancelled: { label: "Cancelled", color: "#ef4444" },
};
const PRIORITIES = ["urgent", "high", "medium", "low", "none"];
const PRIORITY_COLOR: Record<string, string> = {
  urgent: "#dc2626",
  high: "#f97316",
  medium: "#eab308",
  low: "#60a5fa",
  none: "#9ca3af",
};
const TRACK_STYLE = { background: "rgba(128, 128, 128, 0.15)" };
const SIGN_IN_HINT =
  "Could not load the work items. Check that you are signed in and that the API is reachable, then press Refresh.";

type TStateLite = { id: string; name: string; group: TGroup };
type TPointLite = { id: string; value: string; estimateType: string; key: number };
type TIssueLite = {
  id: string;
  state_id: string | null;
  priority: string | null;
  estimate_point: string | null;
  assignee_ids: string[] | null;
  target_date: string | null;
};
/** One attribute of a project: an active estimate, with the value each work item has in it. */
type TAttributeLite = {
  id: string;
  type: string;
  name: string;
  /** Time unit or currency, shown beside the scale. */
  unit: string;
  points: TPointLite[];
  valueByIssue: Map<string, string>;
};
type TProjectData = {
  id: string;
  name: string;
  states: TStateLite[];
  points: TPointLite[];
  estimateTypes: string[];
  /** Active attributes (at most one per estimate type), in the order they are charted. */
  attributes: TAttributeLite[];
  issues: TIssueLite[];
  /** Actual spend per work item and estimate system; null when the spend feature is off for the workspace. */
  spendRows: TSpendRow[] | null;
};
type TIssuePage = { results?: TIssueLite[]; next_cursor?: string | null; next_page_results?: boolean };

type TBucket = { count: number; estimated: number; points: number };
type TDistribution = { value: string; estimateType: string; count: number; numeric: number | null };
type TStateRow = TBucket & { id: string; name: string; group: TGroup; project: string };
type TProjectRow = {
  id: string;
  name: string;
  total: number;
  completed: number;
  estimated: number;
  points: number;
  systems: string;
};
/** One corner of an attribute radar: a value of the attribute's scale. */
type TInsightAxis = { label: string; count: number; spendTasks: number };
/** One attribute radar: a card per active attribute of the project. */
type TAttributeInsight = {
  type: string;
  name: string;
  unit: string;
  axes: TInsightAxis[];
  unestimated: number;
  /** Spend entries outside the scale: points or categories with no value, or time and cost above the largest value. */
  spendOutside: number;
};
type TProjectInsight = {
  id: string;
  name: string;
  attributes: TAttributeInsight[];
  spendAvailable: boolean;
};

/** Attribute types in the order their radars are shown; a project shows at most four. */
const ATTRIBUTE_ORDER = ["points", "time", "categories", "cost"];
const ATTRIBUTE_LABEL: Record<string, string> = {
  points: "Points",
  time: "Time",
  categories: "Categories",
  cost: "Cost",
};
const MAX_ATTRIBUTES = 4;

type TAnalytics = {
  projects: number;
  insights: TProjectInsight[];
  total: number;
  open: number;
  completed: number;
  estimated: number;
  points: number;
  pointItems: number;
  overdue: number;
  unassigned: number;
  groups: Record<TGroup, TBucket>;
  states: TStateRow[];
  priority: Record<string, number>;
  distribution: TDistribution[];
  projectRows: TProjectRow[];
};

function emptyBucket(): TBucket {
  return { count: 0, estimated: 0, points: 0 };
}

function pct(part: number, whole: number): number {
  return whole > 0 ? Math.round((part / whole) * 100) : 0;
}

function formatNumber(value: number): string {
  return Number.isInteger(value)
    ? value.toLocaleString()
    : value.toLocaleString(undefined, { maximumFractionDigits: 1 });
}

function todayISO(): string {
  const now = new Date();
  const month = String(now.getMonth() + 1).padStart(2, "0");
  const day = String(now.getDate()).padStart(2, "0");
  return `${now.getFullYear()}-${month}-${day}`;
}

/** Reads every page of a project's work items (the list endpoint is cursor-paginated). */
async function fetchAllIssues(workspaceSlug: string, projectId: string): Promise<TIssueLite[]> {
  const all: TIssueLite[] = [];
  let cursor: string | undefined;
  for (let page = 0; page < 50; page++) {
    // Pages must be read in order, because each cursor comes from the previous response.
    // oxlint-disable-next-line no-await-in-loop
    const response = (await issueService.getIssuesWithParams(workspaceSlug, projectId, {
      per_page: 1000,
      ...(cursor ? { cursor } : {}),
    })) as unknown as TIssuePage | TIssueLite[];
    if (Array.isArray(response)) {
      all.push(...response);
      break;
    }
    all.push(...(response.results ?? []));
    if (!response.next_page_results || !response.next_cursor) break;
    cursor = response.next_cursor;
  }
  return all;
}

/**
 * The project's active attributes, one per estimate type, in chart order. The primary estimate keeps
 * each work item's value on the work item; every other estimate's values come from the values list.
 */
function buildAttributes(
  estimates: IEstimate[],
  primaryEstimateId: string | null,
  issues: TIssueLite[],
  valueRows: { issue_id: string; estimate_id: string; estimate_point_id: string }[]
): TAttributeLite[] {
  const rank = (type: string | undefined) => {
    const index = ATTRIBUTE_ORDER.indexOf(type ?? "");
    return index === -1 ? ATTRIBUTE_ORDER.length : index;
  };
  return (
    estimates
      .filter((estimate) => estimate.last_used)
      // oxlint-disable-next-line no-array-sort -- sorts a copy; toSorted is not in this lib
      .sort((a, b) => rank(a.type) - rank(b.type))
      .slice(0, MAX_ATTRIBUTES)
      .map((estimate) => {
        const valueByIssue = new Map<string, string>();
        if (estimate.id === primaryEstimateId) {
          for (const issue of issues) {
            if (issue.estimate_point) valueByIssue.set(issue.id, issue.estimate_point);
          }
        } else {
          for (const row of valueRows) {
            if (row.estimate_id === estimate.id) valueByIssue.set(row.issue_id, row.estimate_point_id);
          }
        }
        return {
          id: estimate.id ?? "",
          type: estimate.type ?? "",
          name: estimate.name ?? "",
          unit: estimate.time_unit || estimate.currency || "",
          points: (estimate.points ?? [])
            .map((point) => ({
              id: point.id ?? "",
              value: point.value ?? "",
              estimateType: estimate.type ?? "",
              key: point.key ?? 0,
            }))
            // oxlint-disable-next-line no-array-sort -- sorts a copy; toSorted is not in this lib
            .sort((a, b) => a.key - b.key),
          valueByIssue,
        };
      })
  );
}

async function loadWorkspace(workspaceSlug: string): Promise<TAnalytics> {
  const projects = (await projectService.getProjects(workspaceSlug)) ?? [];
  const projectData: TProjectData[] = await Promise.all(
    projects.map(async (project) => {
      const projectId = project.id ?? "";
      const [states, estimates, issues, spendRows, valueRows] = await Promise.all([
        stateService.getStates(workspaceSlug, projectId).catch(() => []),
        estimateService.fetchProjectEstimates(workspaceSlug, projectId).catch(() => undefined),
        fetchAllIssues(workspaceSlug, projectId),
        analyticService.spendValues(workspaceSlug, projectId).catch(() => null),
        analyticService.estimateValues(workspaceSlug, projectId).catch(() => []),
      ]);
      const estimateList = estimates ?? [];
      const attributes = buildAttributes(estimateList, project.estimate ?? null, issues, valueRows);
      return {
        id: projectId,
        name: project.name ?? "Untitled project",
        states: (states ?? []).map((state) => ({
          id: state.id ?? "",
          name: state.name ?? "",
          group: state.group as TGroup,
        })),
        points: estimateList.flatMap((estimate) =>
          (estimate.points ?? []).map((point) => ({
            id: point.id ?? "",
            value: point.value ?? "",
            estimateType: estimate.type ?? "",
            key: point.key ?? 0,
          }))
        ),
        estimateTypes: [...new Set(estimateList.map((estimate) => estimate.type ?? "").filter(Boolean))],
        attributes,
        issues,
        spendRows,
      };
    })
  );
  return analyse(projectData, todayISO());
}

/** Turns the raw project data into the numbers the page shows. Only the "points" estimate system is summed. */
function analyse(projects: TProjectData[], today: string): TAnalytics {
  const groups = Object.fromEntries(GROUPS.map((group) => [group, emptyBucket()])) as Record<TGroup, TBucket>;
  const priority: Record<string, number> = {};
  const distribution = new Map<string, TDistribution>();
  const stateRows: TStateRow[] = [];
  const projectRows: TProjectRow[] = [];
  const projectInsights: TProjectInsight[] = [];
  const result = {
    total: 0,
    completed: 0,
    estimated: 0,
    points: 0,
    pointItems: 0,
    overdue: 0,
    unassigned: 0,
  };

  for (const project of projects) {
    const pointsById = new Map(project.points.map((point) => [point.id, point]));
    const statesById = new Map(project.states.map((state) => [state.id, state]));
    const stateBuckets = new Map<string, TStateRow>(
      project.states.map((state) => [
        state.id,
        { id: state.id, name: state.name, group: state.group, project: project.name, ...emptyBucket() },
      ])
    );
    const row = { total: 0, completed: 0, estimated: 0, points: 0 };

    for (const issue of project.issues) {
      const state = issue.state_id ? statesById.get(issue.state_id) : undefined;
      const point = issue.estimate_point ? pointsById.get(issue.estimate_point) : undefined;
      const numeric = point && point.estimateType === "points" ? Number(point.value) : Number.NaN;
      const hasNumeric = Number.isFinite(numeric);
      const group = state?.group;

      result.total++;
      row.total++;
      if (point) {
        result.estimated++;
        row.estimated++;
      }
      if (hasNumeric) {
        result.points += numeric;
        result.pointItems++;
        row.points += numeric;
      }
      if (group === "completed") {
        result.completed++;
        row.completed++;
      }
      if (group && group !== "completed" && group !== "cancelled") {
        if (state && issue.target_date && issue.target_date < today) result.overdue++;
      }
      if (!issue.assignee_ids?.length) result.unassigned++;

      const key = issue.priority ?? "none";
      priority[key] = (priority[key] ?? 0) + 1;

      if (group) {
        const bucket = groups[group];
        bucket.count++;
        if (point) bucket.estimated++;
        if (hasNumeric) bucket.points += numeric;
      }
      if (state) {
        const stateRow = stateBuckets.get(state.id);
        if (stateRow) {
          stateRow.count++;
          if (point) stateRow.estimated++;
          if (hasNumeric) stateRow.points += numeric;
        }
      }
      if (point) {
        const distKey = `${point.estimateType}|${point.value}`;
        const entry = distribution.get(distKey) ?? {
          value: point.value,
          estimateType: point.estimateType,
          count: 0,
          numeric: hasNumeric ? numeric : null,
        };
        entry.count++;
        distribution.set(distKey, entry);
      }
    }

    stateRows.push(...stateBuckets.values());
    projectInsights.push(buildInsight(project));
    projectRows.push({
      id: project.id,
      name: project.name,
      total: row.total,
      completed: row.completed,
      estimated: row.estimated,
      points: row.points,
      systems: project.estimateTypes.join(", ") || "none",
    });
  }

  const open = GROUPS.filter((g) => g !== "completed" && g !== "cancelled").reduce(
    (sum, g) => sum + groups[g].count,
    0
  );
  // oxlint-disable-next-line no-array-sort -- sorts a copy; toSorted is not in this lib
  const sortedDistribution = [...distribution.values()].sort((a, b) => {
    if (a.numeric !== null && b.numeric !== null) return a.numeric - b.numeric;
    return b.count - a.count;
  });
  const groupOrder = (group: TGroup) => GROUPS.indexOf(group);
  // oxlint-disable-next-line no-array-sort -- sorts a copy; toSorted is not in this lib
  const sortedStates = [...stateRows].sort((a, b) => groupOrder(a.group) - groupOrder(b.group) || b.count - a.count);

  return {
    projects: projects.length,
    insights: projectInsights,
    total: result.total,
    open,
    completed: result.completed,
    estimated: result.estimated,
    points: result.points,
    pointItems: result.pointItems,
    overdue: result.overdue,
    unassigned: result.unassigned,
    groups,
    states: sortedStates,
    priority,
    distribution: sortedDistribution,
    projectRows,
  };
}

/**
 * Attribute insights for one project: one radar per active attribute (at most four). Each radar has a
 * corner per value of that attribute's scale, in scale order. Both series count tasks: Estimate is every
 * task on the value, Spend is the tasks whose spend for this attribute lands on the value.
 */
function buildInsight(project: TProjectData): TProjectInsight {
  return {
    id: project.id,
    name: project.name,
    spendAvailable: project.spendRows !== null,
    attributes: project.attributes.map((attribute) => {
      const scaleIds = new Set(attribute.points.map((point) => point.id));
      const counts = new Map<string, number>();
      const spendTasks = new Map<string, number>();
      let unestimated = 0;
      for (const issue of project.issues) {
        const pointId = attribute.valueByIssue.get(issue.id);
        if (!pointId) {
          unestimated++;
          continue;
        }
        if (!scaleIds.has(pointId)) continue;
        counts.set(pointId, (counts.get(pointId) ?? 0) + 1);
      }

      // Spend of this attribute, one row per work item. Points and categories name a scale value.
      // Time and cost give an amount, which is rounded up to the smallest scale value that is at least
      // that amount; an amount above the largest value stays outside the scale.
      const isAmount = attribute.type === "time" || attribute.type === "cost";
      const roundUp = (amount: number): string | undefined => {
        let best: { id: string; value: number } | undefined;
        for (const point of attribute.points) {
          const value = Number(point.value);
          if (!Number.isFinite(value) || value < amount - 1e-9) continue;
          if (!best || value < best.value) best = { id: point.id, value };
        }
        return best?.id;
      };
      let spendOutside = 0;
      for (const row of project.spendRows ?? []) {
        if (row.estimate_id !== attribute.id) continue;
        let pointId: string | undefined;
        if (isAmount) {
          const amount = Number(row.amount);
          pointId = row.amount !== null && Number.isFinite(amount) ? roundUp(amount) : undefined;
        } else {
          pointId = row.estimate_point_id ?? undefined;
        }
        if (pointId && scaleIds.has(pointId)) {
          spendTasks.set(pointId, (spendTasks.get(pointId) ?? 0) + 1);
        } else {
          spendOutside++;
        }
      }

      return {
        type: attribute.type,
        name: attribute.name,
        unit: attribute.unit,
        axes: attribute.points.map((point) => ({
          label: point.value,
          count: counts.get(point.id) ?? 0,
          spendTasks: spendTasks.get(point.id) ?? 0,
        })),
        unestimated,
        spendOutside,
      };
    }),
  };
}

const ESTIMATE_COLOR = "var(--text-color-accent-primary)";
const SPEND_COLOR = "#f59e0b";

/**
 * One radar for one attribute. Both series are task counts, so they share one scale: Estimate is every
 * task on the value, Spend is the tasks whose spend for this attribute lands on it.
 */
function AttributeRadar({ attribute, spendAvailable }: { attribute: TAttributeInsight; spendAvailable: boolean }) {
  const data = attribute.axes.map((axis) => ({
    key: axis.label,
    name: axis.label,
    estimate: axis.count,
    spend: spendAvailable ? axis.spendTasks : 0,
  }));
  const title = ATTRIBUTE_LABEL[attribute.type] ?? attribute.type;

  return (
    <div className="flex min-w-0 flex-col gap-4 rounded-lg border border-subtle p-4">
      <div className="flex flex-wrap items-baseline justify-between gap-2">
        <h3 className="text-sm font-semibold text-primary">{title}</h3>
        <span className="text-xs text-secondary">
          {attribute.name}
          {attribute.unit ? ` · ${attribute.unit}` : ""}
        </span>
      </div>
      {attribute.axes.length < 3 ? (
        <p className="text-sm text-secondary">A radar needs at least 3 values on the scale.</p>
      ) : (
        <>
          <div className="text-xs flex flex-wrap items-center gap-4 text-secondary">
            <span className="flex items-center gap-2">
              <span className="inline-block size-2.5 rounded-full" style={{ backgroundColor: ESTIMATE_COLOR }} />
              Estimate (tasks)
            </span>
            <span className="flex items-center gap-2">
              <span className="inline-block size-2.5 rounded-full" style={{ backgroundColor: SPEND_COLOR }} />
              Spend (tasks)
            </span>
          </div>
          <PlaneRadarChart
            className="h-[320px] w-full"
            data={data}
            dataKey="key"
            radars={[
              {
                key: "estimate",
                name: "Estimate (tasks)",
                fill: ESTIMATE_COLOR,
                stroke: ESTIMATE_COLOR,
                fillOpacity: 0.25,
                dot: { r: 4, fillOpacity: 1 },
              },
              {
                key: "spend",
                name: "Spend (tasks)",
                fill: SPEND_COLOR,
                stroke: SPEND_COLOR,
                fillOpacity: 0.25,
                dot: { r: 4, fillOpacity: 1 },
              },
            ]}
            margin={{ top: 10, right: 60, bottom: 10, left: 60 }}
            showTooltip
            angleAxis={{ key: "name" }}
          />
        </>
      )}
      {attribute.unestimated > 0 && (
        <p className="text-xs text-tertiary">{formatNumber(attribute.unestimated)} items have no value here.</p>
      )}
      {attribute.spendOutside > 0 && (
        <p className="text-xs text-tertiary">
          {formatNumber(attribute.spendOutside)} spend entries are outside this scale.
        </p>
      )}
      {!spendAvailable && <p className="text-xs text-tertiary">Spend is off for this workspace, so spend is zero.</p>}
    </div>
  );
}

function StatTile({ label, value, hint }: { label: string; value: string; hint: string }) {
  return (
    <div className="rounded-lg border border-subtle bg-surface-1 p-4">
      <div className="text-xs text-secondary">{label}</div>
      <div className="text-2xl mt-1 font-semibold text-primary">{value}</div>
      <div className="text-xs mt-1 text-tertiary">{hint}</div>
    </div>
  );
}

function Section({ title, children }: { title: string; children: ReactNode }) {
  return (
    <section className="rounded-lg border border-subtle bg-surface-1 p-5">
      <h2 className="text-base mb-4 font-semibold text-primary">{title}</h2>
      {children}
    </section>
  );
}

function BarRow({
  label,
  value,
  max,
  color,
  suffix,
}: {
  label: string;
  value: number;
  max: number;
  color: string;
  suffix?: string;
}) {
  const width = max > 0 ? (value / max) * 100 : 0;
  return (
    <div className="text-sm grid grid-cols-[10rem_1fr_6rem] items-center gap-3">
      <span className="truncate text-primary">{label}</span>
      <div className="h-2.5 overflow-hidden rounded-full" style={TRACK_STYLE}>
        <div className="h-full rounded-full" style={{ width: `${width}%`, backgroundColor: color }} />
      </div>
      <span className="text-right text-secondary tabular-nums">
        {formatNumber(value)}
        {suffix ?? ""}
      </span>
    </div>
  );
}

/** One table row: `cells` is keyed by the column header, so every cell has a stable React key. */
type TTableRow = { key: string; cells: Record<string, ReactNode> };

function Table({ headers, rows }: { headers: string[]; rows: TTableRow[] }) {
  return (
    <div className="overflow-x-auto">
      <table className="text-sm w-full text-left">
        <thead>
          <tr className="text-xs border-b border-subtle text-secondary">
            {headers.map((header, index) => (
              <th key={header} className={`py-2 pr-4 font-medium ${index > 0 ? "text-right" : ""}`}>
                {header}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {rows.map((row) => (
            <tr key={row.key} className="border-b border-subtle last:border-0">
              {headers.map((header, index) => (
                <td key={header} className={`py-2 pr-4 text-primary tabular-nums ${index > 0 ? "text-right" : ""}`}>
                  {row.cells[header]}
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

/**
 * Task report: a status report for the work items of the current workspace, focused on counts,
 * states and estimates, shown in the Overview tab of Analytics. It reads the same API the app uses,
 * so it shows what the signed-in user can see.
 */
export function TaskReport() {
  const { workspaceSlug } = useParams();
  const { isLoading: accessLoading, allowed } = useAnalyticAccess(workspaceSlug);
  const [reloadKey, setReloadKey] = useState(0);
  const [data, setData] = useState<TAnalytics | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [loadedAt, setLoadedAt] = useState<Date | null>(null);
  const [insightProjectId, setInsightProjectId] = useState("");

  useEffect(() => {
    if (!workspaceSlug || allowed !== true) return;
    let cancelled = false;
    const load = async () => {
      setLoading(true);
      setError(null);
      try {
        const result = await loadWorkspace(workspaceSlug);
        if (cancelled) return;
        setData(result);
        setLoadedAt(new Date());
      } catch {
        if (!cancelled) {
          setData(null);
          setError(SIGN_IN_HINT);
        }
      } finally {
        if (!cancelled) setLoading(false);
      }
    };
    void load();
    return () => {
      cancelled = true;
    };
  }, [workspaceSlug, reloadKey, allowed]);

  const maxPriority = data ? Math.max(0, ...PRIORITIES.map((p) => data.priority[p] ?? 0)) : 0;
  const maxDistribution = data ? Math.max(0, ...data.distribution.map((d) => d.count)) : 0;
  const insight =
    data?.insights.find((item) => item.id === insightProjectId) ??
    data?.insights.find((item) => item.attributes.length > 0) ??
    data?.insights[0];

  // The section is hidden while the flag is switched off for the workspace.
  if (allowed === false) return null;
  if (accessLoading || allowed === undefined) {
    return <div className="text-sm text-secondary">Loading...</div>;
  }

  return (
    <section className="flex flex-col gap-6">
      <div className="flex flex-col gap-6">
        <header className="flex flex-wrap items-end justify-between gap-4">
          <div>
            <h1 className="text-h6-medium text-primary">Task report</h1>
            <p className="text-sm text-secondary">
              Work item status and estimates for this workspace.
              {loadedAt ? ` Loaded at ${loadedAt.toLocaleTimeString()}.` : ""}
            </p>
          </div>
          <Button
            label={loading ? "Loading..." : "Refresh"}
            variant="secondary"
            size="md"
            onClick={() => setReloadKey((key) => key + 1)}
            disabled={loading || !workspaceSlug}
            stretch="auto"
          />
        </header>

        {error && (
          <div className="text-sm rounded-lg border border-subtle bg-surface-1 p-4 text-danger-primary">{error}</div>
        )}

        {data && (
          <>
            <div className="grid grid-cols-2 gap-3 md:grid-cols-4">
              <StatTile label="Work items" value={formatNumber(data.total)} hint={`${data.projects} projects`} />
              <StatTile
                label="Open"
                value={formatNumber(data.open)}
                hint={`${pct(data.open, data.total)}% of all items`}
              />
              <StatTile
                label="Completed"
                value={formatNumber(data.completed)}
                hint={`${pct(data.completed, data.total)}% of all items`}
              />
              <StatTile
                label="Estimated"
                value={`${pct(data.estimated, data.total)}%`}
                hint={`${formatNumber(data.estimated)} of ${formatNumber(data.total)} items`}
              />
              <StatTile
                label="Total points"
                value={formatNumber(data.points)}
                hint={`${formatNumber(data.pointItems)} items with a points estimate`}
              />
              <StatTile
                label="Average points per item"
                value={data.pointItems > 0 ? formatNumber(data.points / data.pointItems) : "-"}
                hint="Over points-estimated items"
              />
              <StatTile label="Overdue" value={formatNumber(data.overdue)} hint="Open items past their target date" />
              <StatTile
                label="Unassigned"
                value={formatNumber(data.unassigned)}
                hint={`${pct(data.unassigned, data.total)}% of all items`}
              />
            </div>

            <Section title="Status">
              <div className="mb-4 flex h-4 overflow-hidden rounded-full" style={TRACK_STYLE}>
                {GROUPS.map((group) => (
                  <div
                    key={group}
                    title={`${GROUP_META[group].label}: ${data.groups[group].count}`}
                    style={{
                      width: `${pct(data.groups[group].count, data.total)}%`,
                      backgroundColor: GROUP_META[group].color,
                    }}
                  />
                ))}
              </div>
              <Table
                headers={["Status group", "Items", "Share", "Estimated", "Points"]}
                rows={GROUPS.map((group) => ({
                  key: group,
                  cells: {
                    "Status group": (
                      <span className="flex items-center gap-2">
                        <span
                          className="inline-block size-2.5 rounded-full"
                          style={{ backgroundColor: GROUP_META[group].color }}
                        />
                        {GROUP_META[group].label}
                      </span>
                    ),
                    Items: formatNumber(data.groups[group].count),
                    Share: `${pct(data.groups[group].count, data.total)}%`,
                    Estimated: `${pct(data.groups[group].estimated, data.groups[group].count)}%`,
                    Points: formatNumber(data.groups[group].points),
                  },
                }))}
              />
            </Section>

            <Section title="States">
              <Table
                headers={["State", "Project", "Group", "Items", "Estimated", "Points"]}
                rows={data.states.map((state) => ({
                  key: state.id,
                  cells: {
                    State: state.name,
                    Project: state.project,
                    Group: GROUP_META[state.group].label,
                    Items: formatNumber(state.count),
                    Estimated: `${pct(state.estimated, state.count)}%`,
                    Points: formatNumber(state.points),
                  },
                }))}
              />
            </Section>

            <div className="grid gap-6 md:grid-cols-2">
              <Section title="Estimates">
                {data.distribution.length === 0 ? (
                  <p className="text-sm text-secondary">No work item has an estimate yet.</p>
                ) : (
                  <div className="flex flex-col gap-2">
                    {data.distribution.map((entry) => (
                      <BarRow
                        key={`${entry.estimateType}|${entry.value}`}
                        label={`${entry.value} (${entry.estimateType || "estimate"})`}
                        value={entry.count}
                        max={maxDistribution}
                        color="#6366f1"
                        suffix=" items"
                      />
                    ))}
                    <BarRow
                      label="Not estimated"
                      value={data.total - data.estimated}
                      max={maxDistribution}
                      color="#9ca3af"
                      suffix=" items"
                    />
                  </div>
                )}
              </Section>

              <Section title="Priority">
                <div className="flex flex-col gap-2">
                  {PRIORITIES.map((priority) => (
                    <BarRow
                      key={priority}
                      label={priority.charAt(0).toUpperCase() + priority.slice(1)}
                      value={data.priority[priority] ?? 0}
                      max={maxPriority}
                      color={PRIORITY_COLOR[priority]}
                    />
                  ))}
                </div>
              </Section>
            </div>

            <Section title="Attribute insights">
              {data.insights.length === 0 ? (
                <p className="text-sm text-secondary">No projects in this workspace.</p>
              ) : (
                <>
                  <div className="mb-4 flex flex-wrap items-center gap-3">
                    <select
                      className="text-sm rounded-md border border-subtle bg-surface-1 px-3 py-2 text-primary"
                      value={insight?.id ?? ""}
                      onChange={(event) => setInsightProjectId(event.target.value)}
                    >
                      {data.insights.map((item) => (
                        <option key={item.id} value={item.id}>
                          {item.name}
                        </option>
                      ))}
                    </select>
                    <span className="text-xs text-secondary">
                      One radar per attribute of this project (at most {MAX_ATTRIBUTES}). Each corner is one value on
                      its scale.
                    </span>
                  </div>
                  {insight && insight.attributes.length > 0 ? (
                    <div className="grid gap-6 md:grid-cols-2">
                      {insight.attributes.map((attribute) => (
                        <AttributeRadar
                          key={attribute.type}
                          attribute={attribute}
                          spendAvailable={insight.spendAvailable}
                        />
                      ))}
                    </div>
                  ) : (
                    <p className="text-sm text-secondary">This project has no attribute to chart.</p>
                  )}
                </>
              )}
            </Section>

            <Section title="Projects">
              <Table
                headers={["Project", "Items", "Completed", "Estimated", "Points", "Estimate systems"]}
                rows={data.projectRows.map((row) => ({
                  key: row.id,
                  cells: {
                    Project: row.name,
                    Items: formatNumber(row.total),
                    Completed: `${pct(row.completed, row.total)}%`,
                    Estimated: `${pct(row.estimated, row.total)}%`,
                    Points: formatNumber(row.points),
                    "Estimate systems": row.systems,
                  },
                }))}
              />
            </Section>
          </>
        )}
      </div>
    </section>
  );
}
