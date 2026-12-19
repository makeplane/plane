/* oxlint-disable eslint-plugin-import/no-unassigned-import -- side-effect imports load the font and the styles */
import "@fontsource-variable/inter";
import "./styles.css";
import { getDict } from "./i18n/index.ts";

const dict = getDict(import.meta.env.VITE_LOCALE);
const root = document.documentElement;
const THEME_KEY = "projia-theme";

/* ------------------------------------------------------------------ theme */

const themeToggle = document.querySelector<HTMLButtonElement>("[data-action='toggle-theme']");

function currentTheme(): "light" | "dark" {
  return root.getAttribute("data-theme") === "dark" ? "dark" : "light";
}

function applyTheme(theme: "light" | "dark") {
  root.setAttribute("data-theme", theme);
  if (themeToggle) {
    themeToggle.setAttribute("aria-pressed", String(theme === "dark"));
    themeToggle.setAttribute("aria-label", theme === "dark" ? dict.a11y.toLight : dict.a11y.toDark);
  }
}

applyTheme(currentTheme());

themeToggle?.addEventListener("click", () => {
  const next = currentTheme() === "dark" ? "light" : "dark";
  applyTheme(next);
  try {
    localStorage.setItem(THEME_KEY, next);
  } catch {
    /* Storage can be blocked; the theme still applies for this visit. */
  }
});

/* --------------------------------------------------------------- navigation */

const header = document.getElementById("site-header");
const navToggle = document.querySelector<HTMLButtonElement>("[data-action='toggle-nav']");
const nav = document.getElementById("site-nav");

function setNav(open: boolean) {
  if (!header || !navToggle) return;
  header.toggleAttribute("data-nav-open", open);
  navToggle.setAttribute("aria-expanded", String(open));
  navToggle.setAttribute("aria-label", open ? dict.a11y.closeMenu : dict.a11y.openMenu);
}

navToggle?.addEventListener("click", () => {
  setNav(!header?.hasAttribute("data-nav-open"));
});

nav?.addEventListener("click", (event) => {
  if ((event.target as HTMLElement).closest("a")) setNav(false);
});

document.addEventListener("keydown", (event) => {
  if (event.key === "Escape") setNav(false);
});

window.matchMedia("(min-width: 860px)").addEventListener("change", (event) => {
  if (event.matches) setNav(false);
});

/* -------------------------------------------------------------- waitlist */

type FormMessages = typeof dict.waitlist.messages;

const form = document.querySelector<HTMLFormElement>("#waitlist-form");
const message = document.getElementById("waitlist-message");
const submit = document.querySelector<HTMLButtonElement>("#waitlist-submit");
const emailInput = document.querySelector<HTMLInputElement>("#waitlist-email");
const teamInput = document.querySelector<HTMLInputElement>("#waitlist-team");

function showError(input: HTMLInputElement | null, text: string | null) {
  if (!input) return;
  const error = document.getElementById(`${input.id}-error`);
  input.setAttribute("aria-invalid", text ? "true" : "false");
  if (!error) return;
  error.textContent = text ?? "";
  error.hidden = !text;
}

function setMessage(text: string, tone: "idle" | "ok" | "error") {
  if (!message) return;
  message.textContent = text;
  message.dataset.tone = tone;
}

const EMAIL_PATTERN = /^[^\s@]+@[^\s@]+\.[^\s@]{2,}$/;

function validate(messages: FormMessages): string | null {
  const email = emailInput?.value.trim() ?? "";
  const team = teamInput?.value.trim() ?? "";
  let firstInvalid: HTMLInputElement | null = null;

  const emailError = EMAIL_PATTERN.test(email) ? null : messages.invalidEmail;
  const teamError = team.length > 120 ? messages.invalidTeam : null;

  showError(emailInput, emailError);
  showError(teamInput, teamError);

  if (emailError) firstInvalid = emailInput ?? null;
  else if (teamError) firstInvalid = teamInput ?? null;

  firstInvalid?.focus();
  return firstInvalid ? "invalid" : null;
}

form?.addEventListener("submit", async (event) => {
  event.preventDefault();
  const messages = dict.waitlist.messages;

  if (validate(messages)) {
    setMessage(messages.invalidEmail, "error");
    return;
  }

  const endpoint = (import.meta.env.VITE_WAITLIST_ENDPOINT ?? "").trim();
  const email = emailInput?.value.trim() ?? "";
  const team = teamInput?.value.trim() ?? "";

  if (!endpoint) {
    // No endpoint configured: do not pretend the signup was sent.
    setMessage(messages.notConfigured, "error");
    return;
  }

  const original = submit?.innerHTML ?? "";
  if (submit) {
    submit.disabled = true;
    submit.textContent = dict.waitlist.sending;
  }
  setMessage("", "idle");

  try {
    const response = await fetch(endpoint, {
      method: "POST",
      headers: { "Content-Type": "application/json", Accept: "application/json" },
      body: JSON.stringify({ email, team, source: "projia-landing", locale: dict.lang }),
    });
    if (!response.ok) throw new Error(`Waitlist request failed: ${response.status}`);
    form.reset();
    showError(emailInput, null);
    showError(teamInput, null);
    setMessage(messages.success, "ok");
  } catch {
    setMessage(messages.error, "error");
  } finally {
    if (submit) {
      submit.disabled = false;
      submit.innerHTML = original;
    }
  }
});

/* ------------------------------------------------------------- reveals */

// Entrance motion is CSS-only (see styles.css), so no content depends on a
// script or an observer to become visible.
