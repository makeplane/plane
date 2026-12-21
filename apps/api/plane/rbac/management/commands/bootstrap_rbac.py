from django.core.management.base import BaseCommand

from plane.rbac.bootstrap import apply_role_template, seed_existing_workspaces, sync_permission_catalog


class Command(BaseCommand):
    help = "Sync the permission catalog and seed default RBAC roles/groups for existing workspaces."

    def add_arguments(self, parser):
        parser.add_argument(
            "--apply-template",
            action="store_true",
            help="Create or reset the 8 organization role templates in every workspace.",
        )

    def handle(self, *args, **options):
        from plane.db.models import Workspace

        sync_permission_catalog()
        if options["apply_template"]:
            for workspace in Workspace.objects.all():
                apply_role_template(workspace, update_existing=True)
        else:
            seed_existing_workspaces()
        self.stdout.write(self.style.SUCCESS("RBAC catalog and workspace defaults are up to date."))
