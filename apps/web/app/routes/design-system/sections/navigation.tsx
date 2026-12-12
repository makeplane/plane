/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { useState } from "react";
// propel
import {
  Accordion,
  AccordionHeader,
  AccordionItem,
  AccordionPanel,
  AccordionTrigger,
} from "@makeplane/propel/components/accordion";
import {
  Breadcrumb,
  BreadcrumbItem,
  BreadcrumbLink,
  BreadcrumbPage,
  BreadcrumbSeparator,
} from "@makeplane/propel/components/breadcrumb";
import { Collapsible } from "@makeplane/propel/components/collapsible";
import { Icon } from "@makeplane/propel/components/icon";
import {
  NavigationMenu,
  NavigationMenuContent,
  NavigationMenuItem,
  NavigationMenuLink,
  NavigationMenuList,
  NavigationMenuTrigger,
} from "@makeplane/propel/components/navigation-menu";
import { Pagination } from "@makeplane/propel/components/pagination";
import { ScrollArea } from "@makeplane/propel/components/scroll-area";
import { Separator } from "@makeplane/propel/components/separator";
import { Tab, Tabs, TabsIndicator, TabsList, TabsPanel } from "@makeplane/propel/components/tabs";
import { HomeOutline, ProjectsOutline } from "@makeplane/propel/icons";
// plane
import { BreadcrumbNavigationSelect } from "@plane/blocks/breadcrumb";
import { ContentWrapper, ControlLink, Header, Row } from "@plane/blocks/layout";
import { PillButton } from "@plane/blocks/pill-button";
// local
import { DSComponent, DSGroup, DSVariant } from "../shared";

const TAB_ITEMS = [
  { value: "overview", label: "Overview" },
  { value: "work-items", label: "Work items" },
  { value: "cycles", label: "Cycles" },
];

export function NavigationGroup() {
  const [tab, setTab] = useState("overview");
  const [page, setPage] = useState(3);

  return (
    <DSGroup
      id="navigation"
      title="Navigation & layout"
      description="Tabs, breadcrumbs, pagination, disclosure widgets, scroll areas and the layout blocks that structure a page."
    >
      <DSComponent
        name="Tabs"
        importPath="@makeplane/propel/components/tabs"
        description="Switch between sibling views. variant sets the visual style; stretch makes the tabs fill the width."
      >
        <DSVariant label="underline">
          <Tabs variant="underline" value={tab} onValueChange={setTab}>
            <TabsList>
              {TAB_ITEMS.map((item) => (
                <Tab key={item.value} value={item.value} label={item.label} />
              ))}
              <TabsIndicator />
            </TabsList>
            {TAB_ITEMS.map((item) => (
              <TabsPanel key={item.value} value={item.value}>
                <p className="py-2 text-13 text-secondary">Panel for {item.label}.</p>
              </TabsPanel>
            ))}
          </Tabs>
        </DSVariant>
        <DSVariant label="contained, full width">
          <div className="w-full">
            <Tabs variant="contained" value={tab} onValueChange={setTab} stretch="full">
              <TabsList>
                {TAB_ITEMS.map((item) => (
                  <Tab key={item.value} value={item.value} label={item.label} icon={<Icon icon={ProjectsOutline} />} />
                ))}
                <TabsIndicator />
              </TabsList>
            </Tabs>
          </div>
        </DSVariant>
      </DSComponent>

      <DSComponent
        name="Breadcrumb"
        importPath="@makeplane/propel/components/breadcrumb"
        description="Location trail. The last item is the current page and is not a link."
      >
        <DSVariant label="trail">
          <Breadcrumb aria-label="Location">
            <BreadcrumbItem>
              <BreadcrumbLink label="Workspace" icon={<Icon icon={HomeOutline} />} href="#navigation" />
            </BreadcrumbItem>
            <BreadcrumbSeparator />
            <BreadcrumbItem>
              <BreadcrumbLink label="Projects" href="#navigation" />
            </BreadcrumbItem>
            <BreadcrumbSeparator />
            <BreadcrumbItem>
              <BreadcrumbPage label="Design System" />
            </BreadcrumbItem>
          </Breadcrumb>
        </DSVariant>
      </DSComponent>

      <DSComponent
        name="BreadcrumbNavigationSelect"
        importPath="@plane/blocks/breadcrumb"
        description="Breadcrumb crumb that opens a switcher of sibling entities, used for project and cycle switching."
      >
        <DSVariant label="crumb switcher">
          <BreadcrumbNavigationSelect
            label="Design System"
            selectedItemKey="design-system"
            navigationItems={[
              { key: "design-system", label: "Design System" },
              { key: "web", label: "Web" },
            ]}
            onChange={() => {}}
          />
        </DSVariant>
      </DSComponent>

      <DSComponent
        name="Pagination"
        importPath="@makeplane/propel/components/pagination"
        description="Page controls with a page-size picker and a range read-out. Pages are 1-based."
      >
        <DSVariant label="page 3 of 12">
          <Pagination
            page={page}
            pageCount={12}
            onPageChange={setPage}
            pageSize={{ value: 25, options: [10, 25, 50], onValueChange: () => {} }}
            range={{ current: "51–75", total: 300 }}
          />
        </DSVariant>
      </DSComponent>

      <DSComponent
        name="NavigationMenu"
        importPath="@makeplane/propel/components/navigation-menu"
        description="Site navigation with hover-revealed content panels. Use for top-level menus with rich previews."
      >
        <DSVariant label="menu">
          <NavigationMenu>
            <NavigationMenuList>
              <NavigationMenuItem>
                <NavigationMenuTrigger label="Products" />
                <NavigationMenuContent>
                  <NavigationMenuLink href="#navigation" appearance="card">
                    Work items
                  </NavigationMenuLink>
                  <NavigationMenuLink href="#navigation" appearance="card">
                    Cycles
                  </NavigationMenuLink>
                </NavigationMenuContent>
              </NavigationMenuItem>
              <NavigationMenuItem>
                <NavigationMenuLink href="#navigation" appearance="item">
                  Docs
                </NavigationMenuLink>
              </NavigationMenuItem>
            </NavigationMenuList>
          </NavigationMenu>
        </DSVariant>
      </DSComponent>

      <DSComponent
        name="Accordion"
        importPath="@makeplane/propel/components/accordion"
        description="Stacked sections that expand one at a time or several at once."
      >
        <DSVariant label="stacked">
          <div className="w-full">
            <Accordion>
              <AccordionItem value="a">
                <AccordionHeader>
                  <AccordionTrigger label="Getting started" />
                </AccordionHeader>
                <AccordionPanel>
                  <p className="text-13 text-secondary">Create a project, add members, plan the first cycle.</p>
                </AccordionPanel>
              </AccordionItem>
              <AccordionItem value="b">
                <AccordionHeader>
                  <AccordionTrigger label="Advanced settings" />
                </AccordionHeader>
                <AccordionPanel>
                  <p className="text-13 text-secondary">Estimates, custom states and automations.</p>
                </AccordionPanel>
              </AccordionItem>
            </Accordion>
          </div>
        </DSVariant>
      </DSComponent>

      <DSComponent
        name="Collapsible"
        importPath="@makeplane/propel/components/collapsible"
        description="Single disclosure. Use inside sidebars and property panels."
      >
        <DSVariant label="disclosure">
          <div className="w-full">
            <Collapsible trigger="Show details" defaultOpen>
              <p className="text-13 text-secondary">Hidden details appear here when expanded.</p>
            </Collapsible>
          </div>
        </DSVariant>
      </DSComponent>

      <DSComponent
        name="Separator"
        importPath="@makeplane/propel/components/separator"
        description="Thin divider. Decorative separators are hidden from assistive technology."
      >
        <DSVariant label="horizontal">
          <div className="w-full">
            <Separator orientation="horizontal" decorative />
          </div>
        </DSVariant>
        <DSVariant label="vertical">
          <div className="flex h-8 items-center gap-3">
            <span className="text-13 text-secondary">Left</span>
            <Separator orientation="vertical" decorative />
            <span className="text-13 text-secondary">Right</span>
          </div>
        </DSVariant>
      </DSComponent>

      <DSComponent
        name="ScrollArea"
        importPath="@makeplane/propel/components/scroll-area"
        description="Styled scroll container with a custom scrollbar. variant and visibility control the bar."
      >
        <DSVariant label="vertical">
          <div className="h-32 w-full rounded-md border border-subtle p-3">
            <ScrollArea orientation="vertical">
              {Array.from({ length: 12 }, (_, index) => (
                <p key={index} className="py-1 text-13 text-secondary">
                  Row {index + 1}
                </p>
              ))}
            </ScrollArea>
          </div>
        </DSVariant>
      </DSComponent>

      <DSComponent
        name="ContentWrapper / Header / Row / ControlLink"
        importPath="@plane/blocks/layout"
        description="Page scaffolding: a content frame, a header bar, a list row and a link that behaves like a control."
        wide
      >
        <ContentWrapper>
          <Header>
            <span className="text-14 font-medium text-primary">Header</span>
          </Header>
          <Row>
            <ControlLink href="#navigation" onClick={() => {}}>
              <span className="text-13 text-secondary">Control link row</span>
            </ControlLink>
          </Row>
        </ContentWrapper>
      </DSComponent>

      <DSComponent
        name="PillButton"
        importPath="@plane/blocks/pill-button"
        description="Pill-shaped toggle that can show a leading icon. Used in filter bars."
      >
        <DSVariant label="states">
          <PillButton size="md" isActive={false}>
            All
          </PillButton>
          <PillButton size="md" isActive>
            Mine
          </PillButton>
          <PillButton size="sm" prependIcon={<Icon icon={HomeOutline} />} isActive={false}>
            Small
          </PillButton>
        </DSVariant>
      </DSComponent>
    </DSGroup>
  );
}
