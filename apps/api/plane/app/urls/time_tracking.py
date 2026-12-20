# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

# Django imports
from django.urls import path

# Module imports
from plane.app.views import (
    ProjectTimeTrackingSettingEndpoint,
    ProjectLoggedSecondsEndpoint,
    IssueWorklogEndpoint,
    IssueWorklogDetailEndpoint,
    IssueTimerStartEndpoint,
    IssueTimerPauseEndpoint,
    IssueTimerStopEndpoint,
    IssueTimerCancelEndpoint,
    WorkspaceActiveTimerEndpoint,
    WorkspaceRunningTimersEndpoint,
    WorkspaceTimeAllocationEndpoint,
)

urlpatterns = [
    # Running timers of everyone, shown on work item views
    path(
        "workspaces/<str:slug>/time-logs/running-timers/",
        WorkspaceRunningTimersEndpoint.as_view(),
        name="workspace-running-timers",
    ),
    # Planned time per member across the workspace's projects (Teams > Members)
    path(
        "workspaces/<str:slug>/time-allocation/",
        WorkspaceTimeAllocationEndpoint.as_view(),
        name="workspace-time-allocation",
    ),
    # Project Time Tracking Settings
    path(
        "workspaces/<str:slug>/projects/<uuid:project_id>/time-tracking-settings/",
        ProjectTimeTrackingSettingEndpoint.as_view(),
        name="project-time-tracking-settings",
    ),
    # Finished logged seconds per work item of a project (Analytic spend chart)
    path(
        "workspaces/<str:slug>/projects/<uuid:project_id>/time-logs/logged-seconds/",
        ProjectLoggedSecondsEndpoint.as_view(),
        name="project-logged-seconds",
    ),
    # Issue Time Logs (List, Aggregate Stats, Manual Log)
    path(
        "workspaces/<str:slug>/projects/<uuid:project_id>/issues/<uuid:issue_id>/time-logs/",
        IssueWorklogEndpoint.as_view(),
        name="issue-time-logs",
    ),
    # Issue Worklog Detail (Update, Delete)
    path(
        "workspaces/<str:slug>/projects/<uuid:project_id>/issues/<uuid:issue_id>/time-logs/<uuid:pk>/",
        IssueWorklogDetailEndpoint.as_view(),
        name="issue-time-log-detail",
    ),
    # Issue Timer Controls
    path(
        "workspaces/<str:slug>/projects/<uuid:project_id>/issues/<uuid:issue_id>/time-logs/timer/start/",
        IssueTimerStartEndpoint.as_view(),
        name="issue-timer-start",
    ),
    path(
        "workspaces/<str:slug>/projects/<uuid:project_id>/issues/<uuid:issue_id>/time-logs/timer/pause/",
        IssueTimerPauseEndpoint.as_view(),
        name="issue-timer-pause",
    ),
    path(
        "workspaces/<str:slug>/projects/<uuid:project_id>/issues/<uuid:issue_id>/time-logs/timer/stop/",
        IssueTimerStopEndpoint.as_view(),
        name="issue-timer-stop",
    ),
    path(
        "workspaces/<str:slug>/projects/<uuid:project_id>/issues/<uuid:issue_id>/time-logs/timer/cancel/",
        IssueTimerCancelEndpoint.as_view(),
        name="issue-timer-cancel",
    ),
    # Workspace Active Timer (for global floating widget sync)
    path(
        "workspaces/<str:slug>/time-logs/active-timer/",
        WorkspaceActiveTimerEndpoint.as_view(),
        name="workspace-active-timer",
    ),
]
