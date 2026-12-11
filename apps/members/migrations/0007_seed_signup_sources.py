from django.db import migrations

# subscribe-page is the default for /subscribe/ when ?src= is missing or unknown; footer is the footer form.
STARTER_SOURCES = [
    ('subscribe-page', 'Subscribe page'),
    ('footer', 'Website footer'),
]


def seed(apps, schema_editor):
    SignupSource = apps.get_model('members', 'SignupSource')
    for slug, label in STARTER_SOURCES:
        SignupSource.objects.get_or_create(slug=slug, defaults={'label': label})


def unseed(apps, schema_editor):
    # Only remove the starter sources if nothing refers to them.
    SignupSource = apps.get_model('members', 'SignupSource')
    SignupSource.objects.filter(slug__in=[slug for slug, _ in STARTER_SOURCES], members__isnull=True).delete()


class Migration(migrations.Migration):
    dependencies = [('members', '0006_member_source')]

    operations = [migrations.RunPython(seed, unseed)]
