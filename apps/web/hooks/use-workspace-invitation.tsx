/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { useEffect } from "react";
import type { Control, FieldArrayWithId, FormState, UseFormWatch } from "react-hook-form";
import { useFieldArray, useForm } from "react-hook-form";
// plane imports
import { EUserPermissions } from "@plane/constants";
import type { IWorkspaceBulkInviteFormData } from "@plane/types";
// components
import { fromRoleChoice } from "@/components/workspace/role-choice";

type EmailRole = {
  email: string;
  role: EUserPermissions;
  /** The invitee's job role (one of the workspace's Roles), or null for none. */
  workspace_role: string | null;
};

/** The payload rows: the access choice becomes the stored role, and the job role is sent as given (or null). */
export const toInvitationEmails = (emails: EmailRole[]) =>
  emails.map(({ email, role, workspace_role }) => ({
    email,
    ...fromRoleChoice(role),
    workspace_role: workspace_role || null,
  }));

export type InvitationFormValues = {
  emails: EmailRole[];
};

const SEND_WORKSPACE_INVITATION_MODAL_DEFAULT_VALUES: InvitationFormValues = {
  emails: [
    {
      email: "",
      role: EUserPermissions.MEMBER,
      workspace_role: null,
    },
  ],
};

type TUseWorkspaceInvitationProps = {
  onSubmit: (data: IWorkspaceBulkInviteFormData) => Promise<void> | undefined;
  onClose: () => void;
};

type TUseWorkspaceInvitationReturn = {
  control: Control<InvitationFormValues>;
  fields: FieldArrayWithId<InvitationFormValues, "emails", "id">[];
  formState: FormState<InvitationFormValues>;
  watch: UseFormWatch<InvitationFormValues>;
  remove: (index: number) => void;
  onFormSubmit: () => void;
  handleClose: () => void;
  appendField: () => void;
};

export const useWorkspaceInvitationActions = (props: TUseWorkspaceInvitationProps): TUseWorkspaceInvitationReturn => {
  const { onSubmit, onClose } = props;
  // form info
  const { control, reset, watch, handleSubmit, formState } = useForm<InvitationFormValues>({
    defaultValues: SEND_WORKSPACE_INVITATION_MODAL_DEFAULT_VALUES,
  });

  const { fields, append, remove } = useFieldArray({
    control,
    name: "emails",
  });

  const handleClose = () => {
    onClose();
    const timeout = setTimeout(() => {
      reset(SEND_WORKSPACE_INVITATION_MODAL_DEFAULT_VALUES);
      clearTimeout(timeout);
    }, 350);
  };

  const appendField = () => {
    append({ email: "", role: EUserPermissions.MEMBER, workspace_role: null });
  };

  const onSubmitForm = async (data: InvitationFormValues) => {
    // the form holds the choice from the list, which is not always a workspace role
    const emails = toInvitationEmails(data.emails);
    await onSubmit({ emails })?.then(() => {
      reset(SEND_WORKSPACE_INVITATION_MODAL_DEFAULT_VALUES);
      return undefined;
    });
  };

  useEffect(() => {
    if (fields.length === 0) append([{ email: "", role: EUserPermissions.MEMBER, workspace_role: null }]);
  }, [fields, append]);

  return {
    control,
    fields,
    formState,
    watch,
    remove,
    onFormSubmit: handleSubmit(onSubmitForm),
    handleClose,
    appendField,
  };
};
