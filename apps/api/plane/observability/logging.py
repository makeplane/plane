# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""Trace-context log correlation for the API.

`TraceContextFilter` adds trace_id / span_id / trace_flags / service_name
attributes to every LogRecord. Empty values when no span is active.

The filter is wired in via Django's LOGGING dict (see
plane/settings/local.py and plane/settings/production.py) and attached to
every handler, so it works regardless of logger propagation settings.
configure_otel() does not install it at runtime — Django's dictConfig
would wipe a runtime-installed filter when settings are applied.

This module deliberately depends only on the OpenTelemetry *API* (no SDK, no
instrumentation packages) so the Django settings modules can import it cheaply
and so the env-gate predicates below have a single home.
"""

import logging
import os

from opentelemetry import trace

# Accepted OTEL_ENABLED tokens — the single source of truth shared by the
# bootstrap gate (setup.configure_otel), the Celery worker-log gate, and the
# Django LOGGING gate, so enabling via any documented token (see the README)
# behaves identically everywhere.
_TRUTHY_VALUES = ("1", "true", "yes", "on")

SIGNALS = ("TRACES", "METRICS", "LOGS")

# Trace-context fields appended to the JSON log formatter when OTel is enabled;
# populated by TraceContextFilter.
_TRACE_LOG_FIELDS = "%(service_name)s %(trace_id)s %(span_id)s %(trace_flags)s"


def is_otel_enabled() -> bool:
    """Return True when OTEL_ENABLED is set to a recognized truthy token."""
    return os.environ.get("OTEL_ENABLED", "0").strip().lower() in _TRUTHY_VALUES


def has_otel_endpoint() -> bool:
    """Return True when at least one signal has an OTLP endpoint to export to."""
    return any(has_signal_endpoint(signal) for signal in SIGNALS)


def has_signal_endpoint(signal: str) -> bool:
    """Return True when the shared or the `signal`-specific (see SIGNALS) endpoint is set.

    Blank counts as unset: compose injects `${VAR:-}` as an empty string.
    OTEL_<SIGNAL>_EXPORTER=none, the standard switch, turns one signal off for
    backends that reject it (Jaeger, for one, takes only traces).
    """
    if os.environ.get(f"OTEL_{signal}_EXPORTER", "").strip().lower() == "none":
        return False
    names = ("OTEL_EXPORTER_OTLP_ENDPOINT", f"OTEL_EXPORTER_OTLP_{signal}_ENDPOINT")
    return any(os.environ.get(name, "").strip() for name in names)


def is_otel_active() -> bool:
    """Return True when this process will export traces, so logs can carry trace ids.

    The log-correlation gate shared by both Django settings modules and
    plane/celery.py. Gating on OTEL_ENABLED alone, or on any endpoint, would
    give every log line permanently empty trace_id / span_id fields whenever no
    TracerProvider is installed (no endpoint at all, or a metrics-only setup).
    """
    return is_otel_enabled() and has_signal_endpoint("TRACES")


def is_log_export_active() -> bool:
    """Return True when this process also sends its logs to the collector."""
    return is_otel_enabled() and has_signal_endpoint("LOGS")


class TraceContextFilter(logging.Filter):
    """Inject trace_id, span_id, trace_flags, service_name into LogRecord."""

    def __init__(self) -> None:
        super().__init__()
        # Read once: telemetry_metrics hides OTEL_* from the whole process while it builds its exporter.
        self._service_name = os.environ.get("OTEL_SERVICE_NAME", "plane-api")

    def filter(self, record: logging.LogRecord) -> bool:
        ctx = trace.get_current_span().get_span_context()
        if ctx.is_valid:
            record.trace_id = format(ctx.trace_id, "032x")
            record.span_id = format(ctx.span_id, "016x")
            record.trace_flags = int(ctx.trace_flags)
        else:
            record.trace_id = ""
            record.span_id = ""
            record.trace_flags = 0
        record.service_name = self._service_name
        return True


def extend_logging_config(logging_config: dict) -> None:
    """Adapt a Django LOGGING dict in place for OTel. No-op unless OTel bootstraps.

    Names the observability loggers explicitly whenever OTel bootstraps. Both
    settings modules apply LOGGING with disable_existing_loggers=True, and by
    then the bootstrap has already created `plane.observability.*` and
    `opentelemetry.*` loggers — any logger not named here would be disabled,
    silencing export errors, instrumentor failures and flush warnings.

    When logs are exported (is_log_export_active), every Plane logger also gets
    the OTLP handler. Uvicorn's and gunicorn's loggers are not in LOGGING and so
    stay out: their access lines hold raw request URLs, secrets included.

    Only when traces are exported (is_otel_active), also extends the JSON
    formatter's fmt with the trace-context fields and attaches
    TraceContextFilter to every handler. Attaching at the handler level (rather
    than the root logger) is required because most plane.* loggers set
    propagate=False; runtime mutation also wouldn't survive Django's dictConfig.
    The off path leaves the log schema byte-for-byte unchanged.

    Shared by settings/local.py and settings/production.py so the two stay in
    lockstep.
    """
    if not (is_otel_enabled() and has_otel_endpoint()):
        return
    if is_log_export_active():
        logging_config["handlers"]["otlp"] = {
            "()": "opentelemetry.instrumentation.logging.handler.LoggingHandler",
            "level": "INFO",
        }
        for config in logging_config["loggers"].values():
            # First, so TraceContextFilter (which edits the shared record on its way
            # to the console) has not yet duplicated the trace ids as attributes.
            config["handlers"] = ["otlp", *config["handlers"]]
        # The rest of plane.*, e.g. getLogger(__name__), which has no entry of its own.
        logging_config["loggers"]["plane"] = {
            "level": "INFO",
            "handlers": ["otlp", "console"],
            "propagate": False,
        }
    # Added after the loop: exporting an export failure would feed back on itself.
    logging_config["loggers"]["plane.observability"] = {
        "level": "INFO",
        "handlers": ["console"],
        "propagate": False,
    }
    logging_config["loggers"]["opentelemetry"] = {
        "level": "WARNING",
        "handlers": ["console"],
        "propagate": False,
    }

    if not is_otel_active():
        return
    logging_config["formatters"]["json"]["fmt"] = (
        "%(levelname)s %(asctime)s %(module)s %(name)s %(message)s " + _TRACE_LOG_FIELDS
    )
    logging_config.setdefault("filters", {})["trace_context"] = {
        "()": "plane.observability.logging.TraceContextFilter",
    }
    for name, handler in logging_config["handlers"].items():
        if name == "otlp":
            continue  # reads the active span itself
        existing = list(handler.get("filters", []))
        if "trace_context" not in existing:
            existing.append("trace_context")
        handler["filters"] = existing
