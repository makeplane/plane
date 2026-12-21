from django.urls import path

from plane.recurring.views import (
    RecurringGenerateEndpoint,
    RecurringSummaryEndpoint,
    TodoItemUpdateEndpoint,
    TodoPeriodDetailEndpoint,
    TodoPeriodListEndpoint,
    TodoTemplateDetailEndpoint,
    TodoTemplateListCreateEndpoint,
)

urlpatterns = [
    path(
        "workspaces/<str:slug>/recurring/templates/",
        TodoTemplateListCreateEndpoint.as_view(),
        name="recurring-templates",
    ),
    path(
        "workspaces/<str:slug>/recurring/templates/<uuid:pk>/",
        TodoTemplateDetailEndpoint.as_view(),
        name="recurring-template-detail",
    ),
    path(
        "workspaces/<str:slug>/recurring/generate/",
        RecurringGenerateEndpoint.as_view(),
        name="recurring-generate",
    ),
    path(
        "workspaces/<str:slug>/recurring/todos/",
        TodoPeriodListEndpoint.as_view(),
        name="recurring-todos",
    ),
    path(
        "workspaces/<str:slug>/recurring/todos/<uuid:pk>/",
        TodoPeriodDetailEndpoint.as_view(),
        name="recurring-todo-detail",
    ),
    path(
        "workspaces/<str:slug>/recurring/todos/<uuid:pk>/items/<uuid:item_pk>/",
        TodoItemUpdateEndpoint.as_view(),
        name="recurring-todo-item",
    ),
    path(
        "workspaces/<str:slug>/recurring/summary/",
        RecurringSummaryEndpoint.as_view(),
        name="recurring-summary",
    ),
]
