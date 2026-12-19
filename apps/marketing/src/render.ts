import type { Dict } from "./i18n/index.ts";

const icons: Record<string, string> = {
  permissions:
    '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" aria-hidden="true"><path d="M12 3.5 19 6v5.5c0 4.2-2.9 7.4-7 9-4.1-1.6-7-4.8-7-9V6l7-2.5Z"/><path d="m9 12 2.2 2.2L15.5 10"/></svg>',
  approval:
    '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" aria-hidden="true"><path d="M4 5.5h9M4 12h7M4 18.5h11"/><path d="m15 8 2 2 4.5-4.5"/></svg>',
  audit:
    '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" aria-hidden="true"><path d="M5 3.5h9l5 5V20a.5.5 0 0 1-.5.5h-13A.5.5 0 0 1 5 20V4a.5.5 0 0 1 .5-.5Z"/><path d="M14 3.5V9h5M8.5 13h7M8.5 16.5h4.5"/></svg>',
  cost: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" aria-hidden="true"><rect x="3" y="6" width="18" height="12" rx="2"/><circle cx="12" cy="12" r="2.5"/><path d="M6.5 12h.01M17.5 12h.01"/></svg>',
  sun: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" aria-hidden="true"><circle cx="12" cy="12" r="4"/><path d="M12 2.5v2M12 19.5v2M2.5 12h2M19.5 12h2M5.2 5.2l1.4 1.4M17.4 17.4l1.4 1.4M18.8 5.2l-1.4 1.4M6.6 17.4l-1.4 1.4"/></svg>',
  moon: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" aria-hidden="true"><path d="M20 14.5A8.5 8.5 0 0 1 9.5 4a8.5 8.5 0 1 0 10.5 10.5Z"/></svg>',
  arrow:
    '<svg class="cta-arrow" viewBox="0 0 20 20" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" aria-hidden="true"><path d="M4 10h11M11 5.5 15.5 10 11 14.5"/></svg>',
};

function escapeHtml(value: string): string {
  return value.replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/"/g, "&quot;");
}

function sectionHeader(eyebrow: string, title: string, lead: string, id: string): string {
  return `<div class="section-head">
        <p class="eyebrow">${eyebrow}</p>
        <h2 id="${id}">${title}</h2>
        <p class="lead">${lead}</p>
      </div>`;
}

/**
 * Brand mark, rebuilt as vector paths from the supplied logo file.
 * `id` must be unique per instance so the gradient does not collide.
 */
function mark(id: string): string {
  return `<span class="mark" aria-hidden="true"><svg viewBox="0 0 590 535" role="presentation" aria-hidden="true" focusable="false">
  <defs><linearGradient id="${id}" x1="20" y1="0" x2="520" y2="430" gradientUnits="userSpaceOnUse"><stop offset="0" stop-color="#00a7ff"/><stop offset=".45" stop-color="#2456ff"/><stop offset="1" stop-color="#6a1ffe"/></linearGradient></defs>
  <path fill="url(#${id})" d="M110 0h285a195 195 0 0 1 0 390H270V220h140a35 35 0 0 1 0-70H0v-40A110 110 0 0 1 110 0Z"/>
  <path fill="url(#${id})" d="M55 220h155v270a45 45 0 0 1-45 45h-35A130 130 0 0 1 0 405v-130a55 55 0 0 1 55-55Z"/>
</svg></span>`;
}

function heroMock(dict: Dict): string {
  const m = dict.hero.mock;
  const columns = m.columns
    .map(
      (column) => `<div class="mock-column">
              <div class="mock-column-head"><span class="mock-dot"></span><span>${column.title}</span><span class="mock-count">${column.count}</span></div>
              ${column.cards
                .map(
                  (card) => `<div class="mock-card">
                <p class="mock-card-title">${card.title}</p>
                <div class="mock-card-foot"><span class="mock-tag">${card.meta}</span><span class="mock-chip">${card.chip}</span></div>
              </div>`
                )
                .join("\n              ")}
            </div>`
    )
    .join("\n            ");

  return `<figure class="mock-figure">
        <div class="mock" aria-hidden="true">
          <div class="mock-bar">
            <span class="mock-window-dot"></span><span class="mock-window-dot"></span><span class="mock-window-dot"></span>
            <span class="mock-bar-brand">${m.windowTitle}</span>
            <span class="mock-search">${m.search}</span>
          </div>
          <div class="mock-body">
            <aside class="mock-rail">
              <p class="mock-rail-label">${m.projects}</p>
              <ul class="mock-list">${m.projectItems
                .map((item, index) => `<li${index === 0 ? ' class="is-active"' : ""}>${item}</li>`)
                .join("")}</ul>
              <p class="mock-rail-label">${m.views}</p>
              <ul class="mock-list mock-list-muted">${m.viewItems.map((item) => `<li>${item}</li>`).join("")}</ul>
            </aside>
            <div class="mock-main">
              <div class="mock-head">
                <div>
                  <p class="mock-title">${m.heading}</p>
                  <p class="mock-sub">${m.subheading}</p>
                </div>
                <div class="mock-tabs">${m.tabs
                  .map((tab, index) => `<span${index === 0 ? ' class="is-active"' : ""}>${tab}</span>`)
                  .join("")}</div>
              </div>
              <div class="mock-columns">
            ${columns}
              </div>
              <div class="mock-panels">
                <div class="mock-panel">
                  <p class="mock-panel-label">${m.plannedLabel}</p>
                  <div class="mock-bars"><span style="--bar: 82%"></span><span style="--bar: 64%"></span><span style="--bar: 91%"></span></div>
                  <p class="mock-panel-foot"><span>${m.plannedValue}</span><span>${m.actualValue}</span></p>
                </div>
                <div class="mock-panel">
                  <p class="mock-panel-label">${m.capacityLabel}</p>
                  <div class="mock-meter"><span style="--fill: 78%"></span></div>
                  <p class="mock-panel-foot"><span>${m.capacityValue}</span><span>${m.budgetLabel}: ${m.budgetValue}</span></p>
                </div>
              </div>
            </div>
          </div>
        </div>
        <figcaption>${dict.hero.visualCaption}</figcaption>
      </figure>`;
}

/**
 * Renders the full page body. Called at build time, so the HTML ships with the
 * copy already in place; `src/main.ts` attaches behaviour afterwards.
 */
export function render(dict: Dict) {
  const nav = dict.nav;
  const w = dict.waitlist;

  const costLines = dict.cost.lines
    .map(
      (line) => `<div class="cost-line">
            <p class="cost-line-label">${line.label}</p>
            <p>${line.body}</p>
          </div>`
    )
    .join("\n          ");

  const steps = dict.thread.steps
    .map(
      (step) => `<li class="step">
          <p class="step-number" aria-hidden="true">${step.number}</p>
          <div class="step-main">
            <p class="step-kicker">${step.name}</p>
            <h3>${step.title}</h3>
            <p class="step-body">${step.body}</p>
          </div>
          <div class="step-aside">
            <p class="step-how">${step.how}</p>
            <ul class="step-facts">${step.facts.map((fact) => `<li>${fact}</li>`).join("")}</ul>
          </div>
        </li>`
    )
    .join("\n        ");

  const compareRows = dict.compare.rows
    .map(
      (row) => `<tr>
            <th scope="row">${row.question}</th>
            <td data-label="${dict.compare.columns[1]}">${row.before}</td>
            <td class="is-after" data-label="${dict.compare.columns[2]}">${row.after}</td>
          </tr>`
    )
    .join("\n          ");

  const playbooks = dict.playbooks.items
    .map(
      (item) => `<li class="playbook">
            <h3>${item.name}</h3>
            <p>${item.body}</p>
            <p class="playbook-example"><span aria-hidden="true">→</span> ${item.example}</p>
          </li>`
    )
    .join("\n          ");

  const phases = dict.ai.phases
    .map(
      (phase) => `<li class="phase">
          <div class="phase-marker" aria-hidden="true"><span class="phase-dot"></span></div>
          <div class="phase-body">
            <p class="phase-kicker">${phase.phase}</p>
            <div class="phase-head">
              <h3>${phase.name}</h3>
              <span class="status status-${phase.status}">${dict.ai.statusLabels[phase.status]}</span>
            </div>
            <p class="phase-summary">${phase.summary}</p>
            <p>${phase.body}</p>
            <p class="phase-example">${phase.example}</p>
            <ul class="phase-points">${phase.points.map((point) => `<li>${point}</li>`).join("")}</ul>
          </div>
        </li>`
    )
    .join("\n        ");

  const rules = dict.trust.items
    .map(
      (item) => `<li class="rule">
            <span class="rule-icon">${icons[item.icon] ?? ""}</span>
            <div>
              <h3>${item.title}</h3>
              <p>${item.body}</p>
            </div>
          </li>`
    )
    .join("\n          ");

  const faqItems = dict.faq.items
    .map(
      (item) => `<details class="faq-item">
          <summary><span>${item.q}</span><span class="faq-sign" aria-hidden="true"></span></summary>
          <p>${item.a}</p>
        </details>`
    )
    .join("\n        ");

  const jsonLd = JSON.stringify({
    "@context": "https://schema.org",
    "@graph": [
      {
        "@type": "Organization",
        name: dict.brand.name,
        url: "https://projia.io/",
        email: dict.footer.email,
      },
      {
        "@type": "WebSite",
        name: dict.brand.name,
        url: "https://projia.io/",
        inLanguage: dict.lang,
        description: dict.meta.description,
      },
    ],
  }).replace(/</g, "\\u003c");

  const html = `<a class="skip-link" href="#main">${dict.a11y.skip}</a>
  <header class="site-header" id="site-header">
    <div class="wrap header-inner">
      <a class="wordmark" href="#top" aria-label="${dict.brand.name}">${mark("projia-mark-head")}<span class="wordmark-text">${dict.brand.name}</span></a>
      <nav class="site-nav" id="site-nav" aria-label="${dict.a11y.mainNav}">
        <a href="#thread">${nav.thread}</a>
        <a href="#compare">${nav.compare}</a>
        <a href="#playbooks">${nav.playbooks}</a>
        <a href="#ai">${nav.ai}</a>
        <a href="#faq">${nav.faq}</a>
      </nav>
      <div class="header-actions">
        <button class="icon-btn theme-toggle" type="button" data-action="toggle-theme" aria-pressed="false" aria-label="${dict.a11y.toDark}">
          <span class="icon-sun">${icons.sun}</span><span class="icon-moon">${icons.moon}</span>
        </button>
        <a class="btn btn-primary btn-sm header-cta" href="#waitlist">${nav.cta}</a>
        <button class="icon-btn nav-toggle" type="button" data-action="toggle-nav" aria-expanded="false" aria-controls="site-nav" aria-label="${dict.a11y.openMenu}">
          <span class="nav-toggle-bars" aria-hidden="true"><span></span><span></span></span>
        </button>
      </div>
    </div>
  </header>

  <main id="main">
    <span id="top" class="anchor-target" aria-hidden="true"></span>

    <section class="hero">
      <div class="wrap hero-grid">
        <div class="hero-copy">
          <p class="eyebrow">${dict.hero.eyebrow}</p>
          <h1>${dict.hero.title}</h1>
          <p class="hero-lead">${dict.hero.lead}</p>
          <div class="hero-actions">
            <a class="btn btn-primary" href="#waitlist">${dict.hero.primary}${icons.arrow}</a>
            <a class="btn btn-ghost" href="#thread">${dict.hero.secondary}</a>
          </div>
          <p class="hero-note">${dict.hero.note}</p>
        </div>
        ${heroMock(dict)}
      </div>
    </section>

    <section class="section section-band" id="cost" aria-labelledby="cost-title">
      <div class="wrap cost-grid">
        <div class="cost-statement">
          <p class="eyebrow">${dict.cost.kicker}</p>
          <h2 id="cost-title">${dict.cost.statement}</h2>
        </div>
        <div class="cost-lines">
          ${costLines}
        </div>
      </div>
      <div class="wrap cost-close">
        <p>${dict.cost.close}</p>
      </div>
    </section>

    <section class="section" id="thread" aria-labelledby="thread-title">
      <div class="wrap">
        ${sectionHeader(dict.thread.eyebrow, dict.thread.title, dict.thread.lead, "thread-title")}
        <ol class="thread">
        ${steps}
        </ol>
      </div>
    </section>

    <section class="section section-alt" id="compare" aria-labelledby="compare-title">
      <div class="wrap">
        ${sectionHeader(dict.compare.eyebrow, dict.compare.title, dict.compare.lead, "compare-title")}
        <table class="compare-table">
          <caption class="sr-only">${dict.a11y.comparison}</caption>
          <thead>
            <tr>
              <th scope="col">${dict.compare.columns[0]}</th>
              <th scope="col">${dict.compare.columns[1]}</th>
              <th scope="col" class="is-after">${dict.compare.columns[2]}</th>
            </tr>
          </thead>
          <tbody>
          ${compareRows}
          </tbody>
        </table>
      </div>
    </section>

    <section class="section" id="playbooks" aria-labelledby="playbooks-title">
      <div class="wrap">
        ${sectionHeader(dict.playbooks.eyebrow, dict.playbooks.title, dict.playbooks.lead, "playbooks-title")}
        <ul class="playbooks">
          ${playbooks}
        </ul>
      </div>
    </section>

    <section class="section section-alt" id="ai" aria-labelledby="ai-title">
      <div class="wrap">
        ${sectionHeader(dict.ai.eyebrow, dict.ai.title, dict.ai.lead, "ai-title")}
        <p class="status-note">${dict.ai.note}</p>
        <ol class="phases">
        ${phases}
        </ol>
      </div>
    </section>

    <section class="section" id="trust" aria-labelledby="trust-title">
      <div class="wrap trust-grid">
        <div class="trust-intro">
          <p class="eyebrow">${dict.trust.eyebrow}</p>
          <h2 id="trust-title">${dict.trust.title}</h2>
          <p class="lead">${dict.trust.lead}</p>
        </div>
        <ol class="rules">
          ${rules}
        </ol>
      </div>
    </section>

    <section class="section section-cta" id="waitlist" aria-labelledby="waitlist-title">
      <div class="wrap cta-grid">
        <div class="cta-copy">
          <p class="eyebrow">${w.eyebrow}</p>
          <h2 id="waitlist-title">${w.title}</h2>
          <p class="lead">${w.lead}</p>
        </div>
        <form class="waitlist-form" id="waitlist-form" novalidate>
          <div class="field">
            <label for="waitlist-email">${w.emailLabel}</label>
            <input id="waitlist-email" name="email" type="email" inputmode="email" autocomplete="email" placeholder="${w.emailPlaceholder}" required aria-describedby="waitlist-message" />
            <p class="field-error" id="waitlist-email-error" hidden></p>
          </div>
          <div class="field">
            <label for="waitlist-team">${w.teamLabel}</label>
            <input id="waitlist-team" name="team" type="text" autocomplete="organization" placeholder="${w.teamPlaceholder}" maxlength="120" aria-describedby="waitlist-message" />
            <p class="field-error" id="waitlist-team-error" hidden></p>
          </div>
          <button class="btn btn-primary btn-block" type="submit" id="waitlist-submit">${w.submit}${icons.arrow}</button>
          <p class="form-message" id="waitlist-message" role="status" aria-live="polite"></p>
          <p class="form-note">${w.note}</p>
        </form>
      </div>
    </section>

    <section class="section section-faq" id="faq" aria-labelledby="faq-title">
      <div class="wrap faq-grid">
        <div class="faq-intro">
          <p class="eyebrow">${dict.faq.eyebrow}</p>
          <h2 id="faq-title">${dict.faq.title}</h2>
        </div>
        <div class="faq-list">
        ${faqItems}
        </div>
      </div>
    </section>
  </main>

  <footer class="site-footer">
    <div class="wrap footer-grid">
      <div class="footer-brand">
        <span class="wordmark wordmark-footer">${mark("projia-mark-foot")}<span class="wordmark-text">${dict.brand.name}</span></span>
        <p>${dict.brand.tagline}</p>
        <p class="footer-domains">${dict.footer.domains}</p>
      </div>
      <nav class="footer-nav" aria-label="${dict.a11y.footerNav}">
        <p class="footer-label">${dict.footer.product}</p>
        <a href="#thread">${nav.thread}</a>
        <a href="#compare">${nav.compare}</a>
        <a href="#playbooks">${nav.playbooks}</a>
        <a href="#ai">${nav.ai}</a>
        <a href="#faq">${nav.faq}</a>
      </nav>
      <div class="footer-nav">
        <p class="footer-label">${dict.footer.company}</p>
        <a href="mailto:${dict.footer.email}">${dict.footer.email}</a>
        <a href="#waitlist">${nav.cta}</a>
      </div>
    </div>
    <div class="wrap footer-legal">
      <p>© ${escapeHtml(dict.brand.name)}. ${dict.footer.rights}</p>
      <p>${dict.footer.license}</p>
    </div>
  </footer>`;

  return {
    lang: dict.lang,
    dir: dict.dir,
    title: escapeHtml(dict.meta.title),
    description: escapeHtml(dict.meta.description),
    jsonLd: `<script type="application/ld+json">${jsonLd}</script>`,
    html,
  };
}
