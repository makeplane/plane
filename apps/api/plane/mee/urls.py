from django.urls import path

from plane.mee.views import (
    EvaluationDetailEndpoint,
    EvaluationListEndpoint,
    EvaluationReviewEndpoint,
    EvaluationSubmitEndpoint,
    FrameworkDetailEndpoint,
    FrameworkListCreateEndpoint,
    IndicatorDetailEndpoint,
    IndicatorListCreateEndpoint,
    MEReportExportEndpoint,
    MEReportSummaryEndpoint,
    PeriodDetailEndpoint,
    PeriodListCreateEndpoint,
    TargetDetailEndpoint,
    TargetListCreateEndpoint,
)

urlpatterns = [
    path("workspaces/<str:slug>/mee/frameworks/", FrameworkListCreateEndpoint.as_view(), name="mee-frameworks"),
    path(
        "workspaces/<str:slug>/mee/frameworks/<uuid:pk>/",
        FrameworkDetailEndpoint.as_view(),
        name="mee-framework-detail",
    ),
    path("workspaces/<str:slug>/mee/indicators/", IndicatorListCreateEndpoint.as_view(), name="mee-indicators"),
    path(
        "workspaces/<str:slug>/mee/indicators/<uuid:pk>/",
        IndicatorDetailEndpoint.as_view(),
        name="mee-indicator-detail",
    ),
    path("workspaces/<str:slug>/mee/periods/", PeriodListCreateEndpoint.as_view(), name="mee-periods"),
    path(
        "workspaces/<str:slug>/mee/periods/<uuid:pk>/",
        PeriodDetailEndpoint.as_view(),
        name="mee-period-detail",
    ),
    path("workspaces/<str:slug>/mee/targets/", TargetListCreateEndpoint.as_view(), name="mee-targets"),
    path(
        "workspaces/<str:slug>/mee/targets/<uuid:pk>/",
        TargetDetailEndpoint.as_view(),
        name="mee-target-detail",
    ),
    path("workspaces/<str:slug>/mee/evaluations/", EvaluationListEndpoint.as_view(), name="mee-evaluations"),
    path(
        "workspaces/<str:slug>/mee/evaluations/<uuid:pk>/",
        EvaluationDetailEndpoint.as_view(),
        name="mee-evaluation-detail",
    ),
    path(
        "workspaces/<str:slug>/mee/evaluations/<uuid:pk>/submit/",
        EvaluationSubmitEndpoint.as_view(),
        name="mee-evaluation-submit",
    ),
    path(
        "workspaces/<str:slug>/mee/evaluations/<uuid:pk>/review/",
        EvaluationReviewEndpoint.as_view(),
        name="mee-evaluation-review",
    ),
    path(
        "workspaces/<str:slug>/mee/reports/summary/",
        MEReportSummaryEndpoint.as_view(),
        name="mee-report-summary",
    ),
    path(
        "workspaces/<str:slug>/mee/reports/export/",
        MEReportExportEndpoint.as_view(),
        name="mee-report-export",
    ),
]
