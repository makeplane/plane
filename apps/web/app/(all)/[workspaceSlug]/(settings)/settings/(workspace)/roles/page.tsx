import { useCallback, useEffect, useMemo, useState } from "react";
import { observer } from "mobx-react";
import { useParams } from "next/navigation";
import { useTranslation } from "@plane/i18n";
import { Button } from "@makeplane/propel/components/button";
import { setToast } from "@plane/blocks/toast";
import type {
  TCompanyType,
  TCreateMemberResult,
  TDirectoryMember,
  TMember,
  TPermission,
  TPermissionGroup,
  TRole,
  TTeam,
} from "@/services/governance.service";
import { GovernanceService } from "@/services/governance.service";
// components
import { PageHead } from "@/components/core/page-title";
import { SettingsContentWrapper } from "@/components/settings/content-wrapper";
import { SettingsHeading } from "@/components/settings/heading";
// local imports
import { RolesWorkspaceSettingsHeader } from "./header";

const service = new GovernanceService();
const BASE_ROLE_OPTIONS = [20, 15, 5];
const inputClass = "h-9 w-full rounded-md border border-subtle bg-surface-1 px-3 text-body-sm text-primary outline-none focus:border-accent-primary";
const labelClass = "text-body-xs-medium text-secondary";
const emptyRoleForm = {
  id: "",
  name: "",
  description: "",
  color: "#2563EB",
  base_role: 15,
  is_it_admin: false,
  permission_keys: [] as string[],
  permission_group_ids: [] as string[],
};

const GovernanceRolesPage = observer(function GovernanceRolesPage() {
  const { workspaceSlug } = useParams();
  const slug = workspaceSlug?.toString() ?? "";
  const { t } = useTranslation();

  const [permissions, setPermissions] = useState<TPermission[]>([]);
  const [groups, setGroups] = useState<TPermissionGroup[]>([]);
  const [roles, setRoles] = useState<TRole[]>([]);
  const [members, setMembers] = useState<TMember[]>([]);
  const [teams, setTeams] = useState<TTeam[]>([]);
  const [directory, setDirectory] = useState<TDirectoryMember[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [applyingTemplate, setApplyingTemplate] = useState(false);
  const [activeTab, setActiveTab] = useState<"company" | "roles" | "permissions">("company");
  const [companyTypes, setCompanyTypes] = useState<TCompanyType[]>([]);
  const [currentCompanyType, setCurrentCompanyType] = useState<{ key: string; name: string } | null>(null);
  const [selectedCompanyKey, setSelectedCompanyKey] = useState<string>("");
  const [applyingCompany, setApplyingCompany] = useState(false);

  const [showRoleForm, setShowRoleForm] = useState(false);
  const [roleForm, setRoleForm] = useState(emptyRoleForm);
  const [showGroupForm, setShowGroupForm] = useState(false);
  const [groupForm, setGroupForm] = useState({ id: "", name: "", description: "", permission_keys: [] as string[] });
  const [showTeamForm, setShowTeamForm] = useState(false);
  const [teamForm, setTeamForm] = useState({ id: "", name: "", description: "", member_ids: [] as string[] });
  const [showMemberForm, setShowMemberForm] = useState(false);
  const [memberForm, setMemberForm] = useState({
    email: "",
    role_id: "",
    member_type: "member" as "admin" | "member" | "guest",
  });
  const [memberCredentials, setMemberCredentials] = useState<TCreateMemberResult | null>(null);

  const notifyError = useCallback(
    (err: unknown) => {
      const message =
        typeof err === "object" && err && "error" in err
          ? String((err as { error?: string }).error)
          : JSON.stringify(err);
      setError(message);
      setToast({ type: "error", title: t("error"), message });
    },
    [t]
  );

  const loadAll = useCallback(async () => {
    if (!slug) return;
    const results = await Promise.allSettled([
      service.getPermissions(slug),
      service.getPermissionGroups(slug),
      service.getRoles(slug),
      service.getMembers(slug),
      service.getTeams(slug),
      service.getDirectory(slug),
      service.getCompanyTypes(slug),
    ]);
    if (results[0].status === "fulfilled") setPermissions(results[0].value.permissions);
    if (results[1].status === "fulfilled") setGroups(results[1].value);
    if (results[2].status === "fulfilled") setRoles(results[2].value);
    if (results[3].status === "fulfilled") setMembers(results[3].value);
    if (results[4].status === "fulfilled") setTeams(results[4].value);
    if (results[5].status === "fulfilled") setDirectory(results[5].value);
    if (results[6].status === "fulfilled") {
      const companyData = results[6].value;
      setCompanyTypes(companyData.company_types);
      setCurrentCompanyType(companyData.current ? { key: companyData.current.key, name: companyData.current.name } : null);
      setSelectedCompanyKey((previous) => previous || companyData.current?.key || companyData.company_types[0]?.key || "");
    }
    const rejected = results.find((result) => result.status === "rejected") as PromiseRejectedResult | undefined;
    if (rejected) {
      setError(t("governance.no_access"));
    } else {
      setError(null);
    }
  }, [slug, t]);

  useEffect(() => {
    void loadAll();
  }, [loadAll]);

  const groupedPermissions = useMemo(() => {
    const map = new Map<string, TPermission[]>();
    for (const permission of permissions) {
      const list = map.get(permission.module) ?? [];
      list.push(permission);
      map.set(permission.module, list);
    }
    return Array.from(map.entries());
  }, [permissions]);

  const toggleKey = (list: string[], key: string) =>
    list.includes(key) ? list.filter((item) => item !== key) : [...list, key];

  const baseRoleLabel = (value: number) => {
    if (value === 20) return t("governance.base_role_admin");
    if (value === 15) return t("governance.base_role_member");
    return t("governance.base_role_guest");
  };

  const applyCompanyType = async () => {
    if (!selectedCompanyKey) return;
    try {
      setApplyingCompany(true);
      await service.applyCompanyType(slug, selectedCompanyKey);
      setToast({ type: "success", title: t("success"), message: t("governance.company_template_applied") });
      await loadAll();
    } catch (err) {
      notifyError(err);
    } finally {
      setApplyingCompany(false);
    }
  };

  const applyTemplate = async () => {
    try {
      setApplyingTemplate(true);
      await service.applyRoleTemplate(slug);
      setToast({ type: "success", title: t("success"), message: t("governance.template_applied") });
      await loadAll();
    } catch (err) {
      notifyError(err);
    } finally {
      setApplyingTemplate(false);
    }
  };

  const submitRole = async () => {
    try {
      const payload = {
        name: roleForm.name,
        description: roleForm.description,
        color: roleForm.color,
        base_role: roleForm.base_role,
        is_it_admin: roleForm.is_it_admin,
        permission_keys: roleForm.permission_keys,
        permission_group_ids: roleForm.permission_group_ids,
      };
      if (roleForm.id) await service.updateRole(slug, roleForm.id, payload);
      else await service.createRole(slug, payload);
      setRoleForm(emptyRoleForm);
      setShowRoleForm(false);
      setToast({ type: "success", title: t("success"), message: t("governance.role_name") });
      await loadAll();
    } catch (err) {
      notifyError(err);
    }
  };

  const editRole = (role: TRole) => {
    setRoleForm({
      id: role.id,
      name: role.name,
      description: role.description,
      color: role.color,
      base_role: role.base_role,
      is_it_admin: role.is_it_admin,
      permission_keys: role.permissions,
      permission_group_ids: role.permission_groups.map((group) => group.id),
    });
    setShowRoleForm(true);
  };

  const submitGroup = async () => {
    try {
      const payload = {
        name: groupForm.name,
        description: groupForm.description,
        permission_keys: groupForm.permission_keys,
      };
      if (groupForm.id) await service.updatePermissionGroup(slug, groupForm.id, payload);
      else await service.createPermissionGroup(slug, payload);
      setGroupForm({ id: "", name: "", description: "", permission_keys: [] });
      setShowGroupForm(false);
      await loadAll();
    } catch (err) {
      notifyError(err);
    }
  };

  const editGroup = (group: TPermissionGroup) => {
    setGroupForm({ id: group.id, name: group.name, description: group.description, permission_keys: group.permissions });
    setShowGroupForm(true);
  };

  const submitTeam = async () => {
    try {
      const payload = {
        name: teamForm.name,
        description: teamForm.description,
        member_entries: teamForm.member_ids.map((memberId) => ({ member_id: memberId })),
      };
      if (teamForm.id) await service.updateTeam(slug, teamForm.id, payload);
      else await service.createTeam(slug, payload);
      setTeamForm({ id: "", name: "", description: "", member_ids: [] });
      setShowTeamForm(false);
      await loadAll();
    } catch (err) {
      notifyError(err);
    }
  };

  const editTeam = (team: TTeam) => {
    setTeamForm({
      id: team.id,
      name: team.name,
      description: team.description,
      member_ids: team.members.map((member) => member.member_id),
    });
    setShowTeamForm(true);
  };

  const downloadCredentialPdf = (credentials: TCreateMemberResult) => {
    const binary = window.atob(credentials.credential_pdf_base64);
    const bytes = new Uint8Array(binary.length);
    for (let index = 0; index < binary.length; index += 1) {
      bytes[index] = binary.charCodeAt(index);
    }
    const blob = new Blob([bytes], { type: "application/pdf" });
    const url = window.URL.createObjectURL(blob);
    const link = document.createElement("a");
    link.href = url;
    link.download = credentials.credential_pdf_filename;
    document.body.appendChild(link);
    link.click();
    link.remove();
    window.URL.revokeObjectURL(url);
  };

  const submitMember = async () => {
    try {
      const result = await service.createMember(slug, memberForm);
      setMemberCredentials(result);
      setMemberForm({ email: "", role_id: "", member_type: "member" });
      setShowMemberForm(false);
      downloadCredentialPdf(result);
      setToast({ type: "success", title: t("success"), message: t("governance.member_created") });
      await loadAll();
    } catch (err) {
      notifyError(err);
    }
  };

  const pageTitle = t("governance.roles");

  return (
    <SettingsContentWrapper header={<RolesWorkspaceSettingsHeader />} hugging>
      <PageHead title={pageTitle} />
      <div className="flex w-full flex-col gap-y-8">
        <SettingsHeading
          title={t("governance.roles")}
          description={t("governance.section_roles")}
          control={
            <Button
              variant="primary"
              size="md"
              stretch="auto"
              loading={applyingTemplate}
              label={t("governance.apply_template")}
              onClick={() => void applyTemplate()}
            />
          }
        />

        {error && (
          <div className="rounded-md border border-danger-subtle bg-danger-subtle px-3 py-2 text-body-xs-regular text-danger-primary">
            {error}
          </div>
        )}

        <div className="flex items-center gap-1 border-b border-subtle">
          {([
            ["company", t("governance.tab_company_type")],
            ["roles", t("governance.tab_roles")],
            ["permissions", t("governance.tab_permissions")],
          ] as const).map(([key, label]) => (
            <button
              key={key}
              type="button"
              onClick={() => setActiveTab(key)}
              className={`-mb-px border-b-2 px-3 py-2 text-body-sm-medium ${
                activeTab === key
                  ? "border-accent-primary text-primary"
                  : "border-transparent text-secondary hover:text-primary"
              }`}
            >
              {label}
            </button>
          ))}
        </div>

        {activeTab === "company" && (
          <section className="flex flex-col gap-4">
            <div className="flex flex-col gap-1">
              <h3 className="text-h5-medium text-primary">{t("governance.current_company_type")}</h3>
              <p className="text-body-xs-regular text-tertiary">
                {currentCompanyType ? currentCompanyType.name : t("governance.no_company_type_selected")}
              </p>
            </div>
            <div className="grid gap-3 md:grid-cols-2 xl:grid-cols-3">
              {companyTypes.map((company) => (
                <button
                  key={company.key}
                  type="button"
                  onClick={() => setSelectedCompanyKey(company.key)}
                  className={`flex flex-col gap-1 rounded-lg border p-4 text-left transition-colors ${
                    selectedCompanyKey === company.key
                      ? "border-accent-primary bg-layer-1/50"
                      : "border-subtle bg-surface-1 hover:bg-layer-1/40"
                  }`}
                >
                  <span className="text-body-sm-medium text-primary">{company.name}</span>
                  <span className="text-body-xs text-tertiary">{company.description}</span>
                  <span className="mt-1 text-body-xs text-secondary">
                    {company.roles.length} {t("governance.tab_roles")} · {company.groups.length}{" "}
                    {t("governance.permission_groups")}
                  </span>
                </button>
              ))}
            </div>
            {selectedCompanyKey && (() => {
              const selected = companyTypes.find((company) => company.key === selectedCompanyKey);
              if (!selected) return null;
              return (
                <div className="flex flex-col gap-4 rounded-lg border border-subtle bg-surface-1 p-4">
                  <div className="flex flex-col gap-1">
                    <h4 className="text-body-sm-medium text-primary">{selected.name}</h4>
                    <p className="text-body-xs-regular text-tertiary">{selected.description}</p>
                  </div>
                  <div className="grid gap-5 md:grid-cols-2">
                    <div className="flex flex-col gap-2">
                      <span className={labelClass}>{t("governance.template_roles")}</span>
                      <div className="flex flex-col gap-1.5">
                        {selected.roles.map((role) => (
                          <div key={role.name} className="text-body-xs">
                            <span className="text-body-xs-medium text-primary">{role.name}</span>
                            <span className="text-tertiary"> — {role.description}</span>
                          </div>
                        ))}
                      </div>
                    </div>
                    <div className="flex flex-col gap-2">
                      <span className={labelClass}>{t("governance.template_groups")}</span>
                      <div className="flex flex-wrap gap-2">
                        {selected.groups.map((group) => (
                          <span
                            key={group}
                            className="rounded-md border border-subtle px-2 py-1 text-body-xs text-secondary"
                          >
                            {group}
                          </span>
                        ))}
                      </div>
                    </div>
                  </div>
                  <p className="text-body-xs text-tertiary">{t("governance.company_template_apply_hint")}</p>
                  <div className="flex items-center justify-end">
                    <Button
                      variant="primary"
                      size="md"
                      stretch="auto"
                      loading={applyingCompany}
                      label={applyingCompany ? t("governance.applying") : t("governance.apply_company_template")}
                      onClick={() => void applyCompanyType()}
                    />
                  </div>
                </div>
              );
            })()}
          </section>
        )}

        {activeTab === "roles" && (
        <>
        <section className="flex flex-col gap-3">
          <div className="flex items-center justify-between">
            <h3 className="text-h5-medium text-primary">{t("governance.roles_list")}</h3>
            <Button
              variant="secondary"
              size="sm"
              stretch="auto"
              label={t("governance.new_role")}
              onClick={() => {
                setRoleForm(emptyRoleForm);
                setShowRoleForm(true);
              }}
            />
          </div>
          <div className="overflow-hidden rounded-lg border border-subtle bg-surface-1">
            {showRoleForm && (
              <div className="flex flex-col gap-5 border-b border-subtle p-5">
                <div className="grid gap-4 md:grid-cols-2">
                  <div className="flex flex-col gap-1">
                    <label className={labelClass} htmlFor="role-name">
                      {t("governance.role_name")}
                    </label>
                    <input
                      id="role-name"
                      className={inputClass}
                      value={roleForm.name}
                      onChange={(event) => setRoleForm({ ...roleForm, name: event.target.value })}
                    />
                  </div>
                  <div className="flex flex-col gap-1">
                    <label className={labelClass} htmlFor="role-description">
                      {t("governance.role_description")}
                    </label>
                    <input
                      id="role-description"
                      className={inputClass}
                      value={roleForm.description}
                      onChange={(event) => setRoleForm({ ...roleForm, description: event.target.value })}
                    />
                  </div>
                  <div className="flex flex-col gap-1">
                    <label className={labelClass} htmlFor="role-base-role">
                      {t("governance.base_role")}
                    </label>
                    <select
                      id="role-base-role"
                      className={inputClass}
                      value={roleForm.base_role}
                      onChange={(event) => setRoleForm({ ...roleForm, base_role: Number(event.target.value) })}
                    >
                      {BASE_ROLE_OPTIONS.map((value) => (
                        <option key={value} value={value}>
                          {baseRoleLabel(value)}
                        </option>
                      ))}
                    </select>
                  </div>
                  <div className="flex flex-col gap-1">
                    <label className={labelClass} htmlFor="role-color">
                      {t("governance.color")}
                    </label>
                    <input
                      id="role-color"
                      type="color"
                      className="h-9 w-full cursor-pointer rounded-md border border-subtle bg-surface-1 p-1"
                      value={roleForm.color}
                      onChange={(event) => setRoleForm({ ...roleForm, color: event.target.value })}
                    />
                  </div>
                </div>

                <label className="flex items-center gap-2 text-body-xs-medium text-secondary">
                  <input
                    type="checkbox"
                    className="size-3.5 rounded border-subtle"
                    checked={roleForm.is_it_admin}
                    onChange={(event) => setRoleForm({ ...roleForm, is_it_admin: event.target.checked })}
                  />
                  {t("governance.it_admin_access")}
                </label>
                <div className="grid gap-5 md:grid-cols-2">
                  <div className="flex flex-col gap-2">
                    <span className={labelClass}>{t("governance.permission_groups")}</span>
                    <div className="flex flex-col gap-1.5 rounded-md border border-subtle p-3">
                      {groups.map((group) => (
                        <label key={group.id} className="flex items-center gap-2 text-body-xs text-secondary">
                          <input
                            type="checkbox"
                            className="size-3.5 rounded border-subtle"
                            checked={roleForm.permission_group_ids.includes(group.id)}
                            onChange={() =>
                              setRoleForm({
                                ...roleForm,
                                permission_group_ids: toggleKey(roleForm.permission_group_ids, group.id),
                              })
                            }
                          />
                          <span className="text-body-xs-medium text-primary">{group.name}</span>
                          <span className="text-tertiary">({group.permissions.length})</span>
                        </label>
                      ))}
                    </div>
                  </div>
                  <div className="flex flex-col gap-2">
                    <span className={labelClass}>{t("governance.permissions")}</span>
                    <div className="max-h-64 overflow-y-auto rounded-md border border-subtle p-3">
                      {groupedPermissions.map(([module, items]) => (
                        <div key={module} className="mb-3 last:mb-0">
                          <div className="mb-1 text-body-xs-semibold uppercase tracking-wide text-tertiary">{module}</div>
                          <div className="flex flex-col gap-1">
                            {items.map((permission) => (
                              <label key={permission.key} className="flex items-center gap-2 text-body-xs text-secondary">
                                <input
                                  type="checkbox"
                                  className="size-3.5 rounded border-subtle"
                                  checked={roleForm.permission_keys.includes(permission.key)}
                                  onChange={() =>
                                    setRoleForm({
                                      ...roleForm,
                                      permission_keys: toggleKey(roleForm.permission_keys, permission.key),
                                    })
                                  }
                                />
                                {permission.name}
                              </label>
                            ))}
                          </div>
                        </div>
                      ))}
                    </div>
                  </div>
                </div>

                <div className="flex items-center justify-end gap-2">
                  <Button
                    variant="secondary"
                    size="sm"
                    stretch="auto"
                    label={t("governance.cancel")}
                    onClick={() => {
                      setShowRoleForm(false);
                      setRoleForm(emptyRoleForm);
                    }}
                  />
                  <Button
                    variant="primary"
                    size="sm"
                    stretch="auto"
                    label={roleForm.id ? t("governance.save") : t("governance.create_role")}
                    onClick={() => void submitRole()}
                  />
                </div>
              </div>
            )}
            {roles.map((role) => (
              <div
                key={role.id}
                className="flex items-center justify-between gap-4 border-b border-subtle px-4 py-3 last:border-b-0"
              >
                <div className="flex min-w-0 items-start gap-3">
                  <span className="mt-1.5 size-2.5 shrink-0 rounded-full" style={{ backgroundColor: role.color }} />
                  <div className="flex min-w-0 flex-col gap-0.5">
                    <div className="flex flex-wrap items-center gap-2">
                      <span className="text-body-sm-medium text-primary">{role.name}</span>
                      <span className="rounded border border-subtle px-1.5 py-0.5 text-body-xs text-tertiary">
                        {baseRoleLabel(role.base_role)}
                      </span>
                      <span className="text-body-xs text-tertiary">
                        {role.permissions.length} {t("governance.permissions")}
                      </span>
                    </div>
                    {role.description && <span className="text-body-xs text-tertiary">{role.description}</span>}
                  </div>
                </div>
                <div className="flex shrink-0 items-center gap-3">
                  <button
                    type="button"
                    className="text-body-xs-medium text-accent-primary hover:underline"
                    onClick={() => editRole(role)}
                  >
                    {t("governance.edit")}
                  </button>
                  {!role.is_default && (
                    <button
                      type="button"
                      className="text-body-xs-medium text-danger-primary hover:underline"
                      onClick={() =>
                        void service
                          .deleteRole(slug, role.id)
                          .then(loadAll)
                          .catch(notifyError)
                      }
                    >
                      {t("governance.delete")}
                    </button>
                  )}
                </div>
              </div>
            ))}
          </div>
        </section>

        </>
        )}

        {activeTab === "permissions" && (
        <>
        <section className="flex flex-col gap-3">
          <div className="flex items-center justify-between">
            <h3 className="text-h5-medium text-primary">{t("governance.permission_groups")}</h3>
            <Button
              variant="secondary"
              size="sm"
              stretch="auto"
              label={t("governance.new_group")}
              onClick={() => {
                setGroupForm({ id: "", name: "", description: "", permission_keys: [] });
                setShowGroupForm(true);
              }}
            />
          </div>
          <div className="overflow-hidden rounded-lg border border-subtle bg-surface-1">
            {showGroupForm && (
              <div className="flex flex-col gap-4 border-b border-subtle p-5">
                <div className="grid gap-4 md:grid-cols-2">
                  <div className="flex flex-col gap-1">
                    <label className={labelClass} htmlFor="group-name">
                      {t("governance.group_name")}
                    </label>
                    <input
                      id="group-name"
                      className={inputClass}
                      value={groupForm.name}
                      onChange={(event) => setGroupForm({ ...groupForm, name: event.target.value })}
                    />
                  </div>
                  <div className="flex flex-col gap-1">
                    <label className={labelClass} htmlFor="group-description">
                      {t("governance.group_description")}
                    </label>
                    <input
                      id="group-description"
                      className={inputClass}
                      value={groupForm.description}
                      onChange={(event) => setGroupForm({ ...groupForm, description: event.target.value })}
                    />
                  </div>
                </div>
                <div className="max-h-52 overflow-y-auto rounded-md border border-subtle p-3">
                  {groupedPermissions.map(([module, items]) => (
                    <div key={module} className="mb-3 last:mb-0">
                      <div className="mb-1 text-body-xs-semibold uppercase tracking-wide text-tertiary">{module}</div>
                      <div className="flex flex-wrap gap-x-4 gap-y-1">
                        {items.map((permission) => (
                          <label key={permission.key} className="flex items-center gap-2 text-body-xs text-secondary">
                            <input
                              type="checkbox"
                              className="size-3.5 rounded border-subtle"
                              checked={groupForm.permission_keys.includes(permission.key)}
                              onChange={() =>
                                setGroupForm({
                                  ...groupForm,
                                  permission_keys: toggleKey(groupForm.permission_keys, permission.key),
                                })
                              }
                            />
                            {permission.name}
                          </label>
                        ))}
                      </div>
                    </div>
                  ))}
                </div>
                <div className="flex items-center justify-end gap-2">
                  <Button
                    variant="secondary"
                    size="sm"
                    stretch="auto"
                    label={t("governance.cancel")}
                    onClick={() => setShowGroupForm(false)}
                  />
                  <Button
                    variant="primary"
                    size="sm"
                    stretch="auto"
                    label={groupForm.id ? t("governance.save") : t("governance.create_group")}
                    onClick={() => void submitGroup()}
                  />
                </div>
              </div>
            )}
            {groups.map((group) => (
              <div
                key={group.id}
                className="flex items-center justify-between gap-4 border-b border-subtle px-4 py-2.5 last:border-b-0"
              >
                <div className="flex min-w-0 flex-col gap-0.5">
                  <span className="text-body-sm-medium text-primary">{group.name}</span>
                  <span className="text-body-xs text-tertiary">
                    {group.description || `${group.permissions.length} ${t("governance.permissions")}`}
                  </span>
                </div>
                <div className="flex shrink-0 items-center gap-3">
                  <button
                    type="button"
                    className="text-body-xs-medium text-accent-primary hover:underline"
                    onClick={() => editGroup(group)}
                  >
                    {t("governance.edit")}
                  </button>
                  <button
                    type="button"
                    className="text-body-xs-medium text-danger-primary hover:underline"
                    onClick={() =>
                      void service
                        .deletePermissionGroup(slug, group.id)
                        .then(loadAll)
                        .catch(notifyError)
                    }
                  >
                    {t("governance.delete")}
                  </button>
                </div>
              </div>
            ))}
          </div>
        </section>

        <section className="flex flex-col gap-3">
          <h3 className="text-h5-medium text-primary">{t("governance.permission_catalog")}</h3>
          <div className="overflow-hidden rounded-lg border border-subtle bg-surface-1">
            {groupedPermissions.map(([module, items]) => (
              <div key={module} className="border-b border-subtle px-4 py-3 last:border-b-0">
                <div className="mb-1 text-body-xs-semibold uppercase tracking-wide text-tertiary">{module}</div>
                <div className="flex flex-wrap gap-x-4 gap-y-1">
                  {items.map((permission) => (
                    <span key={permission.key} className="text-body-xs text-secondary">
                      {permission.name}
                    </span>
                  ))}
                </div>
              </div>
            ))}
          </div>
        </section>
        </>
        )}

        {activeTab === "roles" && (
        <>
        <section className="flex flex-col gap-3">
          <div className="flex items-center justify-between">
            <h3 className="text-h5-medium text-primary">{t("governance.members_list")}</h3>
            <Button
              variant="secondary"
              size="sm"
              stretch="auto"
              label={t("governance.new_member")}
              onClick={() => setShowMemberForm(true)}
            />
          </div>
          {memberCredentials && (
            <div className="flex flex-col gap-3 rounded-lg border border-subtle bg-layer-1/40 p-4">
              <div className="text-body-sm-medium text-primary">{t("governance.member_created")}</div>
              <div className="grid gap-2 text-body-xs text-secondary md:grid-cols-2">
                <div>
                  <span className={labelClass}>{t("governance.member_email")}: </span>
                  <span className="text-primary">{memberCredentials.email}</span>
                </div>
                <div>
                  <span className={labelClass}>{t("governance.temporary_password")}: </span>
                  <span className="font-mono text-primary">{memberCredentials.temporary_password}</span>
                </div>
                <div>
                  <span className={labelClass}>{t("governance.expires_at")}: </span>
                  <span className="text-primary">{new Date(memberCredentials.expires_at).toLocaleString()}</span>
                </div>
                <div>
                  <span className={labelClass}>{t("governance.assign_role")}: </span>
                  <span className="text-primary">{memberCredentials.role.name}</span>
                </div>
              </div>
              <p className="text-body-xs text-tertiary">{t("governance.credential_guide")}</p>
              <div>
                <Button
                  variant="primary"
                  size="sm"
                  stretch="auto"
                  label={t("governance.download_pdf")}
                  onClick={() => downloadCredentialPdf(memberCredentials)}
                />
              </div>
            </div>
          )}
          <div className="overflow-hidden rounded-lg border border-subtle bg-surface-1">
            {showMemberForm && (
              <div className="flex flex-col gap-4 border-b border-subtle p-5">
                <div className="grid gap-4 md:grid-cols-3">
                  <div className="flex flex-col gap-1">
                    <label className={labelClass} htmlFor="new-member-email">
                      {t("governance.member_email")}
                    </label>
                    <input
                      id="new-member-email"
                      type="email"
                      className={inputClass}
                      value={memberForm.email}
                      onChange={(event) => setMemberForm({ ...memberForm, email: event.target.value })}
                    />
                  </div>
                  <div className="flex flex-col gap-1">
                    <label className={labelClass} htmlFor="new-member-role">
                      {t("governance.assign_role")}
                    </label>
                    <select
                      id="new-member-role"
                      className={inputClass}
                      value={memberForm.role_id}
                      onChange={(event) => setMemberForm({ ...memberForm, role_id: event.target.value })}
                    >
                      <option value="">{t("governance.assign_role")}</option>
                      {roles.map((role) => (
                        <option key={role.id} value={role.id}>
                          {role.name}
                        </option>
                      ))}
                    </select>
                  </div>
                  <div className="flex flex-col gap-1">
                    <label className={labelClass} htmlFor="new-member-type">
                      {t("governance.member_access_type")}
                    </label>
                    <select
                      id="new-member-type"
                      className={inputClass}
                      value={memberForm.member_type}
                      onChange={(event) =>
                        setMemberForm({
                          ...memberForm,
                          member_type: event.target.value as "admin" | "member" | "guest",
                        })
                      }
                    >
                      <option value="member">{t("governance.access_type_member")}</option>
                      <option value="guest">{t("governance.access_type_guest")}</option>
                      <option value="admin">{t("governance.access_type_admin")}</option>
                    </select>
                  </div>
                </div>
                <div className="flex items-center justify-end gap-2">
                  <Button
                    variant="secondary"
                    size="sm"
                    stretch="auto"
                    label={t("governance.cancel")}
                    onClick={() => {
                      setShowMemberForm(false);
                      setMemberForm({ email: "", role_id: "", member_type: "member" });
                    }}
                  />
                  <Button
                    variant="primary"
                    size="sm"
                    stretch="auto"
                    label={t("governance.create_member")}
                    disabled={!memberForm.email || !memberForm.role_id}
                    onClick={() => void submitMember()}
                  />
                </div>
              </div>
            )}
            {members.map((member) => (
              <div
                key={member.user_id}
                className="flex items-center justify-between gap-4 border-b border-subtle px-4 py-3 last:border-b-0"
              >
                <div className="flex min-w-0 flex-col gap-0.5">
                  <span className="text-body-sm-medium text-primary">{member.display_name}</span>
                  <span className="text-body-xs text-tertiary">{member.email}</span>
                </div>
                <select
                  className="h-9 w-56 shrink-0 rounded-md border border-subtle bg-surface-1 px-3 text-body-sm text-primary outline-none focus:border-accent-primary disabled:opacity-60"
                  value={member.role?.id ?? ""}
                  disabled={member.is_owner}
                  onChange={(event) => {
                    const roleId = event.target.value || null;
                    void service
                      .updateMemberRole(slug, member.user_id, roleId)
                      .then(loadAll)
                      .catch(notifyError);
                  }}
                >
                  <option value="">{t("governance.no_role")}</option>
                  {roles.map((role) => (
                    <option key={role.id} value={role.id}>
                      {role.name}
                    </option>
                  ))}
                </select>
              </div>
            ))}
          </div>
        </section>

        <section className="flex flex-col gap-3">
          <div className="flex items-center justify-between">
            <h3 className="text-h5-medium text-primary">{t("governance.teams")}</h3>
            <Button
              variant="secondary"
              size="sm"
              stretch="auto"
              label={t("governance.new_team")}
              onClick={() => {
                setTeamForm({ id: "", name: "", description: "", member_ids: [] });
                setShowTeamForm(true);
              }}
            />
          </div>
          <div className="overflow-hidden rounded-lg border border-subtle bg-surface-1">
            {showTeamForm && (
              <div className="flex flex-col gap-4 border-b border-subtle p-5">
                <div className="grid gap-4 md:grid-cols-2">
                  <div className="flex flex-col gap-1">
                    <label className={labelClass} htmlFor="team-name">
                      {t("governance.team_name")}
                    </label>
                    <input
                      id="team-name"
                      className={inputClass}
                      value={teamForm.name}
                      onChange={(event) => setTeamForm({ ...teamForm, name: event.target.value })}
                    />
                  </div>
                  <div className="flex flex-col gap-1">
                    <label className={labelClass} htmlFor="team-description">
                      {t("governance.team_description")}
                    </label>
                    <input
                      id="team-description"
                      className={inputClass}
                      value={teamForm.description}
                      onChange={(event) => setTeamForm({ ...teamForm, description: event.target.value })}
                    />
                  </div>
                </div>
                <div className="flex flex-col gap-1">
                  <span className={labelClass}>{t("governance.team_members")}</span>
                  <div className="flex flex-wrap gap-x-4 gap-y-2 rounded-md border border-subtle p-3">
                    {directory.map((member) => (
                      <label key={member.user_id} className="flex items-center gap-2 text-body-xs text-secondary">
                        <input
                          type="checkbox"
                          className="size-3.5 rounded border-subtle"
                          checked={teamForm.member_ids.includes(member.user_id)}
                          onChange={() =>
                            setTeamForm({ ...teamForm, member_ids: toggleKey(teamForm.member_ids, member.user_id) })
                          }
                        />
                        {member.display_name}
                      </label>
                    ))}
                  </div>
                </div>
                <div className="flex items-center justify-end gap-2">
                  <Button
                    variant="secondary"
                    size="sm"
                    stretch="auto"
                    label={t("governance.cancel")}
                    onClick={() => setShowTeamForm(false)}
                  />
                  <Button
                    variant="primary"
                    size="sm"
                    stretch="auto"
                    label={teamForm.id ? t("governance.save") : t("governance.create_team")}
                    onClick={() => void submitTeam()}
                  />
                </div>
              </div>
            )}
            {teams.length === 0 && !showTeamForm ? (
              <div className="px-4 py-3 text-body-xs text-tertiary">{t("governance.section_teams")}</div>
            ) : (
              teams.map((team) => (
                <div
                  key={team.id}
                  className="flex items-center justify-between gap-4 border-b border-subtle px-4 py-3 last:border-b-0"
                >
                  <div className="flex min-w-0 flex-col gap-0.5">
                    <span className="text-body-sm-medium text-primary">{team.name}</span>
                    <span className="truncate text-body-xs text-tertiary">
                      {team.members.map((member) => member.display_name).join(", ")}
                    </span>
                  </div>
                  <div className="flex shrink-0 items-center gap-3">
                    <button
                      type="button"
                      className="text-body-xs-medium text-accent-primary hover:underline"
                      onClick={() => editTeam(team)}
                    >
                      {t("governance.edit")}
                    </button>
                    <button
                      type="button"
                      className="text-body-xs-medium text-danger-primary hover:underline"
                      onClick={() =>
                        void service
                          .deleteTeam(slug, team.id)
                          .then(loadAll)
                          .catch(notifyError)
                      }
                    >
                      {t("governance.delete")}
                    </button>
                  </div>
                </div>
              ))
            )}
          </div>
        </section>
        </>
        )}
      </div>
    </SettingsContentWrapper>
  );
});

export default GovernanceRolesPage;
