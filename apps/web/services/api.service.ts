/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

/* eslint-disable @typescript-eslint/no-explicit-any */
import type { AxiosInstance, AxiosRequestConfig } from "axios";
import { create } from "axios";
import { normalizeAPIRequestURL } from "@plane/services";

export abstract class APIService {
  protected baseURL: string;
  private axiosInstance: AxiosInstance;

  constructor(baseURL: string) {
    this.baseURL = baseURL;
    this.axiosInstance = create({
      baseURL,
      withCredentials: true,
      // Django's CsrfViewMiddleware requires the token in both the cookie AND a
      // header/body field on unsafe methods — the cookie alone isn't read as proof
      // since any cross-site form could never see the header. Axios can mirror the
      // cookie into this header automatically; matches Django's CSRF_HEADER_NAME
      // default (X-CSRFToken) so no server-side config change is needed.
      xsrfCookieName: "csrftoken",
      xsrfHeaderName: "X-CSRFToken",
      // Axios only auto-attaches the XSRF header for same-origin requests unless
      // told otherwise; the web app (port 3000) calls the API (port 8000)
      // cross-origin in local dev, so this needs to be explicit.
      withXSRFToken: true,
    });

    this.setupInterceptors();
  }

  private setupInterceptors() {
    this.axiosInstance.interceptors.request.use((config) => {
      try {
        if (config.url) {
          config.url = normalizeAPIRequestURL(config.url, this.baseURL);
        }
      } catch (error) {
        // Never block a request because of slash normalization — fall back to the
        // original URL and let the call proceed.
        console.warn("[APIService] Failed to normalize trailing slash:", config.url, error);
      }
      return config;
    });

    this.axiosInstance.interceptors.response.use(
      (response) => response,
      (error) => {
        if (error.response && error.response.status === 401) {
          const currentPath = window.location.pathname;
          // The entry page ("/") runs its own current-user request on mount;
          // when the session is expired that request 401s too, and redirecting
          // "/" to "/?next_path=/" reloads the page in an endless loop instead of
          // letting the sign-in screen render. Only bounce away from private
          // routes.
          // The query string goes along too: an invite link keeps its
          // invitation id and token there, and they have to survive sign-in.
          if (currentPath !== "/") {
            window.location.replace(
              `/${currentPath ? `?next_path=${encodeURIComponent(currentPath + window.location.search)}` : ``}`
            );
          }
        }
        return Promise.reject(error);
      }
    );
  }

  get(url: string, params = {}, config: AxiosRequestConfig = {}) {
    return this.axiosInstance.get(url, {
      ...params,
      ...config,
    });
  }

  post(url: string, data = {}, config: AxiosRequestConfig = {}) {
    return this.axiosInstance.post(url, data, config);
  }

  put(url: string, data = {}, config: AxiosRequestConfig = {}) {
    return this.axiosInstance.put(url, data, config);
  }

  patch(url: string, data = {}, config: AxiosRequestConfig = {}) {
    return this.axiosInstance.patch(url, data, config);
  }

  delete(url: string, data?: any, config: AxiosRequestConfig = {}) {
    return this.axiosInstance.delete(url, { data, ...config });
  }

  request(config = {}) {
    return this.axiosInstance(config);
  }
}
