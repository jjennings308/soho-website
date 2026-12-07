from django.core.exceptions import ValidationError
from django.db import models

from apps.core.models import TimeStampedModel


class ActiveQuerySet(models.QuerySet):
    def active(self):
        return self.filter(is_active=True)


class SocialChannel(TimeStampedModel):
    """
    One social presence (Instagram, Facebook …). The single source of truth for
    every place a social link appears.
    """

    class Platform(models.TextChoices):
        INSTAGRAM = 'instagram', 'Instagram'
        FACEBOOK = 'facebook', 'Facebook'
        TIKTOK = 'tiktok', 'TikTok'
        GOOGLE = 'google', 'Google'
        YELP = 'yelp', 'Yelp'
        X = 'x', 'X (Twitter)'
        OTHER = 'other', 'Other'

    platform = models.CharField(max_length=20, choices=Platform.choices)
    label = models.CharField(max_length=60, help_text='Display name, e.g. "Instagram".')
    handle = models.CharField(max_length=100, blank=True, help_text='e.g. @sohopittsburgh')
    url = models.URLField(max_length=500)
    blurb = models.CharField(max_length=200, blank=True, help_text="What you'll find here — one line.")
    cta_label = models.CharField(max_length=40, blank=True, help_text='Button text, e.g. "Follow on Instagram".')
    order = models.PositiveIntegerField(default=0)
    is_active = models.BooleanField(default=True)
    show_in_footer = models.BooleanField(default=True)

    objects = ActiveQuerySet.as_manager()

    class Meta:
        ordering = ['order', 'label']
        verbose_name = 'Social channel'

    def __str__(self):
        return self.label


def validate_link(value):
    """A site path (/menu/), an absolute http(s) URL, or # as a placeholder."""
    if value == '#' or value.startswith('/') or value.startswith(('http://', 'https://')):
        return
    raise ValidationError('Enter a site path starting with / (e.g. /menu/) or a full http(s):// address.')


class QuickLink(TimeStampedModel):
    """A button on the link-in-bio hub."""

    label = models.CharField(max_length=60, help_text='e.g. "Tonight\'s Specials"')
    url = models.CharField(
        max_length=500,
        validators=[validate_link],
        help_text='A site path (/menu/) or a full https:// address. # marks a link with no page yet.',
    )
    note = models.CharField(max_length=40, blank=True, help_text='Small hint on the right, e.g. "Updated daily".')
    is_primary = models.BooleanField(
        default=False,
        help_text='The filled accent button (e.g. Reserve). Only one link can be primary.',
    )
    order = models.PositiveIntegerField(default=0)
    is_active = models.BooleanField(default=True)

    objects = ActiveQuerySet.as_manager()

    class Meta:
        ordering = ['order', 'label']
        verbose_name = 'Quick link'

    def __str__(self):
        return self.label

    def clean(self):
        if self.is_primary and QuickLink.objects.filter(is_primary=True).exclude(pk=self.pk).exists():
            raise ValidationError({'is_primary': 'Another quick link is already primary. Untick it there first.'})


SHOW_COUNT = 6  # posts the social pages show (James 2026-12-07)
POST_PLATFORMS = ('instagram', 'facebook', 'tiktok', 'x')


class SocialPost(TimeStampedModel):
    """
    A link to one post on Instagram, Facebook, TikTok or X, pasted in by staff (docs/plans/social-posts.md). Added at
    the bottom of the list; the social pages show the newest SHOW_COUNT active ones, newest first.
    """

    class Kind(models.TextChoices):
        POST = 'post', 'Post'
        VIDEO = 'video', 'Video'

    url = models.URLField(max_length=500, unique=True, help_text='The post\'s link, cleaned when added.')
    platform = models.CharField(
        max_length=20, choices=[c for c in SocialChannel.Platform.choices if c[0] in POST_PLATFORMS]
    )
    post_id = models.CharField(max_length=100, help_text='The id the embed needs, taken from the link.')
    kind = models.CharField(max_length=10, choices=Kind.choices, default=Kind.POST)
    is_active = models.BooleanField(default=True, help_text='Untick to hide the post without removing it.')

    objects = ActiveQuerySet.as_manager()

    class Meta:
        db_table = 'social_socialpost'
        ordering = ['created_at', 'id']
        verbose_name = 'Social post'

    def __str__(self):
        return self.url

    @classmethod
    def shown(cls, limit=SHOW_COUNT):
        """The posts the social pages show: the newest active ones, newest first."""
        return list(cls.objects.active().order_by('-created_at', '-id')[:limit])
