/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

// propel
import { Badge } from "@makeplane/propel/components/badge";
import { Banner, BannerActions } from "@makeplane/propel/components/banner";
import { Button } from "@makeplane/propel/components/button";
import { CircularProgress } from "@makeplane/propel/components/circular-progress";
import { Icon } from "@makeplane/propel/components/icon";
import { LinearProgress } from "@makeplane/propel/components/linear-progress";
import { LogoSpinner } from "@makeplane/propel/components/logo-spinner";
import { Skeleton, SkeletonItem } from "@makeplane/propel/components/skeleton";
import { Tooltip } from "@makeplane/propel/components/tooltip";
import { InfoOutline } from "@makeplane/propel/icons";
// plane
import { ProgressRing, SegmentedProgress } from "@plane/blocks/progress";
import { CircularBarSpinner, Spinner } from "@plane/blocks/spinner";
import { Loader, SkeletonItem as BlocksSkeletonItem, SkeletonRoot } from "@plane/blocks/skeleton";
import { setToast } from "@plane/blocks/toast";
// local
import { DSComponent, DSGroup, DSVariant } from "../shared";

const BADGE_VARIANTS = ["neutral", "brand", "info", "success", "warning", "danger"] as const;

export function FeedbackGroup() {
  return (
    <DSGroup
      id="feedback"
      title="Feedback & status"
      description="Badges, banners, toasts, tooltips, progress indicators, spinners and skeleton loaders that tell the user what is happening."
    >
      <DSComponent
        name="Badge"
        importPath="@makeplane/propel/components/badge"
        description="Small status label. Used for counts, states and tags."
      >
        <DSVariant label="variant">
          {BADGE_VARIANTS.map((variant) => (
            <Badge key={variant} label={variant} variant={variant} size="md" />
          ))}
        </DSVariant>
        <DSVariant label="size · icons">
          <Badge label="Small" size="sm" variant="neutral" />
          <Badge label="With icon" size="md" variant="info" startIcon={<Icon icon={InfoOutline} />} />
        </DSVariant>
      </DSComponent>

      <DSComponent
        name="Banner"
        importPath="@makeplane/propel/components/banner"
        description="Inline message that stays on the page until dismissed. Compose BannerBody and BannerActions, and pass onDismiss for a dismissible banner."
        wide
      >
        <DSVariant label="variant">
          <Banner
            variant="info"
            placement="inline"
            icon={<Icon icon={InfoOutline} />}
            title="New version available"
            description="Refresh the page to load the latest build."
            actions={
              <BannerActions>
                <Button stretch="auto" label="Refresh" variant="secondary" size="sm" />
              </BannerActions>
            }
            onDismiss={() => {}}
          />
          <Banner
            variant="warning"
            placement="inline"
            title="Trial ends in 3 days"
            description="Add a payment method to keep your workspace."
          />
          <Banner
            variant="danger"
            placement="inline"
            title="Sync failed"
            description="We could not reach the server."
          />
        </DSVariant>
      </DSComponent>

      <DSComponent
        name="Toast (via PlaneToastProvider)"
        importPath="@plane/blocks/toast"
        description="Transient message. setToast is the imperative API; PlaneToastProvider in the app shell renders the propel Toast stack. Trigger one of each type."
      >
        <DSVariant label="setToast types">
          <Button
            stretch="auto"
            label="Success"
            variant="secondary"
            size="md"
            onClick={() =>
              setToast({ type: "success", title: "Work item created", message: "PLANE-42 is in the backlog." })
            }
          />
          <Button
            stretch="auto"
            label="Error"
            variant="secondary"
            size="md"
            onClick={() => setToast({ type: "error", title: "Could not save", message: "Try again in a moment." })}
          />
          <Button
            stretch="auto"
            label="Warning"
            variant="secondary"
            size="md"
            onClick={() => setToast({ type: "warning", title: "Storage almost full" })}
          />
          <Button
            stretch="auto"
            label="Info"
            variant="secondary"
            size="md"
            onClick={() => setToast({ type: "info", title: "Syncing changes" })}
          />
          <Button
            stretch="auto"
            label="Loading"
            variant="secondary"
            size="md"
            onClick={() => setToast({ type: "loading", title: "Uploading…" })}
          />
        </DSVariant>
      </DSComponent>

      <DSComponent
        name="Tooltip"
        importPath="@makeplane/propel/components/tooltip"
        description="Hover or focus hint. Takes an optional shortcut and placement."
      >
        <DSVariant label="placement">
          <Tooltip label="Above (default)">
            <Button stretch="auto" label="Hover me" variant="secondary" size="md" />
          </Tooltip>
          <Tooltip label="Bottom with shortcut" shortcut="⌘K" side="bottom">
            <Button stretch="auto" label="With shortcut" variant="secondary" size="md" />
          </Tooltip>
        </DSVariant>
      </DSComponent>

      <DSComponent
        name="CircularProgress"
        importPath="@makeplane/propel/components/circular-progress"
        description="Determinate ring progress for compact spaces, in a tone that matches its meaning."
      >
        <DSVariant label="size">
          <CircularProgress size="sm" value={30} variant="brand" aria-label="30 percent" />
          <CircularProgress size="md" value={65} variant="success" aria-label="65 percent" />
        </DSVariant>
        <DSVariant label="variant">
          <CircularProgress size="md" value={50} variant="warning" aria-label="Warning progress" />
          <CircularProgress size="md" value={80} variant="danger" aria-label="Danger progress" />
        </DSVariant>
      </DSComponent>

      <DSComponent
        name="LinearProgress"
        importPath="@makeplane/propel/components/linear-progress"
        description="Horizontal progress bar with tone and size options."
      >
        <DSVariant label="size">
          <div className="flex w-full flex-col gap-3">
            <LinearProgress size="sm" variant="brand" value={25} aria-label="Small progress" />
            <LinearProgress size="md" variant="success" value={60} aria-label="Medium progress" />
          </div>
        </DSVariant>
      </DSComponent>

      <DSComponent
        name="ProgressRing"
        importPath="@plane/blocks/progress"
        description="Projia ring progress with a free-form centre label."
      >
        <DSVariant label="values">
          <ProgressRing value={20} size={48}>
            <span className="text-11 font-medium">20%</span>
          </ProgressRing>
          <ProgressRing value={70} size={48}>
            <span className="text-11 font-medium">70%</span>
          </ProgressRing>
        </DSVariant>
      </DSComponent>

      <DSComponent
        name="SegmentedProgress"
        importPath="@plane/blocks/progress"
        description="Stacked segments that show how a total splits across states. Segments are clickable when onSegmentClick is set."
        wide
      >
        <DSVariant label="size md">
          <div className="w-full">
            <SegmentedProgress
              data={[
                { id: "done", name: "Done", value: 40, color: "#16A34A" },
                { id: "progress", name: "In progress", value: 25, color: "#2563EB" },
                { id: "todo", name: "Todo", value: 35, color: "#A3A3A3" },
              ]}
              size="md"
              isPercentage
            />
          </div>
        </DSVariant>
      </DSComponent>

      <DSComponent
        name="LogoSpinner"
        importPath="@makeplane/propel/components/logo-spinner"
        description="Animated Projia mark for full-page and section loading states."
      >
        <DSVariant label="sizes">
          <LogoSpinner size="sm" alt="Loading" />
          <LogoSpinner size="md" alt="Loading" />
        </DSVariant>
      </DSComponent>

      <DSComponent
        name="Spinner / CircularBarSpinner"
        importPath="@plane/blocks/spinner"
        description="Lightweight spinners for inline and button loading states."
      >
        <DSVariant label="Spinner">
          <Spinner height="24px" width="24px" />
          <Spinner height="40px" width="40px" />
        </DSVariant>
        <DSVariant label="CircularBarSpinner">
          <CircularBarSpinner height="16px" width="16px" />
          <CircularBarSpinner height="24px" width="24px" />
        </DSVariant>
      </DSComponent>

      <DSComponent
        name="Skeleton / SkeletonItem"
        importPath="@makeplane/propel/components/skeleton"
        description="Placeholder shapes shown while content loads. Keep the shape close to the final content to avoid layout shift."
      >
        <DSVariant label="propel">
          <div className="w-full">
            <Skeleton layout="stack" stretch="full" aria-label="Loading">
              <SkeletonItem variant="bar" blockSize="16px" inlineSize="60%" />
              <SkeletonItem variant="bar" blockSize="12px" inlineSize="90%" />
            </Skeleton>
          </div>
        </DSVariant>
        <DSVariant label="blocks SkeletonRoot / Loader">
          <div className="flex w-full flex-col gap-2">
            <SkeletonRoot ariaLabel="Loading rows">
              <Loader>
                <div className="flex items-center gap-3">
                  <BlocksSkeletonItem className="h-8 w-8 rounded-full" />
                  <BlocksSkeletonItem className="h-3 w-48 rounded" />
                </div>
              </Loader>
            </SkeletonRoot>
          </div>
        </DSVariant>
      </DSComponent>
    </DSGroup>
  );
}
