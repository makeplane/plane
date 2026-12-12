/**
 * English copy. Every user-facing string on the page lives here.
 * To add a language: copy this file, translate the values, register it in
 * `src/i18n/index.ts`, and set `dir` to "rtl" if the script needs it.
 *
 * The page is built around one claim: the plan, the hours and the cost live on
 * the same work item. Sections below are ordered to prove that claim, not to
 * list features.
 */
export const en = {
  lang: "en",
  dir: "ltr" as "ltr" | "rtl",
  brand: {
    name: "Projia",
    tagline: "The plan, the hours and the cost, on one work item.",
  },
  meta: {
    title: "Projia — the plan, the hours and the cost on one work item",
    description:
      "Projia is a work system for studios and delivery teams. Plan in five views, log time where the work is, and read the cost before the invoice. Join the waitlist.",
    ogImageAlt: "Projia wordmark on a calm paper background.",
  },
  a11y: {
    skip: "Skip to content",
    mainNav: "Main",
    footerNav: "Footer",
    toDark: "Switch to dark theme",
    toLight: "Switch to light theme",
    openMenu: "Open menu",
    closeMenu: "Close menu",
    comparison: "The same question, answered three ways",
  },
  nav: {
    thread: "How it fits",
    compare: "Compare",
    playbooks: "Playbooks",
    ai: "AI roadmap",
    faq: "FAQ",
    cta: "Join the waitlist",
  },
  hero: {
    eyebrow: "Work system for delivery teams",
    title: "The plan, the hours and the cost live on the same item.",
    lead: "Not three exports joined by hand. Projia keeps the estimate, the logged time and the budget on the work item itself, so a project manager, a designer and a finance lead read the same number.",
    primary: "Join the waitlist",
    secondary: "See the four steps",
    note: "In build. Small groups first. One email when your access is ready.",
    visualCaption: "An illustration of the Projia workspace, built in HTML and CSS. Not a product screenshot.",
    mock: {
      windowTitle: "Projia",
      search: "Search or jump to…",
      projects: "Projects",
      views: "Views",
      projectItems: ["Brand launch", "Website refresh", "Campaign autumn", "Client portal"],
      viewItems: ["Board", "Timeline", "Capacity"],
      heading: "Brand launch",
      subheading: "Epic · 12 work items",
      tabs: ["Board", "List", "Table", "Timeline"],
      columns: [
        {
          title: "To do",
          count: 4,
          cards: [
            { title: "Define message pillars", meta: "Story", chip: "6h planned" },
            { title: "Collect brand references", meta: "Task", chip: "2h planned" },
          ],
        },
        {
          title: "In progress",
          count: 3,
          cards: [
            { title: "Logo direction review", meta: "Feature", chip: "10h · 7h" },
            { title: "Write landing copy", meta: "Task", chip: "4h · 5h" },
          ],
        },
        {
          title: "In review",
          count: 2,
          cards: [
            { title: "Colour system, round 2", meta: "Task", chip: "3h · 3h" },
            { title: "Client approval", meta: "Subtask", chip: "1h · 1h" },
          ],
        },
      ],
      plannedLabel: "Planned vs actual",
      plannedValue: "24h planned",
      actualValue: "21h logged",
      capacityLabel: "Capacity this week",
      capacityValue: "Team 78%",
      budgetLabel: "Budget",
      budgetValue: "Within plan",
    },
  },
  cost: {
    kicker: "Where the picture breaks",
    statement: "The work is in one tool. The hours are in a sheet. The money is in another person's head.",
    lines: [
      {
        label: "Monday",
        body: "Someone exports the board and the timesheet, then rebuilds the status by hand.",
      },
      {
        label: "Thursday",
        body: "The client asks what the project has cost so far. The answer needs three people.",
      },
      {
        label: "Friday",
        body: "The invoice is written from an estimate, not from the hours the team logged.",
      },
    ],
    close: "Projia removes the rebuild. The report is a view of the work, not a copy of it.",
  },
  thread: {
    eyebrow: "How it fits",
    title: "Four steps, one thread, no re-entry",
    lead: "Most tools stop at the plan. Projia carries the same item through the plan, the hours and the bill, so each step adds to the last instead of replacing it.",
    steps: [
      {
        number: "01",
        name: "Scope",
        title: "Write the work once, as an item",
        body: "An epic, a story, a feature, a task, a subtask. Use only the levels your team reads without a legend, and keep the parent link when work splits.",
        how: "The brief, the acceptance criteria and the owner sit on the item. No second document to keep in step.",
        facts: ["5 levels, optional", "Acceptance criteria on the item"],
      },
      {
        number: "02",
        name: "Plan",
        title: "Place it, then check the week",
        body: "Board, list, table, calendar and timeline are five views of one set of items. A drag in the timeline moves the same record a board shows.",
        how: "Capacity is visible before you assign, so the plan is a promise the team can keep.",
        facts: ["5 views, one record", "Capacity before assign"],
      },
      {
        number: "03",
        name: "Deliver",
        title: "Log the hour where the work is",
        body: "Time is entered on the work item, not in a separate sheet. Comments, files and decisions attach to the same item, so the history stays with the work.",
        how: "Planned hours and logged hours sit side by side, by task, by person and by project.",
        facts: ["Time on the item", "Planned vs actual"],
      },
      {
        number: "04",
        name: "Account",
        title: "Read the cost before the invoice",
        body: "Give people a rate and a project a budget. Projia shows committed cost, spent cost and what is left, while the date can still move.",
        how: "The invoice is a view of logged hours, not a reconstruction of them at month end.",
        facts: ["Rate × logged hours", "Budget: committed, spent, left"],
      },
    ],
  },
  compare: {
    eyebrow: "Compare",
    title: "The same question, answered three ways",
    lead: "This is not a feature table. It is the set of questions a delivery team asks every week, and what it takes to answer each one.",
    columns: ["The question", "Board + timesheet + chat", "In Projia"],
    rows: [
      {
        question: "What does this project cost today?",
        before: "Export the timesheet, match names to rates, hope the rates are current.",
        after: "Open the project. Committed, spent and remaining, from the hours on the items.",
      },
      {
        question: "How far off is the estimate?",
        before: "Compare two files by eye, one task at a time.",
        after: "Planned vs logged, per task, per person, per project, on the same screen.",
      },
      {
        question: "Who approved this deliverable?",
        before: "Search chat and email for a yes.",
        after: "The approval is a gate on the item, with a name and a date.",
      },
      {
        question: "Why did the date move?",
        before: "Ask the person who moved it, if they remember.",
        after: "The change is in the audit trail, next to the work it changed.",
      },
      {
        question: "Can we take this on next week?",
        before: "Guess from memory and a shared calendar.",
        after: "Capacity for the week, by person, before the work is assigned.",
      },
    ],
  },
  playbooks: {
    eyebrow: "Playbooks",
    title: "Built for teams that bill for the work",
    lead: "The model is the same everywhere. What changes is the shape of the project, so these are the shapes we designed for.",
    items: [
      {
        name: "Digital marketing agency",
        body: "Retainer work with a monthly budget and a client who wants a number, not a board.",
        example: "Campaign as epic, channel as task, hours logged against the retainer, cost read before the report.",
      },
      {
        name: "Social media team",
        body: "A calendar that is also the plan, with approvals on the post before it goes out.",
        example: "Calendar view for the month, one approval gate per post, capacity of each content owner.",
      },
      {
        name: "Architecture studio",
        body: "Long phases, drawn deliverables, and a fee that has to hold from concept to handover.",
        example: "Phase as epic, drawing as deliverable, fee budget beside the hours spent on it.",
      },
      {
        name: "Engineering and software",
        body: "A backlog that has to answer to a release date and a team that is already full.",
        example: "Story with acceptance criteria, board or timeline, cycle time read without a second tool.",
      },
    ],
  },
  ai: {
    eyebrow: "AI roadmap",
    title: "Help first. Checks next. Actions last, and only inside your rules.",
    lead: "Projia is built so that AI can assist, then review, then act. Each phase opens when it is ready. Everything below is planned, not shipped.",
    statusLabels: {
      available: "Available",
      developing: "In development",
      planned: "Planned",
    },
    note: "All three phases are planned. None of them is available today. We change this label when a phase ships, and not before.",
    phases: [
      {
        phase: "Phase 1",
        name: "Assistant",
        status: "planned" as const,
        summary: "Turns a short brief into work items",
        body: "Drafts items from a brief, suggests the hierarchy, fills the fields a person would have to type, and writes the weekly summary from the items it can read.",
        example:
          "You write five lines about a launch. It proposes an epic, four tasks and the hours it thinks each one needs.",
        points: ["Works only on what you ask for", "Shows the suggestion before it applies it"],
      },
      {
        phase: "Phase 2",
        name: "Reviewer",
        status: "planned" as const,
        summary: "Checks a deliverable against the criteria on the item",
        body: "Reads the deliverable and the acceptance criteria that already sit on the work item, then reports what matches and what does not.",
        example:
          "A landing page is marked in review. It lists the three criteria met and the one it cannot find evidence for.",
        points: ["Criteria come from the item, not a chat prompt", "Reports to a person; it does not close work"],
      },
      {
        phase: "Phase 3",
        name: "Agent",
        status: "planned" as const,
        summary: "Runs a task from start to a result you review",
        body: "Takes a task to a result a person can accept or reject. Hire a built-in agent, or connect your own through the API, MCP or a token.",
        example:
          "A task says prepare the monthly client report. The agent assembles it from the project and leaves it for approval.",
        points: ["Each agent has its own permissions and limits", "Every action appears in the audit trail"],
      },
    ],
  },
  trust: {
    eyebrow: "Control and trust",
    title: "Boundaries first, autonomy second",
    lead: "An assistant that can change your work needs the same controls as a person who can change your work. These are not settings buried in a menu; they are the model.",
    items: [
      {
        icon: "permissions",
        title: "Permissions",
        body: "Set what each person, team and agent can see and change. An agent passes the same checks as a person, with no shortcut.",
      },
      {
        icon: "approval",
        title: "Approvals",
        body: "Decide where work needs a named approver. The gate holds the item until that person signs off, and the signature stays on the item.",
      },
      {
        icon: "audit",
        title: "Audit trail",
        body: "Every change, approval and AI action keeps a record: who, what, when. Read it months later, not only live.",
      },
      {
        icon: "cost",
        title: "AI cost visibility",
        body: "See what AI work costs, by task and by team, before the invoice arrives. Budgets apply to agents as they do to people.",
      },
    ],
  },
  waitlist: {
    eyebrow: "Early access",
    title: "Join the waitlist",
    lead: "Projia is in build. A small group of teams gets access first, tests the model on a real project, and shapes what ships next.",
    emailLabel: "Work email",
    emailPlaceholder: "name@company.com",
    teamLabel: "Your team or studio",
    teamPlaceholder: "Optional",
    submit: "Join the waitlist",
    sending: "Sending…",
    note: "We use your email only for Projia access updates. Write to hello@projia.io to be removed at any time.",
    messages: {
      invalidEmail: "Enter an email address like name@company.com.",
      invalidTeam: "Keep this under 120 characters.",
      success: "You are on the list. We will write when access opens.",
      error: "We could not send your request. Try again, or write to hello@projia.io.",
      notConfigured: "The waitlist form is not connected yet. Write to hello@projia.io and we will add you by hand.",
    },
  },
  faq: {
    eyebrow: "Questions",
    title: "Frequently asked questions",
    items: [
      {
        q: "Is Projia available now?",
        a: "No. Projia is in build. Waitlist members get access in small groups, and we do not have a public date yet.",
      },
      {
        q: "Is this only for software teams?",
        a: "No. It fits any team that plans, delivers and reports project work: marketing, social media, architecture, engineering and software.",
      },
      {
        q: "Are the AI features available now?",
        a: "No. Assistant, Reviewer and Agent are all planned. The roadmap section marks each phase as it becomes available, and nothing on this page claims one has shipped.",
      },
      {
        q: "Does Projia replace our accounting software?",
        a: "No. Projia tracks the hours, the rates and the budget of project work. It is built to feed an invoice, not to be a ledger or a payroll system.",
      },
      {
        q: "How is Projia priced?",
        a: "Pricing is not final. Waitlist members see the plans before they are published and can ask for a quote for their team.",
      },
      {
        q: "Can an AI agent act without permission?",
        a: "No. An agent acts only inside the permissions and approvals you give it, and every action is written to the audit trail.",
      },
      {
        q: "Which languages will Projia support?",
        a: "English first, then Persian. The interface and this site are built for right-to-left layouts from the start.",
      },
    ],
  },
  footer: {
    product: "Product",
    company: "Contact",
    email: "hello@projia.io",
    domains: "projia.io · projia.ir",
    rights: "All rights reserved.",
    license: "Built on the open-source Plane platform (AGPL-3.0).",
  },
};
