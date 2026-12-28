# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""Mask secrets in error text and log fields before spans and logs leave the process.

A failed `requests` call repeats the URL it was given ("Max retries exceeded
with url: /services/T/B/<secret>"), and that text ends up in span exception
events, span statuses, log messages and tracebacks alike.

Imports the SDK at module scope, so only setup.py's provider factories may
import this module.
"""

from opentelemetry.sdk._logs import LogRecordProcessor
from opentelemetry.sdk.trace import Event, ReadableSpan
from opentelemetry.sdk.trace.export import SpanExporter
from opentelemetry.trace import Status

from plane.utils.url_redaction import redact_error_urls


def _redact_attributes(attributes):
    return {k: redact_error_urls(v) if isinstance(v, str) else v for k, v in (attributes or {}).items()}


def _redact_span_errors(span: ReadableSpan) -> ReadableSpan:
    if not span.events and not span.status.description:
        return span
    return ReadableSpan(
        name=span.name,
        context=span.context,
        parent=span.parent,
        resource=span.resource,
        attributes=span.attributes,
        events=[Event(event.name, _redact_attributes(event.attributes), event.timestamp) for event in span.events],
        links=span.links,
        kind=span.kind,
        status=Status(span.status.status_code, redact_error_urls(span.status.description or "") or None),
        start_time=span.start_time,
        end_time=span.end_time,
        instrumentation_scope=span.instrumentation_scope,
    )


class RedactingSpanExporter(SpanExporter):
    """Wraps the OTLP exporter: an ended span is read-only, so masking it means exporting a copy."""

    def __init__(self, exporter: SpanExporter):
        self._exporter = exporter

    def export(self, spans):
        return self._exporter.export([_redact_span_errors(span) for span in spans])

    def shutdown(self):
        self._exporter.shutdown()

    def force_flush(self, timeout_millis: int = 30000) -> bool:
        return self._exporter.force_flush(timeout_millis)


class RedactingLogProcessor(LogRecordProcessor):
    """Register before the batch processor, which queues the same record object."""

    def on_emit(self, log_record):
        record = log_record.log_record
        if isinstance(record.body, str):
            record.body = redact_error_urls(record.body)
        for key, value in _redact_attributes(record.attributes).items():
            record.attributes[key] = value
        # Celery attaches the task's arguments here: magic codes, reset tokens, email addresses.
        if record.attributes:
            record.attributes.pop("data", None)

    def shutdown(self):
        pass

    def force_flush(self, timeout_millis: int = 30000) -> bool:
        return True
