# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""The instance admin's AI services and models. A key goes in and never comes back."""

# Python imports
import time

# Django imports
from django.db import transaction

# Third party imports
from rest_framework import status
from rest_framework.response import Response

# Module imports
from plane.ai import client
from plane.db.models import AIModel, AIProvider
from plane.license.utils.encryption import encrypt_data
from plane.utils.ip_address import validate_url

from .base import BaseAPIView

TEST_TIMEOUT = 45


def _model(model) -> dict:
    return {
        "id": str(model.pk),
        "provider": str(model.provider_id),
        "model_id": model.model_id,
        "label": model.label,
        "supports_vision": model.supports_vision,
        "supports_video": model.supports_video,
        "supports_documents": model.supports_documents,
        "context_length": model.context_length,
        "max_output": model.max_output,
        "supports_tools": model.supports_tools,
        "enabled": model.enabled,
        "default_rank": model.default_rank,
        "small_rank": model.small_rank,
    }


def _provider(provider) -> dict:
    return {
        "id": str(provider.pk),
        "name": provider.name,
        "base_url": provider.base_url,
        "has_key": bool(provider.api_key),
        "enabled": provider.enabled,
        "allow_internal": provider.allow_internal,
        "max_concurrency": provider.max_concurrency,
        "requests_per_minute": provider.requests_per_minute,
        "models": [_model(model) for model in provider.models.all()],
    }


def _refused(message: str) -> Response:
    return Response({"error": message}, status=status.HTTP_400_BAD_REQUEST)


def _number(data, field: str, low: int, high: int, current: int) -> int:
    value = data.get(field, current)
    if type(value) is not int or not low <= value <= high:
        raise ValueError(f"{field} must be a number from {low} to {high}")
    return value


def _flag(data, field: str, current: bool) -> bool:
    value = data.get(field, current)
    if not isinstance(value, bool):
        raise ValueError(f"{field} must be true or false")
    return value


def _apply_provider(provider: AIProvider, data) -> None:
    name = str(data.get("name", provider.name)).strip()
    base_url = str(data.get("base_url", provider.base_url)).strip().rstrip("/")
    if not name or len(name) > 80:
        raise ValueError("A name of up to 80 characters is required")
    if len(base_url) > 500 or not base_url.startswith(("https://", "http://")):
        raise ValueError("base_url must be an http or https address")
    allow_internal = _flag(data, "allow_internal", provider.allow_internal)
    if not allow_internal:
        validate_url(base_url)
    key = data.get("api_key")
    if key is not None:
        key = str(key).strip()
    # the stored key was given for one address; it is not sent to another one unasked
    if base_url != provider.base_url and provider.api_key and not key:
        raise ValueError("Enter the key again when you change the address")
    provider.name, provider.base_url, provider.allow_internal = name, base_url, allow_internal
    if key:
        provider.api_key = encrypt_data(key)
    provider.enabled = _flag(data, "enabled", provider.enabled)
    provider.max_concurrency = _number(data, "max_concurrency", 1, 500, provider.max_concurrency)
    provider.requests_per_minute = _number(data, "requests_per_minute", 0, 100000, provider.requests_per_minute)


def _apply_model(model: AIModel, data) -> None:
    model_id = str(data.get("model_id", model.model_id)).strip()
    if not model_id or len(model_id) > 120:
        raise ValueError("A model id of up to 120 characters is required")
    if AIModel.objects.filter(provider=model.provider, model_id=model_id).exclude(pk=model.pk).exists():
        raise ValueError("This service already has this model")
    model.model_id = model_id
    model.label = str(data.get("label", model.label) or "").strip()
    if len(model.label) > 80:
        raise ValueError("A label is up to 80 characters")
    model.context_length = _number(data, "context_length", 1000, 10_000_000, model.context_length)
    model.max_output = _number(data, "max_output", 1, 1_000_000, model.max_output)
    for field in ("supports_tools", "supports_vision", "supports_video", "supports_documents"):
        setattr(model, field, _flag(data, field, getattr(model, field)))
    model.enabled = _flag(data, "enabled", model.enabled)
    for field in ("default_rank", "small_rank"):
        if field in data:
            value = data[field]
            if value is not None and (type(value) is not int or not 1 <= value <= 100):
                raise ValueError(f"{field} must be empty or a number from 1 to 100")
            setattr(model, field, value)


def _saved(instance, apply, data, serialize, created=False) -> Response:
    try:
        apply(instance, data)
    except ValueError as error:
        return _refused(str(error))
    instance.save()
    instance.refresh_from_db()
    return Response(serialize(instance), status=status.HTTP_201_CREATED if created else status.HTTP_200_OK)


class AIProviderEndpoint(BaseAPIView):
    def get(self, request):
        providers = AIProvider.objects.prefetch_related("models")
        return Response({"providers": [_provider(provider) for provider in providers]})

    def post(self, request):
        """A service and its models are written together, or nothing is."""
        models = request.data.get("models", [])
        if not isinstance(models, list) or len(models) > 50 or not all(isinstance(m, dict) for m in models):
            return _refused("models is a list of up to 50 models")
        provider = AIProvider()
        try:
            with transaction.atomic():
                _apply_provider(provider, request.data)
                provider.save()
                for place, data in enumerate(models, start=1):
                    model = AIModel(provider=provider)
                    # tried in the order they were given unless the admin says otherwise
                    _apply_model(model, {"default_rank": place, **data})
                    model.save()
        except ValueError as error:
            return _refused(str(error))
        provider.refresh_from_db()
        return Response(_provider(provider), status=status.HTTP_201_CREATED)


class AIProviderDetailEndpoint(BaseAPIView):
    def patch(self, request, pk):
        provider = AIProvider.objects.filter(pk=pk).first()
        if provider is None:
            return Response(status=status.HTTP_404_NOT_FOUND)
        return _saved(provider, _apply_provider, request.data, _provider)

    def delete(self, request, pk):
        AIProvider.objects.filter(pk=pk).delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


class AIModelEndpoint(BaseAPIView):
    def post(self, request, pk):
        provider = AIProvider.objects.filter(pk=pk).first()
        if provider is None:
            return Response(status=status.HTTP_404_NOT_FOUND)
        return _saved(AIModel(provider=provider), _apply_model, request.data, _model, created=True)


class AIModelDetailEndpoint(BaseAPIView):
    def patch(self, request, pk):
        model = AIModel.objects.filter(pk=pk).first()
        if model is None:
            return Response(status=status.HTTP_404_NOT_FOUND)
        return _saved(model, _apply_model, request.data, _model)

    def delete(self, request, pk):
        AIModel.objects.filter(pk=pk).delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


class AIModelTestEndpoint(BaseAPIView):
    """One small real call through a worker, so a wrong key or address shows at once."""

    def post(self, request, pk):
        model = AIModel.objects.select_related("provider").filter(pk=pk).first()
        if model is None:
            return Response(status=status.HTTP_404_NOT_FOUND)
        started = time.monotonic()
        try:
            response = client.call(
                model, [{"role": "user", "content": "Reply with the word OK."}], max_tokens=16, timeout=TEST_TIMEOUT
            )
            reply = client.text_of(response)
        except client.AIError as error:
            return Response({"ok": False, "error": str(error)})
        return Response(
            {
                "ok": True,
                "reply": reply[:200],
                "ms": int((time.monotonic() - started) * 1000),
                "usage": response.get("usage"),
            }
        )
