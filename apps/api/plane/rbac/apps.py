from django.apps import AppConfig
from django.db.models.signals import post_migrate, post_save


def _seed_workspace(sender, instance, created, raw=False, **kwargs):
    if raw or not created:
        return
    from plane.rbac.bootstrap import ensure_workspace_rbac

    ensure_workspace_rbac(instance)


def _post_migrate(sender, **kwargs):
    from plane.rbac.bootstrap import seed_existing_workspaces

    seed_existing_workspaces()


class RbacConfig(AppConfig):
    name = "plane.rbac"

    def ready(self):
        from plane.db.models import Workspace

        post_save.connect(
            _seed_workspace,
            sender=Workspace,
            dispatch_uid="plane.rbac.seed_workspace",
        )
        post_migrate.connect(_post_migrate, dispatch_uid="plane.rbac.post_migrate")
