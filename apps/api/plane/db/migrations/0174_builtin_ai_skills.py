from django.db import migrations


def install(apps, schema_editor):
    from plane.assistant.skills import sync_builtin

    sync_builtin(apps.get_model("db", "AISkill"))


class Migration(migrations.Migration):
    dependencies = [("db", "0173_ai_skills_memory")]

    operations = [migrations.RunPython(install, migrations.RunPython.noop)]
