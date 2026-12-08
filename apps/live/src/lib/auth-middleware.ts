/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { timingSafeEqual } from "node:crypto";
import type { Request, RequestHandler, Response, NextFunction } from "express";
import { logger } from "@plane/logger";
import { env } from "@/env";
import { AppError } from "@/lib/errors";
import { UserService } from "@/services/user.service";

const isLiveServerSecret = (value: unknown): boolean => {
  if (typeof value !== "string" || !value) return false;
  const given = Buffer.from(value);
  const expected = Buffer.from(env.LIVE_SERVER_SECRET_KEY);
  return given.length === expected.length && timingSafeEqual(given, expected);
};

/**
 * Express middleware for server-to-server endpoints: the caller must send the shared
 * `live-server-secret-key` header. Apply it with `@Middleware(requireSecretKey)`.
 */
// TODO - Move to hmac
export const requireSecretKey = (req: Request, res: Response, next: NextFunction): void => {
  if (!isLiveServerSecret(req.headers["live-server-secret-key"])) {
    logger.warn(`
  ⚠️  [AUTH] Unauthorized access attempt
     Endpoint: ${req.path}
     Method: ${req.method}
     IP: ${req.ip}
     User-Agent: ${req.headers["user-agent"]}
      `);

    res.status(401).json({
      error: "Unauthorized",
      status: 401,
    });
    return;
  }

  // Secret key is valid, proceed to the route handler
  next();
};

// Logs a guard's failed API check. AppError keeps only the message, status and code, never the cookie.
const logGuardFailure = (operation: string, error: unknown) =>
  logger.error(`AUTH: ${operation} failed`, new AppError(error, { context: { operation } }));

/**
 * Authenticates the caller from their Plane session cookie (`GET /api/users/me/`) and sets `req.userId`.
 * Answers 401 when the session is missing or not valid, and 500 when the API cannot confirm it.
 * Apply it with `@Middleware(requireAuth)`.
 */
export const requireAuth: RequestHandler = async (req, res, next) => {
  const cookie = req.headers.cookie;
  if (!cookie) {
    res.status(401).json({ error: "Authentication required", code: "INVALID_CREDENTIALS" });
    return;
  }

  let userId: unknown;
  try {
    userId = (await new UserService().currentUser(cookie))?.id;
  } catch (error) {
    const { statusCode } = new AppError(error);
    if (statusCode !== 401 && statusCode !== 403) {
      logGuardFailure("requireAuth", error);
      res.status(500).json({ error: "Could not verify the session", code: "SESSION_CHECK_FAILED" });
      return;
    }
  }

  if (typeof userId !== "string" || !userId) {
    res.status(401).json({ error: "Authentication required", code: "INVALID_CREDENTIALS" });
    return;
  }
  req.userId = userId;
  next();
};

/**
 * Allows the request only if the caller is an active member of the workspace named by `workspaceSlug` in the
 * body. Answers 403 when they are not and 500 when the API cannot confirm it. Mount after `requireAuth`:
 * `@Middleware(requireAuth)` then `@Middleware(requireWorkspaceMembership)`.
 */
export const requireWorkspaceMembership: RequestHandler = async (req, res, next) => {
  const denied = () =>
    res.status(403).json({ error: "You do not have access to this workspace", code: "WORKSPACE_ACCESS_DENIED" });
  if (!req.userId) {
    denied();
    return;
  }

  let isMember = false;
  try {
    const { workspaceSlug } = (req.body ?? {}) as { workspaceSlug?: unknown };
    isMember = await new UserService().isWorkspaceMember(req.headers.cookie ?? "", workspaceSlug as string);
  } catch (error) {
    const { statusCode } = new AppError(error);
    if (statusCode !== 401 && statusCode !== 403 && statusCode !== 404) {
      logGuardFailure("requireWorkspaceMembership", error);
      res.status(500).json({ error: "Could not verify workspace membership", code: "MEMBERSHIP_CHECK_FAILED" });
      return;
    }
  }

  if (!isMember) {
    denied();
    return;
  }
  next();
};

declare global {
  // oxlint-disable-next-line @typescript-eslint/no-namespace
  namespace Express {
    interface Request {
      // Set by requireAuth: the authenticated caller's Plane user id.
      userId?: string;
    }
  }
}
