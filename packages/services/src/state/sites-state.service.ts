import { API_BASE_URL } from "@plane/constants";
import type { IState } from "@plane/types";
// api service
import { APIService } from "../api.service";

/**
 * Extends APIService to handle HTTP requests to the state-related endpoints.
 * @extends {APIService}
 */
export class SitesStateService extends APIService {
  constructor(BASE_URL?: string) {
    super(BASE_URL || API_BASE_URL);
  }

  /**
   * Retrieves a list of states for a specific anchor.
   * @param {string} anchor - The anchor identifier
   * @returns {Promise<IState[]>} The list of states
   * @throws {Error} If the API request fails
   */
  async list(anchor: string): Promise<IState[]> {
    return this.get(`/api/public/anchor/${anchor}/states/`)
      .then((response) => response?.data)
      .catch((error) => {
        throw error?.response?.data;
      });
  }
}
