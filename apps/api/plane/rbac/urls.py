from django.urls import path

from plane.rbac.views import (
    CompanyTypeApplyEndpoint,
    CompanyTypeListEndpoint,
    MemberCreateEndpoint,
    RoleTemplateApplyEndpoint,
    WorkspaceDirectoryEndpoint,
    MemberRoleListEndpoint,
    MemberRoleUpdateEndpoint,
    MyPermissionsEndpoint,
    PermissionCatalogEndpoint,
    PermissionGroupDetailEndpoint,
    PermissionGroupListCreateEndpoint,
    RoleDetailEndpoint,
    RoleListCreateEndpoint,
    TeamDetailEndpoint,
    TeamListCreateEndpoint,
)

urlpatterns = [
    path("workspaces/<str:slug>/directory/", WorkspaceDirectoryEndpoint.as_view(), name="workspace-directory"),
    path("workspaces/<str:slug>/rbac/me/", MyPermissionsEndpoint.as_view(), name="rbac-me"),
    path("workspaces/<str:slug>/rbac/permissions/", PermissionCatalogEndpoint.as_view(), name="rbac-permissions"),
    path(
        "workspaces/<str:slug>/rbac/permission-groups/",
        PermissionGroupListCreateEndpoint.as_view(),
        name="rbac-permission-groups",
    ),
    path(
        "workspaces/<str:slug>/rbac/permission-groups/<uuid:pk>/",
        PermissionGroupDetailEndpoint.as_view(),
        name="rbac-permission-group-detail",
    ),
    path(
        "workspaces/<str:slug>/rbac/templates/apply/",
        RoleTemplateApplyEndpoint.as_view(),
        name="rbac-apply-template",
    ),
    path(
        "workspaces/<str:slug>/rbac/company-types/",
        CompanyTypeListEndpoint.as_view(),
        name="rbac-company-types",
    ),
    path(
        "workspaces/<str:slug>/rbac/company-types/apply/",
        CompanyTypeApplyEndpoint.as_view(),
        name="rbac-company-types-apply",
    ),
    path("workspaces/<str:slug>/rbac/roles/", RoleListCreateEndpoint.as_view(), name="rbac-roles"),
    path("workspaces/<str:slug>/rbac/roles/<uuid:pk>/", RoleDetailEndpoint.as_view(), name="rbac-role-detail"),
    path("workspaces/<str:slug>/rbac/members/", MemberRoleListEndpoint.as_view(), name="rbac-members"),
    path(
        "workspaces/<str:slug>/rbac/members/create/",
        MemberCreateEndpoint.as_view(),
        name="rbac-member-create",
    ),
    path(
        "workspaces/<str:slug>/rbac/members/<uuid:user_id>/",
        MemberRoleUpdateEndpoint.as_view(),
        name="rbac-member-role",
    ),
    path("workspaces/<str:slug>/rbac/teams/", TeamListCreateEndpoint.as_view(), name="rbac-teams"),
    path("workspaces/<str:slug>/rbac/teams/<uuid:pk>/", TeamDetailEndpoint.as_view(), name="rbac-team-detail"),
]
