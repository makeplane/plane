/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

// plane imports
import { API_BASE_URL } from "@plane/constants";
import type { TAIInstructions, TAISkill, TAISkillDraft, TAIWorkspaceSkills } from "@plane/types";
// api service
import { APIService } from "../api.service";

/**
 * The assistant's skills (a member's, a workspace's, the instance's) and a workspace's instructions.
 * @extends {APIService}
 */
export class AISkillService extends APIService {
  constructor(BASE_URL?: string) {
    super(BASE_URL || API_BASE_URL);
  }

  private unwrap<T>(request: Promise<{ data: T }>): Promise<T> {
    return request
      .then((response) => response.data)
      .catch((error) => {
        throw error?.response?.data;
      });
  }

  async list(workspaceSlug: string): Promise<TAIWorkspaceSkills> {
    return this.unwrap(this.get(`/api/workspaces/${workspaceSlug}/ai-skills/`));
  }

  async create(workspaceSlug: string, scope: "user" | "workspace", draft: TAISkillDraft): Promise<TAIWorkspaceSkills> {
    return this.unwrap(this.post(`/api/workspaces/${workspaceSlug}/ai-skills/`, { scope, ...draft }));
  }

  async update(workspaceSlug: string, id: string, draft: TAISkillDraft): Promise<TAIWorkspaceSkills> {
    return this.unwrap(this.patch(`/api/workspaces/${workspaceSlug}/ai-skills/${id}/`, draft));
  }

  async remove(workspaceSlug: string, id: string): Promise<TAIWorkspaceSkills> {
    return this.unwrap(this.delete(`/api/workspaces/${workspaceSlug}/ai-skills/${id}/`));
  }

  async instructions(workspaceSlug: string): Promise<TAIInstructions> {
    return this.unwrap(this.get(`/api/workspaces/${workspaceSlug}/ai-instructions/`));
  }

  async saveInstruction(workspaceSlug: string, text: string, project?: string): Promise<TAIInstructions> {
    return this.unwrap(this.put(`/api/workspaces/${workspaceSlug}/ai-instructions/`, { text, project }));
  }

  async instanceList(): Promise<{ skills: TAISkill[] }> {
    return this.unwrap(this.get("/api/instances/ai-skills/"));
  }

  async instanceCreate(draft: TAISkillDraft): Promise<{ skills: TAISkill[] }> {
    return this.unwrap(this.post("/api/instances/ai-skills/", draft));
  }

  async instanceUpdate(id: string, draft: TAISkillDraft): Promise<{ skills: TAISkill[] }> {
    return this.unwrap(this.patch(`/api/instances/ai-skills/${id}/`, draft));
  }

  async instanceRemove(id: string): Promise<{ skills: TAISkill[] }> {
    return this.unwrap(this.delete(`/api/instances/ai-skills/${id}/`));
  }
}
