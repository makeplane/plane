/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { useState } from "react";
// propel
import { Avatar } from "@makeplane/propel/components/avatar";
import { AvatarGroup } from "@makeplane/propel/components/avatar-group";
import { Icon } from "@makeplane/propel/components/icon";
import { List, ListItem, ListItemButton, ListItemCounter, ListSection } from "@makeplane/propel/components/list";
import { Pagination } from "@makeplane/propel/components/pagination";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@makeplane/propel/components/table";
import { WorkspaceAvatar } from "@makeplane/propel/components/workspace-avatar";
import { FolderOutline, SettingsOutline } from "@makeplane/propel/icons";
// plane
import { ActivityCommentCard, ActivityTimelineItem } from "@plane/blocks/activity";
import { AreaChart } from "@plane/blocks/charts/area-chart";
import { BarChart } from "@plane/blocks/charts/bar-chart";
import { LineChart } from "@plane/blocks/charts/line-chart";
import { PieChart } from "@plane/blocks/charts/pie-chart";
import { RadarChart } from "@plane/blocks/charts/radar-chart";
import { TreeMapChart } from "@plane/blocks/charts/tree-map";
import { Card } from "@plane/blocks/card";
import { CommentBox } from "@plane/blocks/comment-box";
import { EmptyState, EmptyStateCompact, EmptyStateDetailed } from "@plane/blocks/empty-state";
import { VirtualList, VirtualListSkeleton } from "@plane/blocks/virtual-list";
import { WorkItemPropertyCountChip } from "@plane/blocks/work-item-properties";
// local
import { DSComponent, DSGroup, DSVariant } from "../shared";

const PEOPLE = ["Ada Lovelace", "Grace Hopper", "Linus Torvalds", "Margaret Hamilton", "Alan Turing"];

const CHART_DATA = [
  { month: "Jan", done: 12, open: 8, blocked: 2 },
  { month: "Feb", done: 18, open: 10, blocked: 3 },
  { month: "Mar", done: 14, open: 12, blocked: 1 },
  { month: "Apr", done: 22, open: 7, blocked: 4 },
  { month: "May", done: 28, open: 9, blocked: 2 },
];

const PIE_DATA = [
  { state: "Done", count: 42 },
  { state: "In progress", count: 27 },
  { state: "Todo", count: 31 },
];

export function DataGroup() {
  const [page, setPage] = useState(1);
  const [comment, setComment] = useState("");

  return (
    <DSGroup
      id="data"
      title="Data display & charts"
      description="Avatars, lists, tables, cards, empty states, activity timelines, comment boxes, virtualised lists and the chart family."
    >
      <DSComponent
        name="Avatar"
        importPath="@makeplane/propel/components/avatar"
        description="User avatar with an image, a fallback initial and an optional tooltip."
      >
        <DSVariant label="sizes">
          <Avatar size="2xs" fallback="AL" alt="Ada Lovelace" tooltip="Ada Lovelace" />
          <Avatar size="xs" fallback="GH" alt="Grace Hopper" />
          <Avatar size="sm" fallback="LT" alt="Linus Torvalds" />
          <Avatar size="md" fallback="MH" alt="Margaret Hamilton" />
          <Avatar size="lg" fallback="AT" alt="Alan Turing" />
        </DSVariant>
      </DSComponent>

      <DSComponent
        name="AvatarGroup"
        importPath="@makeplane/propel/components/avatar-group"
        description="Overlapping avatars with an overflow count when there are more than max."
      >
        <DSVariant label="max 3">
          <AvatarGroup size="sm" max={3} total={PEOPLE.length} label="Assignees">
            {PEOPLE.map((name) => (
              <Avatar key={name} size="sm" fallback={name.slice(0, 2).toUpperCase()} alt={name} />
            ))}
          </AvatarGroup>
        </DSVariant>
      </DSComponent>

      <DSComponent
        name="WorkspaceAvatar"
        importPath="@makeplane/propel/components/workspace-avatar"
        description="Square avatar for workspaces and projects, with an initial fallback."
      >
        <DSVariant label="sizes">
          <WorkspaceAvatar size="sm" fallback="P" alt="Projia" />
          <WorkspaceAvatar size="md" fallback="D" alt="Design" />
          <WorkspaceAvatar size="lg" fallback="S" alt="Sandbox" />
        </DSVariant>
      </DSComponent>

      <DSComponent
        name="List / ListItem / ListSection"
        importPath="@makeplane/propel/components/list"
        description="Vertical list of rows with optional counters, sections and disclosure."
      >
        <DSVariant label="rows">
          <div className="w-full">
            <List>
              <ListItem>
                <ListItemButton label="Design System" startIcon={<Icon icon={FolderOutline} />} />
              </ListItem>
              <ListItem>
                <ListItemButton label="Settings" startIcon={<Icon icon={SettingsOutline} />} />
              </ListItem>
            </List>
          </div>
        </DSVariant>
        <DSVariant label="counter">
          <ListItemCounter>12</ListItemCounter>
        </DSVariant>
        <DSVariant label="section">
          <div className="w-full">
            <ListSection label="Projects">
              <List>
                <ListItem>
                  <ListItemButton label="Web" />
                </ListItem>
              </List>
            </ListSection>
          </div>
        </DSVariant>
      </DSComponent>

      <DSComponent
        name="Table"
        importPath="@makeplane/propel/components/table"
        description="Data table with sticky header, sortable heads and row-level cells. Use the variant that matches density."
        wide
      >
        <Table variant="table" aria-label="Work items">
          <TableHeader>
            <TableRow>
              <TableHead>Key</TableHead>
              <TableHead>Title</TableHead>
              <TableHead>Assignee</TableHead>
              <TableHead>State</TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            {[
              ["PLANE-1", "Set up the design system", "Ada Lovelace", "Done"],
              ["PLANE-2", "Document tokens", "Grace Hopper", "In progress"],
            ].map((row) => (
              <TableRow key={row[0]}>
                {row.map((cell) => (
                  <TableCell key={cell}>{cell}</TableCell>
                ))}
              </TableRow>
            ))}
          </TableBody>
        </Table>
        <Pagination page={page} pageCount={4} onPageChange={setPage} />
      </DSComponent>

      <DSComponent
        name="Card"
        importPath="@plane/blocks/card"
        description="Surface container with optional shadow, spacing and direction."
      >
        <DSVariant label="variant">
          <Card variant="without-shadow" spacing="sm" direction="column">
            <span className="text-13 text-secondary">Without shadow</span>
          </Card>
          <Card variant="with-shadow" spacing="lg" direction="row">
            <span className="text-13 text-secondary">With shadow</span>
          </Card>
        </DSVariant>
      </DSComponent>

      <DSComponent
        name="EmptyState"
        importPath="@plane/blocks/empty-state"
        description="Full-area empty state with an illustration, copy and actions. The compact and detailed variants trim the layout."
        wide
      >
        <DSVariant label="full">
          <div className="w-full">
            <EmptyState
              assetKey="work-item"
              title="No work items yet"
              description="Create the first work item to start planning."
              actions={[{ label: "Create work item", variant: "primary", onClick: () => {} }]}
            />
          </div>
        </DSVariant>
        <DSVariant label="compact">
          <EmptyStateCompact title="Nothing here" description="Try a different filter." />
        </DSVariant>
        <DSVariant label="detailed">
          <EmptyStateDetailed title="No cycles" description="Cycles time-box work into sprints." />
        </DSVariant>
      </DSComponent>

      <DSComponent
        name="ActivityTimelineItem / ActivityCommentCard"
        importPath="@plane/blocks/activity"
        description="Timeline row for an activity entry, and the comment card shown inside a timeline."
        wide
      >
        <DSVariant label="timeline">
          <div className="w-full">
            <ActivityTimelineItem
              icon={<Icon icon={SettingsOutline} />}
              actor={<span className="text-13 font-medium text-primary">Ada Lovelace</span>}
              timestamp="2 hours ago"
            >
              <span className="text-13 text-secondary">changed the state to Done</span>
            </ActivityTimelineItem>
          </div>
        </DSVariant>
        <DSVariant label="comment card">
          <ActivityCommentCard
            avatar={<Avatar size="sm" fallback="AL" alt="Ada Lovelace" />}
            header={<span className="text-13 font-medium text-primary">Ada Lovelace · Today, 10:24</span>}
            icon={<Icon icon={SettingsOutline} />}
          >
            <p className="text-13 text-secondary">Looks good. Ship it.</p>
          </ActivityCommentCard>
        </DSVariant>
      </DSComponent>

      <DSComponent
        name="CommentBox"
        importPath="@plane/blocks/comment-box"
        description="Composer for comments: an editor slot, optional toolbar and a submit action that is gated by canSubmit."
      >
        <DSVariant label="states">
          <div className="w-full">
            <CommentBox
              editor={
                <textarea
                  aria-label="Comment"
                  value={comment}
                  onChange={(event) => setComment(event.target.value)}
                  placeholder="Add a comment…"
                  className="min-h-16 w-full resize-none bg-transparent text-13 text-primary outline-none"
                />
              }
              submitLabel="Comment"
              onSubmit={() => setComment("")}
              canSubmit={comment.length > 0}
            />
          </div>
        </DSVariant>
      </DSComponent>

      <DSComponent
        name="WorkItemPropertyCountChip"
        importPath="@plane/blocks/work-item-properties"
        description="Count chip for the number of hidden properties in a work item property bar."
      >
        <DSVariant label="count">
          <WorkItemPropertyCountChip count={3} icon={<Icon icon={SettingsOutline} />} label="Hidden properties" />
        </DSVariant>
      </DSComponent>

      <DSComponent
        name="VirtualList / VirtualListSkeleton"
        importPath="@plane/blocks/virtual-list"
        description="Windowed list that only mounts visible rows. VirtualListSkeleton is its loading placeholder."
      >
        <DSVariant label="virtual">
          <div className="h-48 w-full overflow-auto rounded-md border border-subtle">
            <VirtualList count={500} estimateSize={32}>
              {(virtualItem) => (
                <div
                  key={virtualItem.key}
                  className="px-3 py-1.5 text-13 text-secondary"
                  style={{
                    position: "absolute",
                    top: 0,
                    left: 0,
                    width: "100%",
                    transform: `translateY(${virtualItem.start}px)`,
                  }}
                >
                  Row {virtualItem.index + 1}
                </div>
              )}
            </VirtualList>
          </div>
        </DSVariant>
        <DSVariant label="skeleton">
          <VirtualListSkeleton rows={3} rowHeight={40} />
        </DSVariant>
      </DSComponent>

      <DSComponent
        name="BarChart"
        importPath="@plane/blocks/charts/bar-chart"
        description="Grouped or stacked bars across an x-axis category. Stacked when several bars share a stackId."
        wide
      >
        <div className="h-64 w-full">
          <BarChart
            data={CHART_DATA}
            xAxis={{ key: "month" }}
            yAxis={{ key: "done" }}
            bars={[
              { key: "done", label: "Done", fill: "#16A34A", textClassName: "", stackId: "a" },
              { key: "open", label: "Open", fill: "#2563EB", textClassName: "", stackId: "a" },
              { key: "blocked", label: "Blocked", fill: "#DC2626", textClassName: "", stackId: "a" },
            ]}
            legend={{ align: "left", verticalAlign: "top", layout: "horizontal" }}
          />
        </div>
      </DSComponent>

      <DSComponent
        name="AreaChart"
        importPath="@plane/blocks/charts/area-chart"
        description="Filled trend line for values over an axis."
      >
        <div className="h-56 w-full">
          <AreaChart
            data={CHART_DATA}
            xAxis={{ key: "month" }}
            yAxis={{ key: "open" }}
            areas={[
              {
                key: "open",
                label: "Open",
                stackId: "a",
                fill: "#2563EB",
                fillOpacity: 0.2,
                showDot: false,
                smoothCurves: true,
                strokeColor: "#2563EB",
                strokeOpacity: 1,
              },
            ]}
          />
        </div>
      </DSComponent>

      <DSComponent
        name="LineChart"
        importPath="@plane/blocks/charts/line-chart"
        description="One or more lines over an axis. Lines can be dashed and smoothed."
      >
        <div className="h-56 w-full">
          <LineChart
            data={CHART_DATA}
            xAxis={{ key: "month" }}
            yAxis={{ key: "done" }}
            lines={[
              {
                key: "done",
                label: "Done",
                dashedLine: false,
                fill: "#16A34A",
                showDot: true,
                smoothCurves: true,
                stroke: "#16A34A",
              },
              {
                key: "blocked",
                label: "Blocked",
                dashedLine: true,
                fill: "#DC2626",
                showDot: false,
                smoothCurves: false,
                stroke: "#DC2626",
              },
            ]}
          />
        </div>
      </DSComponent>

      <DSComponent
        name="PieChart"
        importPath="@plane/blocks/charts/pie-chart"
        description="Share of a whole, as a pie or donut (innerRadius > 0)."
      >
        <div className="h-56 w-full">
          <PieChart
            data={PIE_DATA}
            dataKey="count"
            showLabel
            innerRadius="55%"
            outerRadius="80%"
            cells={[
              { key: "Done", fill: "#16A34A" },
              { key: "In progress", fill: "#2563EB" },
              { key: "Todo", fill: "#A3A3A3" },
            ]}
          />
        </div>
      </DSComponent>

      <DSComponent
        name="RadarChart"
        importPath="@plane/blocks/charts/radar-chart"
        description="Several metrics compared on radial axes."
      >
        <div className="h-56 w-full">
          <RadarChart
            data={CHART_DATA}
            dataKey="done"
            angleAxis={{ key: "month" }}
            radars={[{ key: "done", name: "Done", stroke: "#16A34A", fill: "#16A34A", fillOpacity: 0.2 }]}
          />
        </div>
      </DSComponent>

      <DSComponent
        name="TreeMapChart"
        importPath="@plane/blocks/charts/tree-map"
        description="Nested rectangles sized by value, used for proportional breakdowns."
      >
        <div className="h-56 w-full">
          <TreeMapChart
            data={PIE_DATA.map((item) => ({ name: item.state, value: item.count, fillColor: "#2563EB" }))}
          />
        </div>
      </DSComponent>
    </DSGroup>
  );
}
