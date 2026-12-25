from django.db import migrations

# the single OpenAI key is gone: every AI feature uses the models connected in God Mode
KEYS = ["LLM_API_KEY", "LLM_PROVIDER", "LLM_MODEL", "GPT_ENGINE"]


def remove(apps, schema_editor):
    apps.get_model("license", "InstanceConfiguration").objects.filter(key__in=KEYS).delete()


class Migration(migrations.Migration):
    dependencies = [("license", "0006_instance_is_current_version_deprecated")]

    operations = [migrations.RunPython(remove, migrations.RunPython.noop)]
