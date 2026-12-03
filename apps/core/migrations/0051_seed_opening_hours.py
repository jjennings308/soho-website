"""
Fill OpeningHours with the current hours (as typed in the footer, About page
and JSON-LD until now) and switch the About page's hours slot to the Hours
type, so it shows the table instead of typed text.
"""
import datetime

from django.db import migrations

ELEVEN_AM = datetime.time(11, 0)
HOURS = {
    0: datetime.time(23, 0),   # Monday
    1: datetime.time(23, 0),
    2: datetime.time(23, 0),
    3: datetime.time(23, 0),   # Thursday
    4: datetime.time(0, 0),    # Friday — until midnight
    5: datetime.time(0, 0),    # Saturday — until midnight
    6: datetime.time(23, 0),   # Sunday
}


def seed(apps, schema_editor):
    OpeningHours = apps.get_model('core', 'OpeningHours')
    for weekday, closes in HOURS.items():
        OpeningHours.objects.get_or_create(
            weekday=weekday, defaults={'opens': ELEVEN_AM, 'closes': closes},
        )
    ContentSlot = apps.get_model('content', 'ContentSlot')
    ContentSlot.objects.filter(slug='about_page_hours', component_type='body').update(component_type='hours')


def unseed(apps, schema_editor):
    ContentSlot = apps.get_model('content', 'ContentSlot')
    ContentSlot.objects.filter(slug='about_page_hours', component_type='hours').update(component_type='body')
    apps.get_model('core', 'OpeningHours').objects.all().delete()


class Migration(migrations.Migration):

    dependencies = [
        ('core', '0050_openinghours'),
        ('content', '0005_alter_contentslot_component_type'),
    ]

    operations = [
        migrations.RunPython(seed, unseed),
    ]
