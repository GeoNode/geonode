from django.db import migrations

# identifier -> (original fixture gn_description, new short label)
LABELS = {
    "vector": ("vector data is used to represent geographic data", "Vector"),
    "grid": ("grid data is used to represent geographic data", "Grid"),
    "textTable": ("textual or tabular data is used to represent geographic data", "Text table"),
    "tin": ("triangulated irregular network", "TIN / Triangulated irregular network"),
    "stereoModel": (
        "three-dimensional view formed by the intersecting homologous rays of an overlapping pair of images",
        "Stereo model",
    ),
    "video": ("scene from a video recording", "Video"),
}


def set_short_labels(apps, schema_editor):
    """
    Replaces gn_description with a short, human-readable label for each
    SpatialRepresentationType, but only for rows still holding the original
    fixture description, so any value already customized by a user is left alone.
    """
    SpatialRepresentationType = apps.get_model("base", "SpatialRepresentationType")
    for identifier, (original, label) in LABELS.items():
        SpatialRepresentationType.objects.filter(identifier=identifier, gn_description=original).update(
            gn_description=label
        )


def restore_original_descriptions(apps, schema_editor):
    SpatialRepresentationType = apps.get_model("base", "SpatialRepresentationType")
    for identifier, (original, label) in LABELS.items():
        SpatialRepresentationType.objects.filter(identifier=identifier, gn_description=label).update(
            gn_description=original
        )


class Migration(migrations.Migration):

    dependencies = [
        ("base", "0100_migrate_extrametadata_to_sparsefields"),
    ]

    operations = [
        migrations.RunPython(set_short_labels, restore_original_descriptions),
    ]
