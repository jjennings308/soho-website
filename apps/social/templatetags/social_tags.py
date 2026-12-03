from django import template

from apps.social.models import SocialChannel

register = template.Library()


@register.simple_tag
def get_social_channels():
    """{% get_social_channels as channels %} — active channels in order."""
    return SocialChannel.objects.active()
