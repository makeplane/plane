/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import type { RequestOptions } from "node:http";
import { createRequire } from "node:module";
import { HttpInstrumentation } from "@opentelemetry/instrumentation-http";
import { metrics, NodeSDK, resources } from "@opentelemetry/sdk-node";
import { OpenTelemetryTransportV3 } from "@opentelemetry/winston-transport";
import { logger } from "@plane/logger";
import { env } from "@/env";

// Same switch and defaults as the API, see apps/api/plane/observability.
const TRUTHY = /^\s*(1|true|yes|on)\s*$/i;
const DEFAULTS = {
  OTEL_SERVICE_NAME: "plane-live",
  OTEL_EXPORTER_OTLP_PROTOCOL: "grpc",
  OTEL_TRACES_SAMPLER: "parentbased_traceidratio",
  OTEL_TRACES_SAMPLER_ARG: "0.1",
  // Without it the SDK reports nothing, not even that the collector refuses its data.
  OTEL_LOG_LEVEL: "warn",
};

// The only labels kept on http.server.* metrics. The instrumentation also adds the Host header, which the client
// controls, so every made-up value would start another series.
const SERVER_METRIC_LABELS = [
  // Pre-0.221 HTTP semconv names, kept so a rollback still filters Host.
  "http.method",
  "http.scheme",
  "http.flavor",
  "http.status_code",
  "http.route",
  // Names emitted by @opentelemetry/instrumentation-http 0.221+.
  "http.request.method",
  "http.response.status_code",
  "url.scheme",
  "network.protocol.version",
  "error.type",
];

let sdk: NodeSDK | undefined;
let flushed: Promise<void> | undefined;

const isApiRequest = ({ protocol, hostname, host, port }: RequestOptions) =>
  URL.parse(`${protocol ?? "http:"}//${hostname ?? host}${port ? `:${port}` : ""}`)?.origin ===
  new URL(env.API_BASE_URL).origin;

/**
 * Sends traces, metrics and logs to the operator's OTLP collector. Does nothing unless OTEL_ENABLED is on and an
 * endpoint is set. Call it before loading the server: only modules loaded afterwards are instrumented.
 */
export const startOtel = () => {
  if (!TRUTHY.test(process.env.OTEL_ENABLED ?? "")) return;
  const signals = ["TRACES", "METRICS", "LOGS"].filter(
    (signal) => process.env.OTEL_EXPORTER_OTLP_ENDPOINT || process.env[`OTEL_EXPORTER_OTLP_${signal}_ENDPOINT`]
  );
  if (!signals.length) {
    logger.warn("OTEL_ENABLED is on but no OTEL_EXPORTER_OTLP_ENDPOINT is set; telemetry is off");
    return;
  }

  for (const [name, value] of Object.entries(DEFAULTS)) process.env[name] ||= value;
  // A signal without an endpoint would otherwise go to the SDK's localhost default.
  for (const signal of ["TRACES", "METRICS", "LOGS"]) {
    if (!signals.includes(signal)) process.env[`OTEL_${signal}_EXPORTER`] = "none";
  }

  flushed = undefined;
  try {
    const environment = process.env.OTEL_ENVIRONMENT || process.env.SENTRY_ENVIRONMENT;
    sdk = new NodeSDK({
      resource: resources.defaultResource().merge(
        resources.resourceFromAttributes({
          "service.instance.id": crypto.randomUUID(),
          ...(environment && { "deployment.environment.name": environment }),
        })
      ),
      instrumentations: [
        // Only calls to the API are traced: image downloads go to third parties, whose URLs can be signed and who
        // must not receive our trace headers.
        new HttpInstrumentation({ ignoreOutgoingRequestHook: (options) => !isApiRequest(options) }),
      ],
      views: [
        {
          instrumentName: "http.server.*",
          attributesProcessors: [metrics.createAllowListAttributesProcessor(SERVER_METRIC_LABELS)],
        },
      ],
    });
    sdk.start();
    // http and https are patched the first time they are require()d, which an ES import does not do.
    const require = createRequire(import.meta.url);
    for (const name of ["node:http", "node:https"]) require(name);
    logger.add(new OpenTelemetryTransportV3());
  } catch (error) {
    sdk = undefined;
    logger.warn("Telemetry is off, its settings were rejected:", error);
  }
};

/** Sends what is still buffered. Gives up after `timeoutMs`, so an unreachable collector cannot hold up shutdown. */
export const stopOtel = async (timeoutMs = 3000) => {
  if (!sdk) return;
  flushed ??= sdk.shutdown().catch((error) => console.warn("Telemetry flush failed:", error));
  await Promise.race([flushed, new Promise((resolve) => setTimeout(resolve, timeoutMs).unref())]);
};
