import { API_BASE_URL } from "@plane/constants";
import { APIService } from "@/services/api.service";

export type TPermission = {
  id: string;
  key: string;
  name: string;
  module: string;
  description: string;
};

export type TPermissionGroup = {
  id: string;
  name: string;
  description: string;
  is_template: boolean;
  permissions: string[];
};

export type TRole = {
  id: string;
  name: string;
  description: string;
  color: string;
  base_role: number;
  is_default: boolean;
  is_it_admin: boolean;
  permissions: string[];
  permission_groups: { id: string; name: string; permissions: string[] }[];
};

export type TMember = {
  user_id: string;
  email: string;
  display_name: string;
  legacy_role: number;
  role: { id: string; name: string; base_role: number; color: string } | null;
  is_owner: boolean;
  permissions: string[];
  teams: { team_id: string; team_name: string; is_lead: boolean; role_id: string | null }[];
};

export type TCompanyRolePreview = {
  name: string;
  description: string;
  base_role: number;
};

export type TCompanyType = {
  key: string;
  name: string;
  description: string;
  roles: TCompanyRolePreview[];
  groups: string[];
};

export type TCompanyTypesResponse = {
  current: { key: string; name: string; applied_at: string } | null;
  company_types: TCompanyType[];
};

export type TCreateMemberResult = {
  member: TMember;
  account_created: boolean;
  email: string;
  temporary_password: string;
  expires_at: string;
  expires_in_hours: number;
  role: { id: string; name: string };
  member_type: "admin" | "member" | "guest" | string;
  guide: string;
  credential_pdf_base64: string;
  credential_pdf_filename: string;
};

export type TDirectoryMember = {
  user_id: string;
  email: string;
  display_name: string;
  legacy_role: number;
};

export type TTeam = {
  id: string;
  name: string;
  description: string;
  members: { member_id: string; email: string; display_name: string; role_id: string | null; is_lead: boolean }[];
};

export type TTodoTemplate = {
  id: string;
  name: string;
  description: string;
  cadence: string;
  interval: number;
  start_date: string;
  end_date: string | null;
  due_date_offset_days: number;
  priority: string;
  is_active: boolean;
  assignees: { id: string; email: string; display_name: string }[];
  items: { id: string; title: string; description: string; sort_order: number; is_required: boolean }[];
};

export type TTodoItem = {
  id: string;
  title: string;
  description: string;
  is_required: boolean;
  is_completed: boolean;
  notes: string;
};

export type TTodoPeriod = {
  id: string;
  template: string | null;
  template_name: string | null;
  assignee: string;
  assignee_details: { email: string; display_name: string };
  name: string;
  cadence: string;
  period_start: string;
  period_end: string;
  due_date: string;
  status: string;
  progress: { total: number; completed: number; percent: number };
  items: TTodoItem[];
};

export type TFramework = { id: string; name: string; description: string; objective: string; is_active: boolean };
export type TIndicator = {
  id: string;
  framework_id: string | null;
  framework_name: string | null;
  code: string;
  name: string;
  description: string;
  unit: string;
  direction: string;
  category: string;
  weight: string;
  is_active: boolean;
};
export type TMEPeriod = {
  id: string;
  name: string;
  description: string;
  cadence: string;
  start_date: string;
  end_date: string;
  due_date: string | null;
  status: string;
};
export type TTarget = {
  id: string;
  indicator_id: string;
  indicator_details: { code: string; name: string; unit: string; direction: string };
  period_id: string;
  period_details: { name: string; cadence: string };
  target_value: string | null;
  target_text: string;
  weight: string;
  assignees: { id: string; email: string; display_name: string }[];
};
export type TEvaluation = {
  id: string;
  indicator_details: { code: string; name: string; unit: string; direction: string };
  period_details: { id: string; name: string; cadence: string; status: string };
  responsible_details: { id: string; email: string; display_name: string };
  target_details: { target_value: number | null; target_text: string; weight: number };
  status: string;
  actual_value: string | null;
  actual_text: string;
  achievement_percent: string | null;
  weighted_score: string | null;
  notes: string;
  evidence_url: string;
  review_notes: string;
};

export type TMEEReport = {
  totals: {
    total: number;
    pending: number;
    submitted: number;
    approved: number;
    rejected: number;
    evaluated: number;
    completion_rate: number;
    avg_achievement: number | null;
    avg_weighted_score: number | null;
  };
  per_indicator: {
    indicator_id: string;
    code: string;
    name: string;
    total: number;
    approved: number;
    submitted: number;
    pending: number;
    completion_rate: number;
    avg_achievement: number | null;
  }[];
  per_assignee: {
    responsible_id: string;
    email: string;
    display_name: string;
    total: number;
    approved: number;
    submitted: number;
    pending: number;
    completion_rate: number;
    avg_achievement: number | null;
  }[];
};

export class GovernanceService extends APIService {
  constructor() {
    super(API_BASE_URL);
  }

  private unwrap<T>(promise: Promise<{ data: T }>): Promise<T> {
    return promise.then((response) => response?.data).catch((error) => {
      throw error?.response?.data ?? error;
    });
  }

  getMyPermissions(slug: string): Promise<{ permissions: string[]; role: { name: string } | null }> {
    return this.unwrap(this.get(`/api/workspaces/${slug}/rbac/me/`));
  }

  getPermissions(slug: string): Promise<{ permissions: TPermission[]; grouped: Record<string, TPermission[]> }> {
    return this.unwrap(this.get(`/api/workspaces/${slug}/rbac/permissions/`));
  }

  getDirectory(slug: string): Promise<TDirectoryMember[]> {
    return this.unwrap(this.get(`/api/workspaces/${slug}/directory/`));
  }

  getPermissionGroups(slug: string): Promise<TPermissionGroup[]> {
    return this.unwrap(this.get(`/api/workspaces/${slug}/rbac/permission-groups/`));
  }

  createPermissionGroup(slug: string, data: { name: string; description?: string; permission_keys: string[] }) {
    return this.unwrap<TPermissionGroup>(this.post(`/api/workspaces/${slug}/rbac/permission-groups/`, data));
  }

  updatePermissionGroup(slug: string, id: string, data: Partial<{ name: string; description: string; permission_keys: string[] }>) {
    return this.unwrap<TPermissionGroup>(this.patch(`/api/workspaces/${slug}/rbac/permission-groups/${id}/`, data));
  }

  deletePermissionGroup(slug: string, id: string) {
    return this.delete(`/api/workspaces/${slug}/rbac/permission-groups/${id}/`);
  }

  getRoles(slug: string): Promise<TRole[]> {
    return this.unwrap(this.get(`/api/workspaces/${slug}/rbac/roles/`));
  }

  applyRoleTemplate(slug: string): Promise<{ applied: boolean; count: number; roles: TRole[] }> {
    return this.unwrap(this.post(`/api/workspaces/${slug}/rbac/templates/apply/`, { update_existing: true }));
  }

  getCompanyTypes(slug: string): Promise<TCompanyTypesResponse> {
    return this.unwrap(this.get(`/api/workspaces/${slug}/rbac/company-types/`));
  }

  applyCompanyType(slug: string, templateId: string): Promise<{ applied: boolean; company_type: { key: string; name: string } }> {
    return this.unwrap(this.post(`/api/workspaces/${slug}/rbac/company-types/apply/`, { template_id: templateId }));
  }

  createRole(slug: string, data: Record<string, unknown>) {
    return this.unwrap<TRole>(this.post(`/api/workspaces/${slug}/rbac/roles/`, data));
  }

  updateRole(slug: string, id: string, data: Record<string, unknown>) {
    return this.unwrap<TRole>(this.patch(`/api/workspaces/${slug}/rbac/roles/${id}/`, data));
  }

  deleteRole(slug: string, id: string) {
    return this.delete(`/api/workspaces/${slug}/rbac/roles/${id}/`);
  }

  getMembers(slug: string): Promise<TMember[]> {
    return this.unwrap(this.get(`/api/workspaces/${slug}/rbac/members/`));
  }

  updateMemberRole(slug: string, userId: string, roleId: string | null) {
    return this.unwrap<TMember>(this.patch(`/api/workspaces/${slug}/rbac/members/${userId}/`, { role_id: roleId }));
  }

  createMember(
    slug: string,
    data: { email: string; role_id: string; member_type: "admin" | "member" | "guest" }
  ): Promise<TCreateMemberResult> {
    return this.unwrap(this.post(`/api/workspaces/${slug}/rbac/members/create/`, data));
  }

  getTeams(slug: string): Promise<TTeam[]> {
    return this.unwrap(this.get(`/api/workspaces/${slug}/rbac/teams/`));
  }

  createTeam(slug: string, data: Record<string, unknown>) {
    return this.unwrap<TTeam>(this.post(`/api/workspaces/${slug}/rbac/teams/`, data));
  }

  updateTeam(slug: string, id: string, data: Record<string, unknown>) {
    return this.unwrap<TTeam>(this.patch(`/api/workspaces/${slug}/rbac/teams/${id}/`, data));
  }

  deleteTeam(slug: string, id: string) {
    return this.delete(`/api/workspaces/${slug}/rbac/teams/${id}/`);
  }

  getTodoTemplates(slug: string): Promise<TTodoTemplate[]> {
    return this.unwrap(this.get(`/api/workspaces/${slug}/recurring/templates/`));
  }

  createTodoTemplate(slug: string, data: Record<string, unknown>) {
    return this.unwrap<TTodoTemplate>(this.post(`/api/workspaces/${slug}/recurring/templates/`, data));
  }

  deleteTodoTemplate(slug: string, id: string) {
    return this.delete(`/api/workspaces/${slug}/recurring/templates/${id}/`);
  }

  generateTodos(slug: string): Promise<{ generated_periods: number; generated_items: number }> {
    return this.unwrap(this.post(`/api/workspaces/${slug}/recurring/generate/`));
  }

  getTodos(slug: string, params: Record<string, string> = {}): Promise<TTodoPeriod[]> {
    const query = new URLSearchParams(params).toString();
    return this.unwrap(this.get(`/api/workspaces/${slug}/recurring/todos/${query ? `?${query}` : ""}`));
  }

  updateTodoItem(slug: string, periodId: string, itemId: string, data: { is_completed: boolean; notes?: string }) {
    return this.unwrap(this.patch(`/api/workspaces/${slug}/recurring/todos/${periodId}/items/${itemId}/`, data));
  }

  getRecurringSummary(slug: string): Promise<{ summary: Record<string, unknown>[] }> {
    return this.unwrap(this.get(`/api/workspaces/${slug}/recurring/summary/`));
  }

  getFrameworks(slug: string): Promise<TFramework[]> {
    return this.unwrap(this.get(`/api/workspaces/${slug}/mee/frameworks/`));
  }

  createFramework(slug: string, data: Record<string, unknown>) {
    return this.unwrap<TFramework>(this.post(`/api/workspaces/${slug}/mee/frameworks/`, data));
  }

  deleteFramework(slug: string, id: string) {
    return this.delete(`/api/workspaces/${slug}/mee/frameworks/${id}/`);
  }

  getIndicators(slug: string): Promise<TIndicator[]> {
    return this.unwrap(this.get(`/api/workspaces/${slug}/mee/indicators/`));
  }

  createIndicator(slug: string, data: Record<string, unknown>) {
    return this.unwrap<TIndicator>(this.post(`/api/workspaces/${slug}/mee/indicators/`, data));
  }

  deleteIndicator(slug: string, id: string) {
    return this.delete(`/api/workspaces/${slug}/mee/indicators/${id}/`);
  }

  getPeriods(slug: string): Promise<TMEPeriod[]> {
    return this.unwrap(this.get(`/api/workspaces/${slug}/mee/periods/`));
  }

  createPeriod(slug: string, data: Record<string, unknown>) {
    return this.unwrap<TMEPeriod>(this.post(`/api/workspaces/${slug}/mee/periods/`, data));
  }

  updatePeriod(slug: string, id: string, data: Record<string, unknown>) {
    return this.unwrap<TMEPeriod>(this.patch(`/api/workspaces/${slug}/mee/periods/${id}/`, data));
  }

  deletePeriod(slug: string, id: string) {
    return this.delete(`/api/workspaces/${slug}/mee/periods/${id}/`);
  }

  getTargets(slug: string): Promise<TTarget[]> {
    return this.unwrap(this.get(`/api/workspaces/${slug}/mee/targets/`));
  }

  createTarget(slug: string, data: Record<string, unknown>) {
    return this.unwrap<TTarget>(this.post(`/api/workspaces/${slug}/mee/targets/`, data));
  }

  deleteTarget(slug: string, id: string) {
    return this.delete(`/api/workspaces/${slug}/mee/targets/${id}/`);
  }

  getEvaluations(slug: string, params: Record<string, string> = {}): Promise<TEvaluation[]> {
    const query = new URLSearchParams(params).toString();
    return this.unwrap(this.get(`/api/workspaces/${slug}/mee/evaluations/${query ? `?${query}` : ""}`));
  }

  submitEvaluation(
    slug: string,
    id: string,
    data: { actual_value?: string; actual_text?: string; notes?: string; evidence_url?: string }
  ) {
    return this.unwrap<TEvaluation>(this.post(`/api/workspaces/${slug}/mee/evaluations/${id}/submit/`, data));
  }

  reviewEvaluation(slug: string, id: string, data: { decision: "approve" | "reject"; review_notes?: string }) {
    return this.unwrap<TEvaluation>(this.post(`/api/workspaces/${slug}/mee/evaluations/${id}/review/`, data));
  }

  getMEEReport(slug: string, params: Record<string, string> = {}): Promise<TMEEReport> {
    const query = new URLSearchParams(params).toString();
    return this.unwrap(this.get(`/api/workspaces/${slug}/mee/reports/summary/${query ? `?${query}` : ""}`));
  }
}
