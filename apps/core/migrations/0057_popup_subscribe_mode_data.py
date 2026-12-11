from django.db import migrations


def form_flag_to_mode(apps, schema_editor):
    """
    show_subscribe_form (the signup form instead of the button) becomes subscribe_mode='form' and, as before, hides
    from people who already subscribed. Every other popup keeps the defaults added with the new fields
    (subscribe_mode 'none', priority 0, no dates, 14 days, modal, delay, all pages but the menu). is_active is
    untouched (site popups plan D25).
    """
    SitePopup = apps.get_model('core', 'SitePopup')
    SitePopup.objects.filter(show_subscribe_form=True).update(subscribe_mode='form', hide_from_subscribers=True)


def mode_to_form_flag(apps, schema_editor):
    SitePopup = apps.get_model('core', 'SitePopup')
    SitePopup.objects.filter(subscribe_mode='form').update(show_subscribe_form=True)


class Migration(migrations.Migration):
    dependencies = [('core', '0056_popup_body_rich_text')]

    operations = [migrations.RunPython(form_flag_to_mode, mode_to_form_flag)]
