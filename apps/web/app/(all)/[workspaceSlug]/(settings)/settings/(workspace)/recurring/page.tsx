import { useCallback, useEffect, useState } from "react";
import { observer } from "mobx-react";
import { useParams } from "next/navigation";
import { useTranslation } from "@plane/i18n";
import { getTodayInEastAfrica } from "@plane/utils";
// components
import { PageHead } from "@/components/core/page-title";
import { SettingsContentWrapper } from "@/components/settings/content-wrapper";
import { SettingsHeading } from "@/components/settings/heading";
import { GovButton } from "@/components/governance/gov-button";
import type { TDirectoryMember, TTodoPeriod, TTodoTemplate } from "@/services/governance.service";
import { GovernanceService } from "@/services/governance.service";
// local imports
import { RecurringWorkspaceSettingsHeader } from "./header";

const service = new GovernanceService();
const CADENCES = ["daily", "weekly", "monthly", "quarterly", "yearly"];
const PRIORITIES = ["low", "medium", "high", "urgent"];
const todayIso = () => getTodayInEastAfrica();

const GovernanceRecurringPage = observer(function GovernanceRecurringPage() {
  const { workspaceSlug } = useParams();
  const slug = workspaceSlug?.toString() ?? "";
  const { t } = useTranslation();

  const [templates, setTemplates] = useState<TTodoTemplate[]>([]);
  const [todos, setTodos] = useState<TTodoPeriod[]>([]);
  const [directory, setDirectory] = useState<TDirectoryMember[]>([]);
  const [summary, setSummary] = useState<Record<string, unknown>[]>([]);
  const [message, setMessage] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [form, setForm] = useState({
    name: "",
    description: "",
    cadence: "weekly",
    interval: 1,
    start_date: todayIso(),
    end_date: "",
    due_date_offset_days: 0,
    priority: "medium",
    assignee_ids: [] as string[],
    items: "",
  });

  const load = useCallback(async () => {
    if (!slug) return;
    const [templateResult, todoResult, directoryResult, summaryResult] = await Promise.allSettled([
      service.getTodoTemplates(slug),
      service.getTodos(slug),
      service.getDirectory(slug),
      service.getRecurringSummary(slug),
    ]);
    if (templateResult.status === "fulfilled") setTemplates(templateResult.value);
    if (todoResult.status === "fulfilled") setTodos(todoResult.value);
    if (directoryResult.status === "fulfilled") setDirectory(directoryResult.value);
    if (summaryResult.status === "fulfilled") setSummary(summaryResult.value.summary);
    const rejected = [templateResult, todoResult].find((r) => r.status === "rejected") as PromiseRejectedResult | undefined;
    if (rejected) setError(t("governance.no_access"));
    else setError(null);
  }, [slug, t]);

  useEffect(() => {
    void load();
  }, [load]);

  const toggleId = (list: string[], id: string) =>
    list.includes(id) ? list.filter((item) => item !== id) : [...list, id];

  const submitTemplate = async () => {
    try {
      const items = form.items
        .split("\n")
        .map((line) => line.trim())
        .filter(Boolean)
        .map((title, index) => ({ title, sort_order: (index + 1) * 1000, is_required: true }));
      await service.createTodoTemplate(slug, {
        name: form.name,
        description: form.description,
        cadence: form.cadence,
        interval: form.interval,
        start_date: form.start_date,
        end_date: form.end_date || null,
        due_date_offset_days: form.due_date_offset_days,
        priority: form.priority,
        assignee_ids: form.assignee_ids,
        items,
      });
      setForm({
        name: "",
        description: "",
        cadence: "weekly",
        interval: 1,
        start_date: todayIso(),
        end_date: "",
        due_date_offset_days: 0,
        priority: "medium",
        assignee_ids: [],
        items: "",
      });
      await load();
    } catch (err) {
      setError(JSON.stringify(err));
    }
  };

  const generate = async () => {
    try {
      const result = await service.generateTodos(slug);
      setMessage(t("governance.generated", { periods: result.generated_periods, items: result.generated_items }));
      await load();
    } catch (err) {
      setError(JSON.stringify(err));
    }
  };

  const toggleItem = async (period: TTodoPeriod, itemId: string, isCompleted: boolean) => {
    try {
      await service.updateTodoItem(slug, period.id, itemId, { is_completed: isCompleted });
      await load();
    } catch (err) {
      setError(JSON.stringify(err));
    }
  };

  return (
    <SettingsContentWrapper header={<RecurringWorkspaceSettingsHeader />}>
      <PageHead title={t("governance.recurring")} />
      <SettingsHeading title={t("governance.title")} description={t("governance.subtitle")} />
      <div className="mt-6 flex w-full flex-col gap-8">
      {error && <div className="rounded-md border border-danger-subtle bg-danger-subtle p-3 text-body-sm text-danger-primary">{error}</div>}
      {message && <div className="rounded-md border border-success-subtle bg-success-subtle p-3 text-body-sm text-success-primary">{message}</div>}

      <section className="flex flex-col gap-3">
        <h2 className="text-h5-semibold text-primary">{t("governance.todo_templates")}</h2>
        <p className="text-body-sm text-tertiary">{t("governance.section_recurring")}</p>
        <div className="grid gap-4 rounded-lg border border-subtle p-4 md:grid-cols-2">
          <div className="flex flex-col gap-2">
            <label className="text-body-xs-medium text-secondary">{t("governance.template_name")}</label>
            <input
              className="rounded-md border border-subtle bg-surface-1 px-2 py-1.5 text-body-sm"
              value={form.name}
              onChange={(event) => setForm({ ...form, name: event.target.value })}
            />
            <label className="text-body-xs-medium text-secondary">{t("governance.description")}</label>
            <input
              className="rounded-md border border-subtle bg-surface-1 px-2 py-1.5 text-body-sm"
              value={form.description}
              onChange={(event) => setForm({ ...form, description: event.target.value })}
            />
            <div className="grid grid-cols-2 gap-2">
              <div className="flex flex-col gap-1">
                <label className="text-body-xs-medium text-secondary">{t("governance.cadence")}</label>
                <select
                  className="rounded-md border border-subtle bg-surface-1 px-2 py-1.5 text-body-sm"
                  value={form.cadence}
                  onChange={(event) => setForm({ ...form, cadence: event.target.value })}
                >
                  {CADENCES.map((cadence) => (
                    <option key={cadence} value={cadence}>
                      {t(`governance.${cadence}`)}
                    </option>
                  ))}
                </select>
              </div>
              <div className="flex flex-col gap-1">
                <label className="text-body-xs-medium text-secondary">{t("governance.interval")}</label>
                <input
                  type="number"
                  min={1}
                  className="rounded-md border border-subtle bg-surface-1 px-2 py-1.5 text-body-sm"
                  value={form.interval}
                  onChange={(event) => setForm({ ...form, interval: Number(event.target.value) || 1 })}
                />
              </div>
              <div className="flex flex-col gap-1">
                <label className="text-body-xs-medium text-secondary">{t("governance.start_date")}</label>
                <input
                  type="date"
                  className="rounded-md border border-subtle bg-surface-1 px-2 py-1.5 text-body-sm"
                  value={form.start_date}
                  onChange={(event) => setForm({ ...form, start_date: event.target.value })}
                />
              </div>
              <div className="flex flex-col gap-1">
                <label className="text-body-xs-medium text-secondary">{t("governance.end_date")}</label>
                <input
                  type="date"
                  className="rounded-md border border-subtle bg-surface-1 px-2 py-1.5 text-body-sm"
                  value={form.end_date}
                  onChange={(event) => setForm({ ...form, end_date: event.target.value })}
                />
              </div>
              <div className="flex flex-col gap-1">
                <label className="text-body-xs-medium text-secondary">{t("governance.priority")}</label>
                <select
                  className="rounded-md border border-subtle bg-surface-1 px-2 py-1.5 text-body-sm"
                  value={form.priority}
                  onChange={(event) => setForm({ ...form, priority: event.target.value })}
                >
                  {PRIORITIES.map((priority) => (
                    <option key={priority} value={priority}>
                      {t(`governance.${priority}`)}
                    </option>
                  ))}
                </select>
              </div>
              <div className="flex flex-col gap-1">
                <label className="text-body-xs-medium text-secondary">{t("governance.due_date")}</label>
                <input
                  type="number"
                  className="rounded-md border border-subtle bg-surface-1 px-2 py-1.5 text-body-sm"
                  value={form.due_date_offset_days}
                  onChange={(event) => setForm({ ...form, due_date_offset_days: Number(event.target.value) || 0 })}
                />
              </div>
            </div>
          </div>
          <div className="flex flex-col gap-2">
            <span className="text-body-xs-medium text-secondary">{t("governance.assignees")}</span>
            <div className="flex max-h-32 flex-wrap gap-2 overflow-y-auto rounded-md border border-subtle p-2">
              {directory.map((member) => (
                <label key={member.user_id} className="flex items-center gap-1 text-body-xs">
                  <input
                    type="checkbox"
                    checked={form.assignee_ids.includes(member.user_id)}
                    onChange={() => setForm({ ...form, assignee_ids: toggleId(form.assignee_ids, member.user_id) })}
                  />
                  {member.display_name}
                </label>
              ))}
            </div>
            <label className="text-body-xs-medium text-secondary">{t("governance.items")}</label>
            <textarea
              rows={5}
              placeholder={t("governance.items_hint")}
              className="rounded-md border border-subtle bg-surface-1 px-2 py-1.5 text-body-sm"
              value={form.items}
              onChange={(event) => setForm({ ...form, items: event.target.value })}
            />
            <div className="flex gap-2">
              <GovButton size="sm" onClick={() => void submitTemplate()}>
                {t("governance.create_template")}
              </GovButton>
              <GovButton size="sm" variant="secondary" onClick={() => void generate()}>
                {t("governance.generate_now")}
              </GovButton>
            </div>
          </div>
        </div>
        <div className="flex flex-col gap-2">
          {templates.map((template) => (
            <div key={template.id} className="flex items-center justify-between rounded-md border border-subtle px-3 py-2 text-body-sm">
              <div>
                <div className="font-medium text-primary">{template.name}</div>
                <div className="text-body-xs text-tertiary">
                  {t(`governance.${template.cadence}`)} / {template.interval} / {template.start_date} -{" "}
                  {template.assignees.map((assignee) => assignee.display_name).join(", ")}
                </div>
              </div>
              <GovButton
                variant="secondary"
                size="xs"
                onClick={() => void service.deleteTodoTemplate(slug, template.id).then(load).catch((err) => setError(JSON.stringify(err)))}
              >
                {t("governance.delete")}
              </GovButton>
            </div>
          ))}
        </div>
      </section>

      <section className="flex flex-col gap-3">
        <h2 className="text-h5-semibold text-primary">{t("governance.my_todos")}</h2>
        {todos.length === 0 && <div className="text-body-sm text-tertiary">{t("governance.no_todos")}</div>}
        {todos.map((period) => (
          <div key={period.id} className="flex flex-col gap-2 rounded-lg border border-subtle p-4">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div>
                <div className="text-body-sm font-semibold text-primary">{period.name}</div>
                <div className="text-body-xs text-tertiary">
                  {period.assignee_details.display_name} - {period.period_start} - {period.period_end} -{" "}
                  {period.status === "completed" ? t("governance.completed") : t("governance.open")} -{" "}
                  {t("governance.progress")}: {period.progress.percent}%
                </div>
              </div>
              <div className="text-body-xs text-tertiary">
                {period.progress.completed}/{period.progress.total}
              </div>
            </div>
            {period.items.map((item) => (
              <label key={item.id} className="flex items-center gap-2 text-body-sm text-secondary">
                <input
                  type="checkbox"
                  checked={item.is_completed}
                  onChange={(event) => void toggleItem(period, item.id, event.target.checked)}
                />
                <span className={item.is_completed ? "line-through text-tertiary" : ""}>{item.title}</span>
              </label>
            ))}
          </div>
        ))}
      </section>

      {summary.length > 0 && (
        <section className="flex flex-col gap-3">
          <h2 className="text-h5-semibold text-primary">{t("governance.reports")}</h2>
          <div className="overflow-hidden rounded-lg border border-subtle">
            <table className="w-full text-left text-body-sm">
              <thead className="bg-layer-1 text-body-xs-medium text-tertiary">
                <tr>
                  <th className="px-3 py-2">{t("governance.member")}</th>
                  <th className="px-3 py-2">{t("governance.cadence")}</th>
                  <th className="px-3 py-2">{t("governance.periods")}</th>
                  <th className="px-3 py-2">{t("governance.completion_rate")}</th>
                </tr>
              </thead>
              <tbody>
                {summary.map((row, index) => (
                  <tr key={index} className="border-t border-subtle">
                    <td className="px-3 py-2">{String(row.assignee_name ?? row.assignee_email ?? "")}</td>
                    <td className="px-3 py-2">{String(row.cadence ?? "")}</td>
                    <td className="px-3 py-2">
                      {String(row.completed_periods ?? 0)}/{String(row.total_periods ?? 0)}
                    </td>
                    <td className="px-3 py-2">{String(row.period_completion_rate ?? 0)}%</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>
      )}
      </div>
    </SettingsContentWrapper>
  );
});

export default GovernanceRecurringPage;
