/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import http from "node:http";
import type { IncomingHttpHeaders, RequestListener, Server } from "node:http";
import type { AddressInfo } from "node:net";
import { context, metrics, propagation, trace } from "@opentelemetry/api";
import { afterAll, afterEach, beforeAll, beforeEach, describe, expect, it, vi } from "vitest";
import { logger } from "@plane/logger";

const { env } = vi.hoisted(() => ({ env: { API_BASE_URL: "" } }));
vi.mock("@/env", () => ({ env }));

const { startOtel, stopOtel } = await import("@/lib/otel");

const servers: Server[] = [];
const listen = async (handler: RequestListener) => {
  const server = http.createServer(handler);
  servers.push(server);
  await new Promise<void>((resolve) => server.listen(0, "127.0.0.1", resolve));
  return `http://127.0.0.1:${(server.address() as AddressInfo).port}`;
};
const request = (url: string, headers: Record<string, string> = {}) =>
  new Promise<void>((resolve, reject) => {
    http.get(url, { headers }, (res) => res.resume().on("end", resolve)).on("error", reject);
  });

const exported: Record<string, string[]> = {};
const clientSpanUrls = () =>
  exported["/v1/traces"]
    .flatMap((body) => JSON.parse(body).resourceSpans[0].scopeSpans[0].spans)
    .filter((span) => span.kind === 3)
    .map((span) => span.attributes.find(({ key }: { key: string }) => key === "url.full").value.stringValue);
const seenHeaders: Record<string, IncomingHttpHeaders> = {};
let collector: string;
let api: string;
let thirdParty: string;
const transports = logger.transports.length;

beforeAll(async () => {
  collector = await listen((req, res) => {
    let body = "";
    req.on("data", (chunk) => (body += chunk));
    req.on("end", () => {
      (exported[req.url!] ??= []).push(body);
      res.setHeader("content-type", "application/json").end("{}");
    });
  });
  const record = (name: string) =>
    listen((req, res) => {
      seenHeaders[name] = req.headers;
      res.end();
    });
  api = await record("api");
  thirdParty = await record("thirdParty");
  env.API_BASE_URL = api;
});

beforeEach(() => {
  vi.stubEnv("OTEL_ENABLED", "1");
  vi.stubEnv("OTEL_EXPORTER_OTLP_PROTOCOL", "http/json");
  vi.stubEnv("OTEL_TRACES_SAMPLER_ARG", "1");
  // Written by startOtel, so stub them to have them restored.
  for (const name of ["OTEL_SERVICE_NAME", "OTEL_TRACES_SAMPLER", "OTEL_LOG_LEVEL"]) vi.stubEnv(name, "");
  for (const signal of ["TRACES", "METRICS", "LOGS"]) vi.stubEnv(`OTEL_${signal}_EXPORTER`, "");
});

afterEach(async () => {
  await stopOtel();
  for (const global of [trace, metrics, propagation, context]) global.disable();
  for (const transport of logger.transports.slice(transports)) logger.remove(transport);
  for (const path of Object.keys(exported)) delete exported[path];
  vi.unstubAllEnvs();
});

afterAll(() => servers.forEach((server) => server.close()));

describe("startOtel", () => {
  it("stays off unless it is enabled and has an endpoint", () => {
    startOtel();
    vi.stubEnv("OTEL_EXPORTER_OTLP_ENDPOINT", collector);
    vi.stubEnv("OTEL_ENABLED", "0");
    startOtel();
    expect(logger.transports).toHaveLength(transports);
  });

  it("exports traces, metrics and logs, and keeps trace headers and URLs inside Plane", async () => {
    vi.stubEnv("OTEL_EXPORTER_OTLP_ENDPOINT", collector);
    startOtel();
    await request(`${api}/api/users/me/`, { host: "made-up.example" });
    await request(`${thirdParty}/image.png?signature=SECRET`);
    logger.info("last line before exit");
    await stopOtel();

    expect(Object.keys(exported).toSorted()).toEqual(["/v1/logs", "/v1/metrics", "/v1/traces"]);
    expect(exported["/v1/logs"].join()).toContain("last line before exit");
    expect(exported["/v1/logs"].join()).toContain("plane-live");
    // Both servers run in this process, so look at the client side only: one span, for the call to the API.
    expect(clientSpanUrls()).toEqual([`${api}/api/users/me/`]);
    expect(seenHeaders.api.traceparent).toBeDefined();
    expect(seenHeaders.thirdParty.traceparent).toBeUndefined();
    // The caller picks the Host header, so as a label it would create a series per made-up value.
    expect(exported["/v1/metrics"].join()).toContain("http.server.request.duration");
    expect(exported["/v1/metrics"].join()).not.toContain("made-up.example");
  });

  it("exports only the signals that have an endpoint", async () => {
    vi.stubEnv("OTEL_EXPORTER_OTLP_TRACES_ENDPOINT", `${collector}/v1/traces`);
    startOtel();
    trace.getTracer("test").startSpan("span").end();
    logger.info("not exported");
    await stopOtel();
    expect(Object.keys(exported)).toEqual(["/v1/traces"]);
    // Anything but "none" sends them to the SDK's default, localhost.
    expect(process.env).toMatchObject({ OTEL_METRICS_EXPORTER: "none", OTEL_LOGS_EXPORTER: "none" });
  });

  it("starts the server without telemetry when a setting is rejected", () => {
    vi.stubEnv("OTEL_EXPORTER_OTLP_PROTOCOL", "grpc");
    vi.stubEnv("OTEL_EXPORTER_OTLP_ENDPOINT", "http://not a url");
    expect(() => startOtel()).not.toThrow();
    expect(logger.transports).toHaveLength(transports);
  });

  it("makes a second caller wait for the same flush, since each of them exits the process next", async () => {
    vi.stubEnv("OTEL_EXPORTER_OTLP_ENDPOINT", collector);
    startOtel();
    trace.getTracer("test").startSpan("span").end();
    void stopOtel();
    await stopOtel();
    expect(Object.keys(exported)).toContain("/v1/traces");
  });

  it("does not hold up shutdown for a collector that never answers", async () => {
    vi.stubEnv("OTEL_EXPORTER_OTLP_ENDPOINT", await listen(() => undefined));
    startOtel();
    trace.getTracer("test").startSpan("stuck").end();
    const start = Date.now();
    await stopOtel(200);
    expect(Date.now() - start).toBeLessThan(1000);
  });
});
