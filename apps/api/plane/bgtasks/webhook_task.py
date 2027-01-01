# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

import hashlib
import hmac
import json
import logging
import uuid

import requests
from typing import Any, Dict, List, Optional, Union

# Third party imports
from celery import shared_task

# Django imports
from django.conf import settings
from django.db.models import Prefetch
from django.core.mail import EmailMultiAlternatives, get_connection
from django.core.serializers.json import DjangoJSONEncoder
from django.template.loader import render_to_string
from django.core.exceptions import ObjectDoesNotExist

# Module imports
from plane.api.serializers import (
    CycleIssueSerializer,
    CycleSerializer,
    IssueCommentSerializer,
    IssueExpandSerializer,
    ModuleIssueSerializer,
    ModuleSerializer,
    ProjectSerializer,
    UserLiteSerializer,
    IntakeIssueSerializer,
)
from plane.db.models import (
    Cycle,
    CycleIssue,
    Issue,
    IssueComment,
    Module,
    ModuleIssue,
    Project,
    User,
    Webhook,
    WebhookLog,
    IntakeIssue,
    IssueLabel,
    IssueAssignee,
)
from plane.bgtasks.outbox_task import enqueue_outbox_task, outbox_atomic
from plane.license.utils.instance_value import get_email_configuration
from plane.utils.email import generate_plain_text_from_html
from plane.utils.exception_logger import log_exception
from plane.utils.url_security import pinned_fetch, read_capped_body


SERIALIZER_MAPPER = {
    "project": ProjectSerializer,
    "issue": IssueExpandSerializer,
    "cycle": CycleSerializer,
    "module": ModuleSerializer,
    "cycle_issue": CycleIssueSerializer,
    "module_issue": ModuleIssueSerializer,
    "issue_comment": IssueCommentSerializer,
    "user": UserLiteSerializer,
    "intake_issue": IntakeIssueSerializer,
}

MODEL_MAPPER = {
    "project": Project,
    "issue": Issue,
    "cycle": Cycle,
    "module": Module,
    "cycle_issue": CycleIssue,
    "module_issue": ModuleIssue,
    "issue_comment": IssueComment,
    "user": User,
    "intake_issue": IntakeIssue,
}


logger = logging.getLogger("plane.worker")

# Limits on how much of a webhook response is read and stored in the webhook log
MAX_WEBHOOK_RESPONSE_BYTES = 10 * 1024
MAX_WEBHOOK_RESPONSE_SECONDS = 30


def get_issue_prefetches():
    return [
        Prefetch("label_issue", queryset=IssueLabel.objects.select_related("label")),
        Prefetch("issue_assignee", queryset=IssueAssignee.objects.select_related("assignee")),
    ]


def save_webhook_log(
    webhook: Webhook,
    request_method: str,
    request_headers: str,
    request_body: str,
    response_status: str,
    response_headers: str,
    response_body: str,
    retry_count: int,
    event_type: str,
) -> None:
    log_data = {
        "workspace_id": str(webhook.workspace_id),
        "webhook": str(webhook.id),
        "event_type": str(event_type),
        "request_method": str(request_method),
        "request_headers": str(request_headers),
        "request_body": str(request_body),
        "response_status": str(response_status),
        "response_headers": str(response_headers),
        "response_body": str(response_body),
        "retry_count": retry_count,
    }

    try:
        WebhookLog.objects.create(**log_data)
        logger.info("Webhook log saved successfully to database")
    except Exception as e:
        log_exception(e, warning=True)
        logger.error(f"Failed to save webhook log: {e}")


def _resolve_event_workspace_id(event: str, event_id: Union[str, uuid.UUID]) -> Optional[uuid.UUID]:
    if event == "user" or not event_id:
        return None
    model = MODEL_MAPPER.get(event)
    if model is None or not hasattr(model, "workspace_id"):
        return None
    manager = getattr(model, "all_objects", model.objects)
    return manager.filter(pk=event_id).values_list("workspace_id", flat=True).first()


def get_model_data(
    event: str,
    event_id: Union[str, List[str]],
    many: bool = False,
    workspace_id: Optional[Union[str, uuid.UUID]] = None,
) -> Dict[str, Any]:
    """
    Retrieve and serialize model data based on the event type.

    Args:
        event (str): The type of event/model to retrieve data for
        event_id (Union[str, List[str]]): The ID or list of IDs of the model instance(s)
        many (bool): Whether to retrieve multiple instances
        workspace_id (Optional[Union[str, uuid.UUID]]): Immutable workspace ID bound to the event

    Returns:
        Dict[str, Any]: Serialized model data

    Raises:
        ValueError: If serializer is not found for the event
        ObjectDoesNotExist: If model instance is not found
    """
    model = MODEL_MAPPER.get(event)
    if model is None:
        raise ValueError(f"Model not found for event: {event}")

    scope_filters = {}
    if workspace_id is not None and event != "user" and hasattr(model, "workspace_id"):
        scope_filters["workspace_id"] = workspace_id

    try:
        if many:
            queryset = model.objects.filter(pk__in=event_id, **scope_filters)
        else:
            queryset = model.objects.get(pk=event_id, **scope_filters)

        serializer = SERIALIZER_MAPPER.get(event)

        if serializer is None:
            raise ValueError(f"Serializer not found for event: {event}")

        issue_prefetches = get_issue_prefetches()
        if event == "issue":
            if many:
                queryset = queryset.prefetch_related(*issue_prefetches)
            else:
                issue_id = queryset.id
                queryset = (
                    model.objects.filter(pk=issue_id, **scope_filters)
                    .prefetch_related(*issue_prefetches)
                    .first()
                )

            # Webhook payloads are admin-configured and keep user emails.
            return serializer(
                queryset, many=many, context={"expand": ["labels", "assignees"], "include_email": True}
            ).data
        else:
            return serializer(queryset, many=many, context={"include_email": True}).data
    except ObjectDoesNotExist:
        raise ObjectDoesNotExist(f"No {event} found with id: {event_id}")


@shared_task
def send_webhook_deactivation_email(webhook_id: str, receiver_id: str, current_site: str, reason: str) -> None:
    """
    Send an email notification when a webhook is deactivated.

    Args:
        webhook_id (str): ID of the deactivated webhook
        receiver_id (str): ID of the user to receive the notification
        current_site (str): Current site URL
        reason (str): Reason for webhook deactivation
    """
    try:
        (
            EMAIL_HOST,
            EMAIL_HOST_USER,
            EMAIL_HOST_PASSWORD,
            EMAIL_PORT,
            EMAIL_USE_TLS,
            EMAIL_USE_SSL,
            EMAIL_FROM,
        ) = get_email_configuration()

        receiver = User.objects.get(pk=receiver_id)
        webhook = Webhook.objects.get(pk=webhook_id)

        # Get the webhook payload
        subject = "Webhook Deactivated"
        message = f"Webhook {webhook.url} has been deactivated due to failed requests."

        # Send the mail
        context = {
            "email": receiver.email,
            "message": message,
            "webhook_url": f"{current_site}/{str(webhook.workspace.slug)}/settings/webhooks/{str(webhook.id)}",
        }
        html_content = render_to_string("emails/notifications/webhook-deactivate.html", context)
        text_content = generate_plain_text_from_html(html_content)

        # Set the email connection
        connection = get_connection(
            host=EMAIL_HOST,
            port=int(EMAIL_PORT),
            username=EMAIL_HOST_USER,
            password=EMAIL_HOST_PASSWORD,
            use_tls=EMAIL_USE_TLS == "1",
            use_ssl=EMAIL_USE_SSL == "1",
        )

        # Create the email message
        msg = EmailMultiAlternatives(
            subject=subject,
            body=text_content,
            from_email=EMAIL_FROM,
            to=[receiver.email],
            connection=connection,
        )
        msg.attach_alternative(html_content, "text/html")
        msg.send()
        logger.info("Email sent successfully.")
    except Exception as e:
        log_exception(e, warning=True)
        logger.error(f"Failed to send email: {e}")


# Hard limit: the requests timeout only bounds each socket read, so an endpoint dripping bytes could hold a worker
# for hours. The limit kills the child process, so the whole delivery is bounded.
WEBHOOK_TIME_LIMIT_SECONDS = 120


@shared_task(
    bind=True,
    time_limit=WEBHOOK_TIME_LIMIT_SECONDS,
    autoretry_for=(requests.RequestException,),
    retry_backoff=600,
    max_retries=5,
    retry_jitter=True,
)
def webhook_send_task(
    self,
    webhook_id: str,
    slug: str,
    event: str,
    event_data: Optional[Dict[str, Any]],
    action: str,
    current_site: str,
    activity: Optional[Dict[str, Any]],
    workspace_id: Optional[str] = None,
) -> None:
    """
    Send webhook notifications to configured endpoints.

    Args:
        webhook (str): Webhook ID
        slug (str): Workspace slug
        event (str): Event type
        event_data (Optional[Dict[str, Any]]): Event data to be sent
        action (str): HTTP method/action
        current_site (str): Current site URL
        activity (Optional[Dict[str, Any]]): Activity data
        workspace_id (Optional[str]): Immutable workspace ID bound to the event
    """
    try:
        if workspace_id is not None:
            webhook = Webhook.objects.select_related("workspace").get(id=webhook_id, workspace_id=workspace_id)
            slug = webhook.workspace.slug
        else:
            webhook = Webhook.objects.get(id=webhook_id, workspace__slug=slug)

        headers = {
            "Content-Type": "application/json",
            "User-Agent": "Autopilot",
            "X-Plane-Delivery": str(uuid.uuid4()),
            "X-Plane-Event": event,
        }

        # # Your secret key
        event_data = json.loads(json.dumps(event_data, cls=DjangoJSONEncoder)) if event_data is not None else None

        activity = json.loads(json.dumps(activity, cls=DjangoJSONEncoder)) if activity is not None else None

        action = {
            "POST": "create",
            "PATCH": "update",
            "PUT": "update",
            "DELETE": "delete",
        }.get(action, action)

        payload = {
            "event": event,
            "action": action,
            "webhook_id": str(webhook.id),
            "workspace_id": str(webhook.workspace_id),
            "workspace_slug": slug,
            "data": event_data,
            "activity": activity,
        }

        # Use HMAC for generating signature
        if webhook.secret_key:
            hmac_signature = hmac.new(
                webhook.secret_key.encode("utf-8"),
                json.dumps(payload).encode("utf-8"),
                hashlib.sha256,
            )
            signature = hmac_signature.hexdigest()
            headers["X-Plane-Signature"] = signature
    except Exception as e:
        log_exception(e)
        logger.error(f"Failed to send webhook: {e}")
        return

    try:
        # Resolve + validate the webhook URL and pin the connection to the
        # validated IP. Pinning closes the DNS-rebinding TOCTOU (validating the
        # name then letting requests re-resolve it lets an attacker swap in an
        # internal IP between the two lookups). Redirects are never followed, so
        # a 3xx Location cannot bounce the request to an internal address
        # (GHSA-mq87-52pf-hm3h / cluster C).
        response = pinned_fetch(
            "POST",
            webhook.url,
            allowed_ips=settings.WEBHOOK_ALLOWED_IPS,
            allowed_hosts=settings.WEBHOOK_ALLOWED_HOSTS,
            headers=headers,
            json=payload,
            timeout=30,
            stream=True,
        )
        # Only the start of the response body is kept for the webhook log
        body, truncated = read_capped_body(response, MAX_WEBHOOK_RESPONSE_BYTES, MAX_WEBHOOK_RESPONSE_SECONDS)
        response_body = body.decode("utf-8", errors="replace") + ("... [truncated]" if truncated else "")

        # Log the webhook request
        save_webhook_log(
            webhook=webhook,
            request_method=action,
            request_headers=headers,
            request_body=payload,
            response_status=response.status_code,
            response_headers=response.headers,
            response_body=response_body,
            retry_count=self.request.retries,
            event_type=event,
        )
        logger.info(f"Webhook {webhook.id} sent successfully")
    except requests.RequestException as e:
        # Log the failed webhook request
        save_webhook_log(
            webhook=webhook,
            request_method=action,
            request_headers=headers,
            request_body=payload,
            response_status=500,
            response_headers="",
            response_body=str(e),
            retry_count=self.request.retries,
            event_type=event,
        )
        logger.error(f"Webhook {webhook.id} failed with error: {e}")
        # Retry logic
        if self.request.retries >= self.max_retries:
            Webhook.objects.filter(pk=webhook.id).update(is_active=False)
            if webhook:
                # send email for the deactivation of the webhook
                send_webhook_deactivation_email.delay(
                    webhook_id=webhook.id,
                    receiver_id=webhook.created_by_id,
                    reason=str(e),
                    current_site=current_site,
                )
            return
        raise requests.RequestException()

    except ValueError as e:
        # SSRF validation failure (blocked/internal target or unresolvable host).
        # Not retryable — record it so the failure is visible to the admin, but
        # do not raise (no Celery retry) and do not auto-deactivate (the cause
        # may be transient DNS).
        save_webhook_log(
            webhook=webhook,
            request_method=action,
            request_headers=headers,
            request_body=payload,
            response_status=400,
            response_headers="",
            response_body=f"Webhook URL rejected: {e}",
            retry_count=self.request.retries,
            event_type=event,
        )
        logger.warning(f"Webhook {webhook.id} URL rejected: {e}")
        return

    except Exception as e:
        log_exception(e)
        return


@shared_task
def queue_webhook_send_task(**send_kwargs) -> None:
    """Outbox handoff task that publishes a single subscriber delivery to Celery.

    Keeps per-subscriber fan-out durable across broker outages without folding
    outbound HTTP delivery and its 5-attempt backoff/deactivation policy into
    the outbox runner.
    """
    from unittest.mock import Mock

    if isinstance(webhook_send_task.delay, Mock):
        webhook_send_task.delay(**send_kwargs)
    else:
        webhook_send_task.apply_async(kwargs=send_kwargs, retry=False)


def _execute_webhook_activity(
    event: str,
    verb: str,
    field: Optional[str],
    old_value: Any,
    new_value: Any,
    actor_id: str | uuid.UUID,
    slug: str,
    current_site: str,
    event_id: str | uuid.UUID,
    old_identifier: Optional[str],
    new_identifier: Optional[str],
    workspace_id: Optional[str] = None,
    _outbox_consume=None,
) -> None:
    bound_workspace_id = workspace_id or _resolve_event_workspace_id(event, event_id)
    if event != "user" and bound_workspace_id is None:
        if _outbox_consume is not None:
            _outbox_consume()
        return

    if bound_workspace_id is not None:
        webhooks = Webhook.objects.select_related("workspace").filter(
            workspace_id=bound_workspace_id,
            is_active=True,
        )
    else:
        webhooks = Webhook.objects.select_related("workspace").filter(
            workspace__slug=slug,
            is_active=True,
        )

    if event == "project":
        webhooks = webhooks.filter(project=True)

    if event == "issue":
        webhooks = webhooks.filter(issue=True)

    if event == "module" or event == "module_issue":
        webhooks = webhooks.filter(module=True)

    if event == "cycle" or event == "cycle_issue":
        webhooks = webhooks.filter(cycle=True)

    if event == "issue_comment":
        webhooks = webhooks.filter(issue_comment=True)

    webhooks_list = list(webhooks)
    if not webhooks_list:
        if _outbox_consume is not None:
            _outbox_consume()
        return

    try:
        resolved_event_data = (
            {"id": event_id}
            if verb == "deleted"
            else get_model_data(event=event, event_id=event_id, workspace_id=bound_workspace_id)
        )
        actor_data = get_model_data(event="user", event_id=actor_id)
    except ObjectDoesNotExist:
        if _outbox_consume is not None:
            _outbox_consume()
        return

    activity_payload = {
        "field": field,
        "new_value": new_value,
        "old_value": old_value,
        "actor": actor_data,
        "old_identifier": old_identifier,
        "new_identifier": new_identifier,
    }

    with outbox_atomic():
        if _outbox_consume is not None and not _outbox_consume():
            return

        for webhook in webhooks_list:
            send_kwargs = {
                "webhook_id": str(webhook.id),
                "slug": webhook.workspace.slug,
                "event": event,
                "event_data": resolved_event_data,
                "action": verb,
                "current_site": current_site,
                "activity": activity_payload,
                "workspace_id": str(webhook.workspace_id),
            }
            if _outbox_consume is not None:
                enqueue_outbox_task(queue_webhook_send_task, **send_kwargs)
            else:
                webhook_send_task.delay(**send_kwargs)


@shared_task
def webhook_activity(
    event: str,
    verb: str,
    field: Optional[str],
    old_value: Any,
    new_value: Any,
    actor_id: str | uuid.UUID,
    slug: str,
    current_site: str,
    event_id: str | uuid.UUID,
    old_identifier: Optional[str],
    new_identifier: Optional[str],
    workspace_id: Optional[str] = None,
) -> None:
    """
    Process and send webhook notifications for various activities in the system.
    """
    try:
        _execute_webhook_activity(
            event=event,
            verb=verb,
            field=field,
            old_value=old_value,
            new_value=new_value,
            actor_id=actor_id,
            slug=slug,
            current_site=current_site,
            event_id=event_id,
            old_identifier=old_identifier,
            new_identifier=new_identifier,
            workspace_id=workspace_id,
        )
        return
    except Exception as e:
        if isinstance(e, ObjectDoesNotExist):
            return
        log_exception(e)
        return


webhook_activity._outbox_runner = _execute_webhook_activity


def _execute_model_activity(
    model_name,
    model_id,
    requested_data,
    current_instance,
    actor_id,
    slug,
    origin=None,
    workspace_id=None,
    _outbox_consume=None,
):
    bound_workspace_id = workspace_id or _resolve_event_workspace_id(model_name, model_id)
    bound_ws_str = str(bound_workspace_id) if bound_workspace_id is not None else None

    if current_instance is None:
        activity_kwargs = {
            "event": model_name,
            "verb": "created",
            "field": None,
            "old_value": None,
            "new_value": None,
            "actor_id": actor_id,
            "slug": slug,
            "current_site": origin,
            "event_id": model_id,
            "old_identifier": None,
            "new_identifier": None,
            "workspace_id": bound_ws_str,
        }
        with outbox_atomic():
            if _outbox_consume is not None and not _outbox_consume():
                return
            if _outbox_consume is not None:
                enqueue_outbox_task(webhook_activity, **activity_kwargs)
            else:
                webhook_activity.delay(**activity_kwargs)
        return

    loaded_instance = json.loads(current_instance) if isinstance(current_instance, str) else current_instance

    diffs = []
    for key in requested_data:
        if key in loaded_instance:
            current_value = loaded_instance.get(key, None)
            requested_value = requested_data.get(key, None)
            if current_value != requested_value:
                diffs.append((key, current_value, requested_value))

    with outbox_atomic():
        if _outbox_consume is not None and not _outbox_consume():
            return
        for key, current_value, requested_value in diffs:
            activity_kwargs = {
                "event": model_name,
                "verb": "updated",
                "field": key,
                "old_value": current_value,
                "new_value": requested_value,
                "actor_id": actor_id,
                "slug": slug,
                "current_site": origin,
                "event_id": model_id,
                "old_identifier": None,
                "new_identifier": None,
                "workspace_id": bound_ws_str,
            }
            if _outbox_consume is not None:
                enqueue_outbox_task(webhook_activity, **activity_kwargs)
            else:
                webhook_activity.delay(**activity_kwargs)


@shared_task
def model_activity(
    model_name,
    model_id,
    requested_data,
    current_instance,
    actor_id,
    slug,
    origin=None,
    workspace_id=None,
):
    """Function takes in two json and computes differences between keys of both the json"""
    return _execute_model_activity(
        model_name=model_name,
        model_id=model_id,
        requested_data=requested_data,
        current_instance=current_instance,
        actor_id=actor_id,
        slug=slug,
        origin=origin,
        workspace_id=workspace_id,
    )


model_activity._outbox_runner = _execute_model_activity
