"""A popup gets its own sign-up source the first time it is saved (site popups plan D17)."""

from django.db.models.signals import post_save
from django.dispatch import receiver

from apps.core.models import SitePopup

from .models import SignupSource


@receiver(post_save, sender=SitePopup, dispatch_uid='members.popup_signup_source')
def create_popup_signup_source(sender, instance, created, raw=False, **kwargs):
    if raw:  # loading fixtures: the source comes with the data
        return
    SignupSource.objects.get_or_create(
        popup=instance,
        defaults={'slug': f'popup-{instance.pk}', 'label': f'Popup: {instance.title}'[:100]},
    )
