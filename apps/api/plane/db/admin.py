from django.contrib import admin

from plane.db.models import Issue, Project, User, Workspace, WorkspaceMember


@admin.register(User)
class UserAdmin(admin.ModelAdmin):
    list_display = ("email", "username", "is_superuser", "is_active", "last_login")
    search_fields = ("email", "username")


@admin.register(Workspace)
class WorkspaceAdmin(admin.ModelAdmin):
    list_display = ("name", "slug", "owner", "created_at")
    search_fields = ("name", "slug")


@admin.register(WorkspaceMember)
class WorkspaceMemberAdmin(admin.ModelAdmin):
    list_display = ("workspace", "member", "role")
    list_filter = ("role",)


@admin.register(Project)
class ProjectAdmin(admin.ModelAdmin):
    list_display = ("name", "identifier", "workspace", "created_at")
    search_fields = ("name", "identifier")


@admin.register(Issue)
class IssueAdmin(admin.ModelAdmin):
    list_display = ("name", "project", "sequence_id", "created_at")
    search_fields = ("name",)
