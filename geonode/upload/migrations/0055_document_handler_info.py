from django.db import migrations

from geonode.documents.models import Document
from geonode.upload.handlers.document.handler import DocumentFileHandler


def document_migration(apps, _):
    # 0054 looked the handler up by an id it does not have, and migrated nothing
    NewResources = apps.get_model("upload", "ResourceHandlerInfo")
    handler = DocumentFileHandler()

    for old_resource in Document.objects.exclude(pk__in=NewResources.objects.values_list("resource_id", flat=True)):
        handler.create_resourcehandlerinfo(
            handler_module_path=str(handler),
            resource=old_resource,
            execution_id=None,
            kwargs={"is_legacy": True},
        )


class Migration(migrations.Migration):
    dependencies = [
        ("upload", "0054_document_migration"),
    ]

    operations = [
        migrations.RunPython(document_migration, migrations.RunPython.noop),
    ]
