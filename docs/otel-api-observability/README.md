# OpenTelemetry for Plane self-hosters

Plane can send OpenTelemetry traces, metrics and logs over OTLP to a collector you run. It covers the API, the Celery workers and the `live` collaboration server. Point it at any OTLP-compatible backend (Tempo, Datadog Agent, Honeycomb, Grafana Cloud, Jaeger, …) and start debugging slow endpoints.

## Quickstart

1. Run an OTEL Collector pointing at your backend of choice. See [`otel-collector.yaml`](./otel-collector.yaml) in this folder for a starting config.
2. Set two environment variables. With the CLI install (`plane.env`) and the all-in-one image they reach every service; otherwise set them on the api, worker, beat-worker and live containers:
   ```bash
   OTEL_ENABLED=1
   OTEL_EXPORTER_OTLP_ENDPOINT=http://otel-collector:4317
   ```
3. Restart Plane. That's it.

## What you get

- A server span per HTTP request, with `http.route`, `http.method`, `http.status_code`, `http.target`, and duration.
- A span per Celery task with `celery.action` / `celery.task_name` / `celery.state`. Traceparent is propagated through the queue, so a request that enqueues a task is linked to that task's execution span in the same trace.
- Child spans for every Postgres query, Redis op, and outbound `requests` / `httpx` call inside that request or task.
- HTTP metrics: `http.server.duration` histogram and `http.server.active_requests`. (These are the only two `DjangoInstrumentor` emits — it does not produce request/response size histograms.)
- `flower.task.runtime.seconds`: how long each Celery task ran.
- Logs: everything the API, the workers and the `live` server log themselves, at INFO and above, linked to the trace it belongs to. Plain-text access logs are not sent on purpose, because their raw URLs can hold password-reset tokens and OAuth codes. The API's own request log, which is sent, has them masked.
- The same logs stay on stdout. The API and worker lines there get `trace_id` / `span_id` / `service_name` fields **only when traces are exported**; otherwise their format does not change.
- From the `live` server: a span and HTTP metrics per HTTP request, and a span per call it makes to the API, which the API continues in the same trace. WebSocket messages and Redis calls are not traced.
- Password-reset tokens and OAuth `code` / `state` values are masked (`REDACTED`) in span URL attributes and the JSON request log. For calls to other systems, such as webhooks, only the scheme and host are exported, because the rest of the URL can be a credential.

## Environment variables

| Var                                                              | Default                    | Purpose                                                                                                                                                     |
| ---------------------------------------------------------------- | -------------------------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `OTEL_ENABLED`                                                   | `0`                        | Plane gate. Must be `1` (or `true`/`yes`/`on`).                                                                                                             |
| `OTEL_EXPORTER_OTLP_ENDPOINT`                                    | _(required)_               | Your collector's OTLP receiver: usually port 4317 for `grpc`, 4318 for `http/protobuf`.                                                                     |
| `OTEL_EXPORTER_OTLP_PROTOCOL`                                    | `grpc`                     | `grpc` or `http/protobuf`                                                                                                                                   |
| `OTEL_EXPORTER_OTLP_HEADERS`                                     | _(unset)_                  | Auth headers for SaaS backends, e.g. `Authorization=Bearer%20<token>`                                                                                       |
| `OTEL_{TRACES,METRICS,LOGS}_EXPORTER`                            | `otlp`                     | Set to `none` to leave that signal out                                                                                                                      |
| `OTEL_EXPORTER_OTLP_{TRACES,METRICS,LOGS}_ENDPOINT`              | _(unset)_                  | Endpoint for one signal, used instead of the shared one. With `http/protobuf`, give the full path (`…/v1/logs`). A signal with no endpoint is not exported. |
| `OTEL_EXPORTER_OTLP_{TRACES,METRICS,LOGS}_PROTOCOL` / `_HEADERS` | _(unset)_                  | Protocol and headers for one signal, used instead of the shared ones                                                                                        |
| `OTEL_EXPORTER_OTLP_CERTIFICATE`                                 | _(system CAs)_             | CA bundle for a collector with a private CA. A path inside the container, so mount the file.                                                                |
| `OTEL_EXPORTER_OTLP_CLIENT_CERTIFICATE` / `_CLIENT_KEY`          | _(unset)_                  | Client certificate and key for mutual TLS, also mounted files                                                                                               |
| `OTEL_EXPORTER_OTLP_COMPRESSION`                                 | `none`                     | `gzip` or `none`                                                                                                                                            |
| `OTEL_EXPORTER_OTLP_METRICS_TEMPORALITY_PREFERENCE`              | `cumulative`               | `delta` for backends that need it, such as Datadog or Dynatrace                                                                                             |
| `OTEL_SERVICE_NAME`                                              | `plane-api`                | Service name of the API and the workers. The `live` server reports as `plane-live`.                                                                         |
| `OTEL_ENVIRONMENT`                                               | _(unset)_                  | Sets `deployment.environment.name` (falls back to `SENTRY_ENVIRONMENT`)                                                                                     |
| `OTEL_TRACES_SAMPLER`                                            | `parentbased_traceidratio` | Standard OTEL sampler                                                                                                                                       |
| `OTEL_TRACES_SAMPLER_ARG`                                        | `0.1`                      | 10 % head sampling. Set to `1.0` to capture every request.                                                                                                  |
| `OTEL_RESOURCE_ATTRIBUTES`                                       | _(unset)_                  | Extra resource attrs: `service.version=...`                                                                                                                 |

Leaving a variable empty is the same as not setting it. The CLI install passes on only the variables in this table; the other standard `OTEL_*` variables work too once you add them to the services in `docker-compose.yml`.

A setting the exporter rejects never stops Plane from starting: the service logs a warning and runs without that telemetry.

If `OTEL_ENABLED=1` but no endpoint var is set, each service logs a single WARNING at boot and continues without instrumentation — no silent local-host default, and the log format is left unchanged.

## Trace headers

- Plane's bundled proxy removes `traceparent`, `tracestate` and `baggage` from incoming requests, so outside callers cannot force sampling or add their own data. This also means a trace started by a load balancer in front of Plane does not continue into it. If you run your own ingress instead of the bundled proxy, remove these headers there.
- Plane sends trace headers only between its own services, never to webhooks or other third parties.

## What's not covered

- The web, admin and space frontends.
- A Celery worker's main process: its own lines, such as "Task received" or a lost worker, are only on stdout. Everything logged inside a task is exported, including the error of a task that crashes. Task arguments are left out, since they can hold tokens.

## Troubleshooting

- **The backend rejects metrics or logs.** Some take only one signal; Jaeger, for example, only takes traces. Set `OTEL_METRICS_EXPORTER=none` and `OTEL_LOGS_EXPORTER=none`, or send everything to a collector and let it route.
- **No spans showing up.** Confirm `OTEL_ENABLED=1` is in the API container's env, not just the host shell. Check API logs for the `OpenTelemetry configured` INFO line at boot.
- **`connection refused` floods.** These are dropped batches. The `opentelemetry.*` loggers are pinned to WARNING (and kept alive across Django's `dictConfig`, which would otherwise disable them) so the errors still reach your logs, but the underlying gRPC retries keep happening. Fix the collector reachability or unset `OTEL_ENABLED`.
- **`trace_id` is empty in logs.** Either you're outside a request/task or the sampler dropped the trace. Drop `OTEL_TRACES_SAMPLER_ARG` to `1.0` while debugging.
