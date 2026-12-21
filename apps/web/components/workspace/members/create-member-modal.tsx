import { useEffect, useState } from "react";
import { observer } from "mobx-react";
import { useParams } from "next/navigation";
import { Button } from "@makeplane/propel/components/button";
import {
  Dialog,
  DialogBody,
  DialogContent,
  DialogDescription,
  DialogHeader,
  DialogHeading,
  DialogMain,
  DialogTitle,
} from "@makeplane/propel/components/dialog";
import { InputField } from "@makeplane/propel/components/input-field";
import { Select, SelectContent, SelectItem, SelectList, SelectTrigger } from "@makeplane/propel/components/select";
import { setToast } from "@plane/blocks/toast";
import { useTranslation } from "@plane/i18n";
// services
import type { TCreateMemberResult, TRole } from "@/services/governance.service";
import { GovernanceService } from "@/services/governance.service";

type TCreateWorkspaceMemberModalProps = {
  isOpen: boolean;
  onClose: () => void;
  onCreated?: () => void;
};

const service = new GovernanceService();

export const CreateWorkspaceMemberModal = observer(function CreateWorkspaceMemberModal(
  props: TCreateWorkspaceMemberModalProps
) {
  const { isOpen, onClose, onCreated } = props;
  const { workspaceSlug } = useParams();
  const slug = workspaceSlug?.toString() ?? "";
  const { t } = useTranslation();

  const [roles, setRoles] = useState<TRole[]>([]);
  const [form, setForm] = useState({
    email: "",
    role_id: "",
    member_type: "member" as "member" | "guest" | "admin",
  });
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [result, setResult] = useState<TCreateMemberResult | null>(null);

  useEffect(() => {
    if (!isOpen || !slug) return;
    setError(null);
    service
      .getRoles(slug)
      .then((items) => setRoles(items))
      .catch(() => setRoles([]));
  }, [isOpen, slug]);

  const resetAndClose = () => {
    setForm({ email: "", role_id: "", member_type: "member" });
    setResult(null);
    setError(null);
    onClose();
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

  const handleSubmit = async (event: React.FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    if (!form.email || !form.role_id) return;
    try {
      setIsSubmitting(true);
      setError(null);
      const created = await service.createMember(slug, form);
      setResult(created);
      downloadCredentialPdf(created);
      setToast({ type: "success", title: t("success"), message: t("governance.member_created") });
      setForm({ email: "", role_id: "", member_type: "member" });
      onCreated?.();
    } catch (err: unknown) {
      const message =
        typeof err === "object" && err && "error" in err
          ? String((err as { error?: string }).error)
          : t("error");
      setError(message);
    } finally {
      setIsSubmitting(false);
    }
  };

  const accessTypeLabel = (value: string) => {
    if (value === "admin") return t("governance.access_type_admin");
    if (value === "guest") return t("governance.access_type_guest");
    return t("governance.access_type_member");
  };

  return (
    <Dialog
      open={isOpen}
      onOpenChange={(open, eventDetails) => {
        if (open || eventDetails.reason === "escape-key") return;
        resetAndClose();
      }}
    >
      <DialogContent size="md">
        <form className="flex min-h-0 flex-1 flex-col" onSubmit={(event) => void handleSubmit(event)}>
          <DialogMain>
            <DialogHeader>
              <DialogHeading>
                <DialogTitle>{t("governance.create_member")}</DialogTitle>
                <DialogDescription render={<div />}>{t("governance.create_member_desc")}</DialogDescription>
              </DialogHeading>
            </DialogHeader>
            <DialogBody tabIndex={0}>
              {result ? (
                <div className="flex flex-col gap-4">
                  <div className="rounded-lg border border-subtle bg-layer-1/40 p-4 text-body-xs text-secondary">
                    <div className="mb-3 text-body-sm-medium text-primary">{t("governance.member_created")}</div>
                    <div className="grid gap-2">
                      <div>
                        <span className="text-tertiary">{t("governance.member_email")}: </span>
                        <span className="text-primary">{result.email}</span>
                      </div>
                      <div>
                        <span className="text-tertiary">{t("governance.temporary_password")}: </span>
                        <span className="font-mono text-primary">{result.temporary_password}</span>
                      </div>
                      <div>
                        <span className="text-tertiary">{t("governance.expires_at")}: </span>
                        <span className="text-primary">{new Date(result.expires_at).toLocaleString()}</span>
                      </div>
                      <div>
                        <span className="text-tertiary">{t("governance.assign_role")}: </span>
                        <span className="text-primary">{result.role.name}</span>
                      </div>
                    </div>
                    <p className="mt-3 text-body-xs text-tertiary">{t("governance.credential_guide")}</p>
                  </div>
                  <div className="flex items-center justify-between gap-2">
                    <Button
                      variant="secondary"
                      size="md"
                      stretch="auto"
                      label={t("governance.download_pdf")}
                      onClick={() => downloadCredentialPdf(result)}
                    />
                    <Button variant="primary" size="md" stretch="auto" label={t("close")} onClick={resetAndClose} />
                  </div>
                </div>
              ) : (
                <div className="flex flex-col gap-4">
                  <InputField
                    size="lg"
                    orientation="vertical"
                    id="create-member-email"
                    name="email"
                    type="email"
                    value={form.email}
                    onChange={(event) => setForm({ ...form, email: event.target.value })}
                    label={t("governance.member_email")}
                    placeholder={t("governance.member_email")}
                  />
                  <div className="flex flex-col gap-1.5">
                    <span className="text-body-xs-medium text-secondary">{t("governance.select_role")}</span>
                    <Select<string>
                      value={form.role_id || null}
                      items={Object.fromEntries(roles.map((role) => [role.id, role.name]))}
                      onValueChange={(next) => setForm({ ...form, role_id: next ?? "" })}
                    >
                      <SelectTrigger
                        id="create-member-role"
                        size="lg"
                        placeholder={t("governance.select_role")}
                      />
                      <SelectContent side="bottom" align="start">
                        <SelectList>
                          {roles.map((role) => (
                            <SelectItem key={role.id} value={role.id} size="lg" label={role.name} />
                          ))}
                        </SelectList>
                      </SelectContent>
                    </Select>
                  </div>
                  <div className="flex flex-col gap-1.5">
                    <span className="text-body-xs-medium text-secondary">{t("governance.access_type")}</span>
                    <Select<string>
                      value={form.member_type}
                      items={{
                        member: t("governance.access_type_member"),
                        guest: t("governance.access_type_guest"),
                        admin: t("governance.access_type_admin"),
                      }}
                      onValueChange={(next) =>
                        setForm({ ...form, member_type: ((next as "member" | "guest" | "admin") ?? "member") })
                      }
                    >
                      <SelectTrigger id="create-member-type" size="lg" placeholder={t("governance.access_type")} />
                      <SelectContent side="bottom" align="start">
                        <SelectList>
                          {["member", "guest", "admin"].map((type) => (
                            <SelectItem
                              key={type}
                              value={type}
                              size="lg"
                              label={accessTypeLabel(type)}
                            />
                          ))}
                        </SelectList>
                      </SelectContent>
                    </Select>
                  </div>
                  {error && (
                    <div className="rounded-md border border-danger-subtle bg-danger-subtle px-3 py-2 text-body-xs-regular text-danger-primary">
                      {error}
                    </div>
                  )}
                </div>
              )}
            </DialogBody>
            {!result && (
              <div className="mt-5 flex items-center justify-end gap-2">
                <Button
                  variant="secondary"
                  size="md"
                  stretch="auto"
                  label={t("cancel")}
                  onClick={resetAndClose}
                />
                <Button
                  variant="primary"
                  size="md"
                  stretch="auto"
                  type="submit"
                  loading={isSubmitting}
                  disabled={!form.email || !form.role_id}
                  label={t("governance.create_member")}
                />
              </div>
            )}
          </DialogMain>
        </form>
      </DialogContent>
    </Dialog>
  );
});
