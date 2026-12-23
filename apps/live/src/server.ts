/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import type { Server as HttpServer } from "http";
import type { Hocuspocus } from "@hocuspocus/server";
import compression from "compression";
import cors from "cors";
import type { Express, Request, Response, Router } from "express";
import express from "express";
import expressWs from "express-ws";
import helmet from "helmet";
// plane imports
import { registerController } from "@plane/decorators";
import { logger, loggerMiddleware } from "@plane/logger";
// controllers
import { CONTROLLERS } from "@/controllers";
// env
import { env } from "@/env";
// cors
import { parseAllowedOrigins } from "@/lib/cors-origins";
// hocuspocus server
import { HocusPocusServerManager } from "@/hocuspocus";
import { drainCollaborationServer, withinShutdownDeadline } from "@/lib/drain-server";
import { WS_MAX_PAYLOAD_BYTES } from "@/lib/unauthenticated-socket-guard";
// redis
import { redisManager } from "@/redis";

// Below the 30s container stop grace period, so Redis still disconnects cleanly before a SIGKILL.
const SHUTDOWN_TIMEOUT_MS = 25_000;

export class Server {
  private app: Express;
  private router: Router;
  private hocuspocusServer: Hocuspocus | undefined;
  private httpServer: HttpServer | undefined;

  constructor() {
    this.app = express();
    expressWs(this.app, undefined, { wsOptions: { maxPayload: WS_MAX_PAYLOAD_BYTES } });
    this.setupMiddleware();
    this.router = express.Router();
    this.app.set("port", env.PORT || 3000);
    this.app.use(env.LIVE_BASE_PATH, this.router);
  }

  public async initialize(): Promise<void> {
    try {
      await redisManager.initialize();
      logger.info("SERVER: Redis setup completed");
      const manager = HocusPocusServerManager.getInstance();
      this.hocuspocusServer = await manager.initialize();
      logger.info("SERVER: HocusPocus setup completed");
      this.setupRoutes(this.hocuspocusServer);
      this.setupNotFoundHandler();
    } catch (error) {
      logger.error("SERVER: Failed to initialize live server dependencies:", error);
      throw error;
    }
  }

  private setupMiddleware() {
    // Security middleware
    this.app.use(helmet());
    // Middleware for response compression
    this.app.use(compression({ level: env.COMPRESSION_LEVEL, threshold: env.COMPRESSION_THRESHOLD }));
    // Logging middleware
    this.app.use(loggerMiddleware);
    // Body parsing middleware
    this.app.use(express.json());
    this.app.use(express.urlencoded({ extended: true }));
    // cors middleware
    this.setupCors();
  }

  private setupCors() {
    const allowedOrigins = parseAllowedOrigins(env.CORS_ALLOWED_ORIGINS);
    this.app.use(
      cors({
        origin: allowedOrigins.length > 0 ? allowedOrigins : false,
        credentials: true,
        methods: ["GET", "POST", "PUT", "DELETE", "OPTIONS"],
        allowedHeaders: ["Content-Type", "Authorization", "x-api-key"],
      })
    );
  }

  private setupNotFoundHandler() {
    this.app.use((_req: Request, res: Response) => {
      res.status(404).json({
        message: "Not Found",
      });
    });
  }

  private setupRoutes(hocuspocusServer: Hocuspocus) {
    CONTROLLERS.forEach((controller) => registerController(this.router, controller, [hocuspocusServer]));
  }

  public listen() {
    this.httpServer = this.app
      .listen(this.app.get("port"), () => {
        logger.info(`SERVER: Express server has started at port ${this.app.get("port")}`);
      })
      .on("error", (err) => {
        logger.error("SERVER: Failed to start server:", err);
        throw err;
      });
  }

  public async destroy() {
    // Stop accepting HTTP/WebSocket connections before draining collaboration.
    // Resolve with the close error instead of rejecting: an HTTP close failure must not cut the drain short.
    const httpClosed = this.httpServer
      ? new Promise<Error | undefined>((resolve) => {
          this.httpServer!.close(resolve);
        })
      : Promise.resolve(undefined);

    if (this.hocuspocusServer) this.hocuspocusServer.closeConnections();
    try {
      // Redis stays up until pending saves finish: the Redis extension takes a lock for every store.
      await withinShutdownDeadline(async (remainingMs) => {
        const [httpError] = await Promise.all([
          httpClosed,
          this.hocuspocusServer ? drainCollaborationServer(this.hocuspocusServer, remainingMs()) : Promise.resolve(),
        ]);
        if (httpError) logger.error("SERVER: HTTP server close failed during shutdown:", httpError);
      }, SHUTDOWN_TIMEOUT_MS);
    } finally {
      await redisManager.disconnect();
    }
    logger.info("SERVER: HTTP, collaboration, and Redis stopped after document persistence completed.");
  }
}
