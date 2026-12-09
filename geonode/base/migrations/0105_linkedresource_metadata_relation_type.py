from django.db import migrations
from django.db.models import Exists, OuterRef

RELATED = "related"
METADATA_SCHEMA = "metadata_schema"


def _retype(links, old, new):
    twins = links.model.objects.filter(
        relation_type=new, source_id=OuterRef("source_id"), target_id=OuterRef("target_id")
    )
    links = links.filter(relation_type=old)
    links.filter(Exists(twins)).delete()
    links.update(relation_type=new)


def to_metadata_schema(apps, schema_editor):
    LinkedResource = apps.get_model("base", "LinkedResource")
    # the client still stores the viewer of a map as a related link
    links = LinkedResource.objects.exclude(source__resource_type="map", target__resource_type="mapviewer")
    _retype(links, RELATED, METADATA_SCHEMA)


def to_related(apps, schema_editor):
    LinkedResource = apps.get_model("base", "LinkedResource")
    _retype(LinkedResource.objects.all(), METADATA_SCHEMA, RELATED)


class Migration(migrations.Migration):

    dependencies = [
        ("base", "0104_spatialrepresentationtype_gn_description_labels"),
    ]

    operations = [
        migrations.RunPython(to_metadata_schema, to_related),
    ]
