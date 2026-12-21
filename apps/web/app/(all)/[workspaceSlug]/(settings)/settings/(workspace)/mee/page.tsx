import { useCallback, useEffect, useMemo, useState } from "react";
import { observer } from "mobx-react";
import { useParams } from "next/navigation";
import { API_BASE_URL } from "@plane/constants";
import { useTranslation } from "@plane/i18n";
import { getTodayInEastAfrica } from "@plane/utils";
// components
import { PageHead } from "@/components/core/page-title";
import { SettingsContentWrapper } from "@/components/settings/content-wrapper";
import { SettingsHeading } from "@/components/settings/heading";
import { GovButton } from "@/components/governance/gov-button";
import type {
  TDirectoryMember,
  TEvaluation,
  TFramework,
  TIndicator,
  TMEEReport,
  TMEPeriod,
  TTarget,
} from "@/services/governance.service";
import { GovernanceService } from "@/services/governance.service";
// local imports
import { MeeWorkspaceSettingsHeader } from "./header";

const service = new GovernanceService();
const MEE_TABS = ["frameworks", "indicators", "periods", "targets", "evaluations", "reports"] as const;
type TMEETab = (typeof MEE_TABS)[number];

const todayIso = () => getTodayInEastAfrica();
const monthStart = () => todayIso().slice(0, 7) + "-01";

const GovernanceMEEPage = observer(function GovernanceMEEPage() {
  const { workspaceSlug } = useParams();
  const slug = workspaceSlug?.toString() ?? "";
  const { t } = useTranslation();

  const [activeTab, setActiveTab] = useState<TMEETab>("frameworks");
  const [frameworks, setFrameworks] = useState<TFramework[]>([]);
  const [indicators, setIndicators] = useState<TIndicator[]>([]);
  const [periods, setPeriods] = useState<TMEPeriod[]>([]);
  const [targets, setTargets] = useState<TTarget[]>([]);
  const [evaluations, setEvaluations] = useState<TEvaluation[]>([]);
  const [report, setReport] = useState<TMEEReport | null>(null);
  const [directory, setDirectory] = useState<TDirectoryMember[]>([]);
  const [error, setError] = useState<string | null>(null);

  const [frameworkForm, setFrameworkForm] = useState({ name: "", description: "", objective: "" });
  const [indicatorForm, setIndicatorForm] = useState({
    code: "",
    name: "",
    framework_id: "",
    unit: "number",
    direction: "higher_better",
    weight: "1",
    category: "",
  });
  const [periodForm, setPeriodForm] = useState({
    name: "",
    cadence: "monthly",
    start_date: monthStart(),
    end_date: todayIso(),
    due_date: "",
  });
  const [targetForm, setTargetForm] = useState({
    indicator_id: "",
    period_id: "",
    target_value: "",
    target_text: "",
    weight: "1",
    assignee_ids: [] as string[],
  });
  const [actualInputs, setActualInputs] = useState<Record<string, { actual_value: string; actual_text: string; notes: string }>>({});
  const [reportPeriodId, setReportPeriodId] = useState("");

  const load = useCallback(async () => {
    if (!slug) return;
    const results = await Promise.allSettled([
      service.getFrameworks(slug),
      service.getIndicators(slug),
      service.getPeriods(slug),
      service.getTargets(slug),
      service.getEvaluations(slug),
      service.getDirectory(slug),
    ]);
    if (results[0].status === "fulfilled") setFrameworks(results[0].value);
    if (results[1].status === "fulfilled") setIndicators(results[1].value);
    if (results[2].status === "fulfilled") setPeriods(results[2].value);
    if (results[3].status === "fulfilled") setTargets(results[3].value);
    if (results[4].status === "fulfilled") setEvaluations(results[4].value);
    if (results[5].status === "fulfilled") setDirectory(results[5].value);
    const rejected = results.find((r) => r.status === "rejected") as PromiseRejectedResult | undefined;
    if (rejected) setError(t("governance.no_access"));
    else setError(null);
  }, [slug, t]);

  const loadReport = useCallback(async () => {
    if (!slug) return;
    try {
      const params: Record<string, string> = {};
      if (reportPeriodId) params.period_id = reportPeriodId;
      setReport(await service.getMEEReport(slug, params));
    } catch (err) {
      setError(JSON.stringify(err));
    }
  }, [slug, reportPeriodId]);

  useEffect(() => {
    void load();
  }, [load]);

  useEffect(() => {
    if (activeTab === "reports") void loadReport();
  }, [activeTab, loadReport]);

  const toggleId = (list: string[], id: string) =>
    list.includes(id) ? list.filter((item) => item !== id) : [...list, id];

  const action = async (fn: () => Promise<unknown>) => {
    try {
      await fn();
      await load();
    } catch (err) {
      setError(JSON.stringify(err));
    }
  };

  const submitFramework = () =>
    action(async () => {
      await service.createFramework(slug, frameworkForm);
      setFrameworkForm({ name: "", description: "", objective: "" });
    });

  const submitIndicator = () =>
    action(async () => {
      await service.createIndicator(slug, {
        code: indicatorForm.code,
        name: indicatorForm.name,
        framework_id: indicatorForm.framework_id || null,
        unit: indicatorForm.unit,
        direction: indicatorForm.direction,
        weight: indicatorForm.weight,
        category: indicatorForm.category,
      });
      setIndicatorForm({ ...indicatorForm, code: "", name: "" });
    });

  const submitPeriod = () =>
    action(async () => {
      await service.createPeriod(slug, {
        ...periodForm,
        due_date: periodForm.due_date || null,
      });
      setPeriodForm({ ...periodForm, name: "" });
    });

  const submitTarget = () =>
    action(async () => {
      const selectedIndicator = indicators.find((item) => item.id === targetForm.indicator_id);
      await service.createTarget(slug, {
        indicator_id: targetForm.indicator_id,
        period_id: targetForm.period_id,
        target_value: selectedIndicator?.unit === "text" ? null : targetForm.target_value,
        target_text: selectedIndicator?.unit === "text" ? targetForm.target_text : "",
        weight: targetForm.weight,
        assignee_ids: targetForm.assignee_ids,
      });
      setTargetForm({ ...targetForm, target_value: "", target_text: "", assignee_ids: [] });
    });

  const submitEvaluation = async (evaluation: TEvaluation) => {
    const input = actualInputs[evaluation.id] ?? { actual_value: "", actual_text: "", notes: "" };
    await action(async () => {
      await service.submitEvaluation(slug, evaluation.id, {
        actual_value: input.actual_value || undefined,
        actual_text: input.actual_text,
        notes: input.notes,
      });
    });
  };

  const reviewEvaluation = async (evaluation: TEvaluation, decision: "approve" | "reject") =>
    action(async () => {
      await service.reviewEvaluation(slug, evaluation.id, { decision });
    });

  const selectedIndicatorUnit = useMemo(
    () => indicators.find((item) => item.id === targetForm.indicator_id)?.unit,
    [indicators, targetForm.indicator_id]
  );

  const exportUrl = `${API_BASE_URL}/api/workspaces/${slug}/mee/reports/export/${
    reportPeriodId ? `?period_id=${reportPeriodId}` : ""
  }`;

  return (
    <SettingsContentWrapper header={<MeeWorkspaceSettingsHeader />}>
      <PageHead title={t("governance.mee")} />
      <SettingsHeading title={t("governance.title")} description={t("governance.subtitle")} />
      <div className="mt-6 flex w-full flex-col gap-6">
      {error && <div className="rounded-md border border-danger-subtle bg-danger-subtle p-3 text-body-sm text-danger-primary">{error}</div>}
      <div className="flex flex-wrap gap-1">
        {MEE_TABS.map((tab) => (
          <button
            key={tab}
            type="button"
            onClick={() => setActiveTab(tab)}
            className={`rounded-md px-3 py-1.5 text-body-sm-medium ${
              activeTab === tab ? "bg-layer-1 text-primary" : "text-secondary hover:bg-layer-1-hover"
            }`}
          >
            {t(`governance.${tab}`)}
          </button>
        ))}
      </div>

      {activeTab === "frameworks" && (
        <section className="flex flex-col gap-3">
          <div className="grid gap-3 rounded-lg border border-subtle p-4 md:grid-cols-4">
            <input
              className="rounded-md border border-subtle bg-surface-1 px-2 py-1.5 text-body-sm"
              placeholder={t("governance.framework_name")}
              value={frameworkForm.name}
              onChange={(event) => setFrameworkForm({ ...frameworkForm, name: event.target.value })}
            />
            <input
              className="rounded-md border border-subtle bg-surface-1 px-2 py-1.5 text-body-sm"
              placeholder={t("governance.description")}
              value={frameworkForm.description}
              onChange={(event) => setFrameworkForm({ ...frameworkForm, description: event.target.value })}
            />
            <input
              className="rounded-md border border-subtle bg-surface-1 px-2 py-1.5 text-body-sm"
              placeholder={t("governance.objective")}
              value={frameworkForm.objective}
              onChange={(event) => setFrameworkForm({ ...frameworkForm, objective: event.target.value })}
            />
            <GovButton size="sm" onClick={() => void submitFramework()}>
              {t("governance.create_framework")}
            </GovButton>
          </div>
          {frameworks.map((framework) => (
            <div key={framework.id} className="flex items-center justify-between rounded-md border border-subtle px-3 py-2 text-body-sm">
              <div>
                <div className="font-medium text-primary">{framework.name}</div>
                <div className="text-body-xs text-tertiary">{framework.description}</div>
              </div>
              <GovButton
                size="xs"
                variant="secondary"
                onClick={() => void service.deleteFramework(slug, framework.id).then(load).catch((err) => setError(JSON.stringify(err)))}
              >
                {t("governance.delete")}
              </GovButton>
            </div>
          ))}
        </section>
      )}

      {activeTab === "indicators" && (
        <section className="flex flex-col gap-3">
          <div className="grid gap-3 rounded-lg border border-subtle p-4 md:grid-cols-4">
            <input
              className="rounded-md border border-subtle bg-surface-1 px-2 py-1.5 text-body-sm"
              placeholder={t("governance.indicator_code")}
              value={indicatorForm.code}
              onChange={(event) => setIndicatorForm({ ...indicatorForm, code: event.target.value })}
            />
            <input
              className="rounded-md border border-subtle bg-surface-1 px-2 py-1.5 text-body-sm"
              placeholder={t("governance.indicator_name")}
              value={indicatorForm.name}
              onChange={(event) => setIndicatorForm({ ...indicatorForm, name: event.target.value })}
            />
            <select
              className="rounded-md border border-subtle bg-surface-1 px-2 py-1.5 text-body-sm"
              value={indicatorForm.framework_id}
              onChange={(event) => setIndicatorForm({ ...indicatorForm, framework_id: event.target.value })}
            >
              <option value="">{t("governance.framework")}</option>
              {frameworks.map((framework) => (
                <option key={framework.id} value={framework.id}>
                  {framework.name}
                </option>
              ))}
            </select>
            <select
              className="rounded-md border border-subtle bg-surface-1 px-2 py-1.5 text-body-sm"
              value={indicatorForm.unit}
              onChange={(event) => setIndicatorForm({ ...indicatorForm, unit: event.target.value })}
            >
              {["number", "percent", "currency", "text", "boolean"].map((unit) => (
                <option key={unit} value={unit}>
                  {t(`governance.${unit}`)}
                </option>
              ))}
            </select>
            <select
              className="rounded-md border border-subtle bg-surface-1 px-2 py-1.5 text-body-sm"
              value={indicatorForm.direction}
              onChange={(event) => setIndicatorForm({ ...indicatorForm, direction: event.target.value })}
            >
              {["higher_better", "lower_better", "exact"].map((direction) => (
                <option key={direction} value={direction}>
                  {t(`governance.${direction}`)}
                </option>
              ))}
            </select>
            <input
              type="number"
              step="0.01"
              className="rounded-md border border-subtle bg-surface-1 px-2 py-1.5 text-body-sm"
              placeholder={t("governance.weight")}
              value={indicatorForm.weight}
              onChange={(event) => setIndicatorForm({ ...indicatorForm, weight: event.target.value })}
            />
            <GovButton size="sm" onClick={() => void submitIndicator()}>
              {t("governance.create_indicator")}
            </GovButton>
          </div>
          <div className="overflow-hidden rounded-lg border border-subtle">
            <table className="w-full text-left text-body-sm">
              <thead className="bg-layer-1 text-body-xs-medium text-tertiary">
                <tr>
                  <th className="px-3 py-2">{t("governance.indicator_code")}</th>
                  <th className="px-3 py-2">{t("governance.indicator_name")}</th>
                  <th className="px-3 py-2">{t("governance.unit")}</th>
                  <th className="px-3 py-2">{t("governance.direction")}</th>
                  <th className="px-3 py-2" />
                </tr>
              </thead>
              <tbody>
                {indicators.map((indicator) => (
                  <tr key={indicator.id} className="border-t border-subtle">
                    <td className="px-3 py-2 font-medium text-primary">{indicator.code}</td>
                    <td className="px-3 py-2">{indicator.name}</td>
                    <td className="px-3 py-2">{indicator.unit}</td>
                    <td className="px-3 py-2">{indicator.direction}</td>
                    <td className="px-3 py-2">
                      <GovButton
                        size="xs"
                        variant="secondary"
                        onClick={() => void service.deleteIndicator(slug, indicator.id).then(load).catch((err) => setError(JSON.stringify(err)))}
                      >
                        {t("governance.delete")}
                      </GovButton>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>
      )}

      {activeTab === "periods" && (
        <section className="flex flex-col gap-3">
          <div className="grid gap-3 rounded-lg border border-subtle p-4 md:grid-cols-4">
            <input
              className="rounded-md border border-subtle bg-surface-1 px-2 py-1.5 text-body-sm"
              placeholder={t("governance.period_name")}
              value={periodForm.name}
              onChange={(event) => setPeriodForm({ ...periodForm, name: event.target.value })}
            />
            <select
              className="rounded-md border border-subtle bg-surface-1 px-2 py-1.5 text-body-sm"
              value={periodForm.cadence}
              onChange={(event) => setPeriodForm({ ...periodForm, cadence: event.target.value })}
            >
              {["weekly", "monthly", "quarterly", "yearly"].map((cadence) => (
                <option key={cadence} value={cadence}>
                  {t(`governance.${cadence}`)}
                </option>
              ))}
            </select>
            <input
              type="date"
              className="rounded-md border border-subtle bg-surface-1 px-2 py-1.5 text-body-sm"
              value={periodForm.start_date}
              onChange={(event) => setPeriodForm({ ...periodForm, start_date: event.target.value })}
            />
            <input
              type="date"
              className="rounded-md border border-subtle bg-surface-1 px-2 py-1.5 text-body-sm"
              value={periodForm.end_date}
              onChange={(event) => setPeriodForm({ ...periodForm, end_date: event.target.value })}
            />
            <GovButton size="sm" onClick={() => void submitPeriod()}>
              {t("governance.create_period")}
            </GovButton>
          </div>
          <div className="overflow-hidden rounded-lg border border-subtle">
            <table className="w-full text-left text-body-sm">
              <thead className="bg-layer-1 text-body-xs-medium text-tertiary">
                <tr>
                  <th className="px-3 py-2">{t("governance.period_name")}</th>
                  <th className="px-3 py-2">{t("governance.cadence")}</th>
                  <th className="px-3 py-2">{t("governance.start_date")}</th>
                  <th className="px-3 py-2">{t("governance.end_date")}</th>
                  <th className="px-3 py-2">{t("governance.status")}</th>
                  <th className="px-3 py-2" />
                </tr>
              </thead>
              <tbody>
                {periods.map((period) => (
                  <tr key={period.id} className="border-t border-subtle">
                    <td className="px-3 py-2 font-medium text-primary">{period.name}</td>
                    <td className="px-3 py-2">{period.cadence}</td>
                    <td className="px-3 py-2">{period.start_date}</td>
                    <td className="px-3 py-2">{period.end_date}</td>
                    <td className="px-3 py-2">{period.status}</td>
                    <td className="flex gap-2 px-3 py-2">
                      <GovButton
                        size="xs"
                        variant="secondary"
                        onClick={() =>
                          void action(() =>
                            service.updatePeriod(slug, period.id, { status: period.status === "closed" ? "open" : "closed" })
                          )
                        }
                      >
                        {period.status === "closed" ? t("governance.open") : t("governance.close_period")}
                      </GovButton>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>
      )}

      {activeTab === "targets" && (
        <section className="flex flex-col gap-3">
          <div className="grid gap-3 rounded-lg border border-subtle p-4 md:grid-cols-3">
            <select
              className="rounded-md border border-subtle bg-surface-1 px-2 py-1.5 text-body-sm"
              value={targetForm.indicator_id}
              onChange={(event) => setTargetForm({ ...targetForm, indicator_id: event.target.value })}
            >
              <option value="">{t("governance.indicators")}</option>
              {indicators.map((indicator) => (
                <option key={indicator.id} value={indicator.id}>
                  {indicator.code} - {indicator.name}
                </option>
              ))}
            </select>
            <select
              className="rounded-md border border-subtle bg-surface-1 px-2 py-1.5 text-body-sm"
              value={targetForm.period_id}
              onChange={(event) => setTargetForm({ ...targetForm, period_id: event.target.value })}
            >
              <option value="">{t("governance.periods")}</option>
              {periods.map((period) => (
                <option key={period.id} value={period.id}>
                  {period.name}
                </option>
              ))}
            </select>
            {selectedIndicatorUnit === "text" ? (
              <input
                className="rounded-md border border-subtle bg-surface-1 px-2 py-1.5 text-body-sm"
                placeholder={t("governance.target_text")}
                value={targetForm.target_text}
                onChange={(event) => setTargetForm({ ...targetForm, target_text: event.target.value })}
              />
            ) : (
              <input
                type="number"
                step="0.01"
                className="rounded-md border border-subtle bg-surface-1 px-2 py-1.5 text-body-sm"
                placeholder={t("governance.target_value")}
                value={targetForm.target_value}
                onChange={(event) => setTargetForm({ ...targetForm, target_value: event.target.value })}
              />
            )}
            <div className="flex flex-wrap gap-2 md:col-span-2">
              {directory.map((member) => (
                <label key={member.user_id} className="flex items-center gap-1 text-body-xs">
                  <input
                    type="checkbox"
                    checked={targetForm.assignee_ids.includes(member.user_id)}
                    onChange={() => setTargetForm({ ...targetForm, assignee_ids: toggleId(targetForm.assignee_ids, member.user_id) })}
                  />
                  {member.display_name}
                </label>
              ))}
            </div>
            <GovButton size="sm" onClick={() => void submitTarget()}>
              {t("governance.create_target")}
            </GovButton>
          </div>
          <div className="flex flex-col gap-2">
            {targets.map((target) => (
              <div key={target.id} className="flex items-center justify-between rounded-md border border-subtle px-3 py-2 text-body-sm">
                <div>
                  <div className="font-medium text-primary">
                    {target.indicator_details.code} - {target.period_details.name}
                  </div>
                  <div className="text-body-xs text-tertiary">
                    {t("governance.target_value")}: {target.target_value ?? target.target_text} -{" "}
                    {target.assignees.map((assignee) => assignee.display_name).join(", ")}
                  </div>
                </div>
                <GovButton
                  size="xs"
                  variant="secondary"
                  onClick={() => void service.deleteTarget(slug, target.id).then(load).catch((err) => setError(JSON.stringify(err)))}
                >
                  {t("governance.delete")}
                </GovButton>
              </div>
            ))}
          </div>
        </section>
      )}

      {activeTab === "evaluations" && (
        <section className="flex flex-col gap-3">
          {evaluations.length === 0 && (
            <div className="rounded-lg border border-subtle bg-surface-1 px-4 py-6 text-body-sm text-tertiary">
              {t("governance.no_evaluations")}
            </div>
          )}
          {evaluations.map((evaluation) => {
            const input = actualInputs[evaluation.id] ?? { actual_value: "", actual_text: "", notes: "" };
            const isText = evaluation.indicator_details.unit === "text";
            return (
              <div key={evaluation.id} className="flex flex-col gap-2 rounded-lg border border-subtle p-4">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div>
                    <div className="text-body-sm font-semibold text-primary">
                      {evaluation.indicator_details.code} - {evaluation.indicator_details.name}
                    </div>
                    <div className="text-body-xs text-tertiary">
                      {evaluation.period_details.name} - {evaluation.responsible_details.display_name} -{" "}
                      {evaluation.status}
                    </div>
                  </div>
                  <div className="text-body-xs text-tertiary">
                    {t("governance.target_value")}:{" "}
                    {isText ? evaluation.target_details.target_text : evaluation.target_details.target_value}
                    {evaluation.achievement_percent != null && ` - ${evaluation.achievement_percent}%`}
                  </div>
                </div>
                {["pending", "rejected"].includes(evaluation.status) && (
                  <div className="grid gap-2 md:grid-cols-4">
                    {isText ? (
                      <input
                        className="rounded-md border border-subtle bg-surface-1 px-2 py-1.5 text-body-sm"
                        placeholder={t("governance.actual_text")}
                        value={input.actual_text}
                        onChange={(event) =>
                          setActualInputs({ ...actualInputs, [evaluation.id]: { ...input, actual_text: event.target.value } })
                        }
                      />
                    ) : (
                      <input
                        type="number"
                        step="0.01"
                        className="rounded-md border border-subtle bg-surface-1 px-2 py-1.5 text-body-sm"
                        placeholder={t("governance.actual_value")}
                        value={input.actual_value}
                        onChange={(event) =>
                          setActualInputs({ ...actualInputs, [evaluation.id]: { ...input, actual_value: event.target.value } })
                        }
                      />
                    )}
                    <input
                      className="rounded-md border border-subtle bg-surface-1 px-2 py-1.5 text-body-sm md:col-span-2"
                      placeholder={t("governance.notes")}
                      value={input.notes}
                      onChange={(event) =>
                        setActualInputs({ ...actualInputs, [evaluation.id]: { ...input, notes: event.target.value } })
                      }
                    />
                    <GovButton size="sm" onClick={() => void submitEvaluation(evaluation)}>
                      {t("governance.submit")}
                    </GovButton>
                  </div>
                )}
                {evaluation.status === "submitted" && (
                  <div className="flex gap-2">
                    <GovButton size="sm" onClick={() => void reviewEvaluation(evaluation, "approve")}>
                      {t("governance.approve")}
                    </GovButton>
                    <GovButton size="sm" variant="secondary" onClick={() => void reviewEvaluation(evaluation, "reject")}>
                      {t("governance.reject")}
                    </GovButton>
                  </div>
                )}
              </div>
            );
          })}
        </section>
      )}

      {activeTab === "reports" && (
        <section className="flex flex-col gap-3">
          <div className="flex flex-wrap items-center gap-2">
            <select
              className="rounded-md border border-subtle bg-surface-1 px-2 py-1.5 text-body-sm"
              value={reportPeriodId}
              onChange={(event) => setReportPeriodId(event.target.value)}
            >
              <option value="">{t("governance.periods")}</option>
              {periods.map((period) => (
                <option key={period.id} value={period.id}>
                  {period.name}
                </option>
              ))}
            </select>
            <GovButton size="sm" variant="secondary" onClick={() => void loadReport()}>
              {t("governance.refresh")}
            </GovButton>
            <a className="text-body-sm text-accent-primary" href={exportUrl} target="_blank" rel="noreferrer">
              {t("governance.export_csv")}
            </a>
          </div>
          {report && (
            <>
              <div className="grid gap-3 md:grid-cols-4">
                {[
                  ["total", report.totals.total],
                  ["approved", report.totals.approved],
                  ["pending", report.totals.pending],
                  ["completion_rate", `${report.totals.completion_rate}%`],
                ].map(([key, value]) => (
                  <div key={String(key)} className="rounded-lg border border-subtle p-3">
                    <div className="text-body-xs text-tertiary">{t(`governance.${key}`)}</div>
                    <div className="text-h5-semibold text-primary">{String(value)}</div>
                  </div>
                ))}
              </div>
              <div className="overflow-hidden rounded-lg border border-subtle">
                <table className="w-full text-left text-body-sm">
                  <thead className="bg-layer-1 text-body-xs-medium text-tertiary">
                    <tr>
                      <th className="px-3 py-2">{t("governance.indicator_code")}</th>
                      <th className="px-3 py-2">{t("governance.total")}</th>
                      <th className="px-3 py-2">{t("governance.completion_rate")}</th>
                      <th className="px-3 py-2">{t("governance.avg_achievement")}</th>
                    </tr>
                  </thead>
                  <tbody>
                    {report.per_indicator.map((row) => (
                      <tr key={row.indicator_id} className="border-t border-subtle">
                        <td className="px-3 py-2">
                          {row.code} - {row.name}
                        </td>
                        <td className="px-3 py-2">{row.total}</td>
                        <td className="px-3 py-2">{row.completion_rate}%</td>
                        <td className="px-3 py-2">{row.avg_achievement ?? "-"}%</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
              <div className="overflow-hidden rounded-lg border border-subtle">
                <table className="w-full text-left text-body-sm">
                  <thead className="bg-layer-1 text-body-xs-medium text-tertiary">
                    <tr>
                      <th className="px-3 py-2">{t("governance.responsible")}</th>
                      <th className="px-3 py-2">{t("governance.total")}</th>
                      <th className="px-3 py-2">{t("governance.completion_rate")}</th>
                      <th className="px-3 py-2">{t("governance.avg_achievement")}</th>
                    </tr>
                  </thead>
                  <tbody>
                    {report.per_assignee.map((row) => (
                      <tr key={row.responsible_id} className="border-t border-subtle">
                        <td className="px-3 py-2">{row.display_name || row.email}</td>
                        <td className="px-3 py-2">{row.total}</td>
                        <td className="px-3 py-2">{row.completion_rate}%</td>
                        <td className="px-3 py-2">{row.avg_achievement ?? "-"}%</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </>
          )}
        </section>
      )}
      </div>
    </SettingsContentWrapper>
  );
});

export default GovernanceMEEPage;
