from django.db import migrations


def create_sources(apps, schema_editor):
    """Every popup that exists now gets its own sign-up source (the signal only covers popups saved from now on)."""
    SitePopup = apps.get_model('core', 'SitePopup')
    SignupSource = apps.get_model('members', 'SignupSource')
    for popup in SitePopup.objects.all():
        SignupSource.objects.get_or_create(
            popup=popup,
            defaults={'slug': f'popup-{popup.pk}', 'label': f'Popup: {popup.title}'[:100]},
        )


def remove_unused_sources(apps, schema_editor):
    SignupSource = apps.get_model('members', 'SignupSource')
    SignupSource.objects.filter(popup__isnull=False, members__isnull=True).delete()


class Migration(migrations.Migration):
    dependencies = [
        ('members', '0007_seed_signup_sources'),
        ('core', '0056_popup_body_rich_text'),
    ]

    operations = [migrations.RunPython(create_sources, remove_unused_sources)]
