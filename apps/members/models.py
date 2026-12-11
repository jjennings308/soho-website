import uuid

from django.contrib.auth import get_user_model
from django.db import models
from django.utils.text import slugify
from django_ckeditor_5.fields import CKEditor5Field

from apps.core.models import TimeStampedModel

User = get_user_model()


class Interest(TimeStampedModel):
    """
    A topic people can ask to hear about (Events, Weekly features, ...). Staff edit the list; hiding an interest
    (is_active off) keeps what members already ticked. Newsletters can be sent to one or more interests; see
    apps.members.newsletter.audience.
    """

    name = models.CharField(max_length=60, unique=True, help_text='Shown next to the tick box, e.g. "Events".')
    slug = models.SlugField(
        max_length=80,
        unique=True,
        blank=True,
        help_text='Generated from the name the first time it is saved; never changes if you rename it.',
    )
    description = models.CharField(
        max_length=160,
        blank=True,
        help_text='Optional one line under the tick box, e.g. "Live music, trivia and private parties".',
    )
    display_order = models.PositiveIntegerField(default=0, help_text='Lower numbers show first.')
    is_active = models.BooleanField(
        default=True,
        help_text='Untick to stop offering this interest. People who already ticked it keep it.',
    )

    class Meta:
        db_table = 'members_interest'
        ordering = ['display_order', 'name']

    def __str__(self):
        return self.name

    def save(self, *args, **kwargs):
        # Generated from the name only when empty (-2, -3 on a clash) and never changed on rename.
        if not self.slug:
            base = slugify(self.name) or 'interest'
            slug = base
            n = 2
            while Interest.objects.filter(slug=slug).exclude(pk=self.pk).exists():
                slug = f'{base}-{n}'
                n += 1
            self.slug = slug
        super().save(*args, **kwargs)


class SignupSource(TimeStampedModel):
    """
    Where a mailing-list sign-up came from: the subscribe page, the footer, one popup, a table QR code. A member's
    `source` is set once, when they first sign up, and never changed (site popups plan D7, D15).

    A popup's source points at the popup from this side, so members stays above core in the layers (plan D17,
    James 2026-12-11). The `members` signal handler creates it the first time a popup is saved.
    """

    slug = models.SlugField(
        max_length=80,
        unique=True,
        help_text='Used in links and QR codes (/subscribe/?src=<slug>). Set when created; never changes.',
    )
    label = models.CharField(max_length=100, help_text='Staff-only name, e.g. "Table QR codes".')
    is_active = models.BooleanField(
        default=True,
        help_text='Untick to stop offering this source. Links that use it fall back to the default subscribe page.',
    )
    page_heading = models.CharField(
        max_length=200, blank=True, help_text='Optional heading on the subscribe page for this source.'
    )
    page_intro = models.TextField(blank=True, help_text='Optional intro text on the subscribe page for this source.')
    popup = models.OneToOneField(
        'core.SitePopup',
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name='signup_source',
        help_text="Set for a popup's own source. Deleting the popup keeps the source and its sign-ups.",
    )

    class Meta:
        db_table = 'members_signupsource'
        ordering = ['label']

    def __str__(self):
        return self.label


class SoHoMember(TimeStampedModel):
    email = models.EmailField(unique=True)
    first_name = models.CharField(max_length=100)
    last_name = models.CharField(max_length=100, blank=True)
    is_email_subscribed = models.BooleanField(default=True)
    is_active = models.BooleanField(default=False)
    confirmation_token = models.UUIDField(default=uuid.uuid4, unique=True)
    unsubscribe_token = models.UUIDField(default=uuid.uuid4, unique=True)
    confirmed_at = models.DateTimeField(null=True, blank=True)
    source = models.ForeignKey(
        SignupSource,
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name='members',
        help_text='Where they first signed up. Set once when the member is created; never overwritten.',
    )
    interests = models.ManyToManyField(
        Interest,
        blank=True,
        related_name='members',
        help_text='What they asked to hear about. Ticking nothing means they get every newsletter.',
    )

    class Meta:
        verbose_name = 'SoHo Member'
        verbose_name_plural = 'SoHo Members'
        ordering = ['-created_at']

    def __str__(self):
        return f'{self.first_name} <{self.email}>'


class Newsletter(TimeStampedModel):
    subject = models.CharField(max_length=200)
    body = CKEditor5Field()
    sent_at = models.DateTimeField(null=True, blank=True)
    recipient_count = models.PositiveIntegerField(default=0)
    interests = models.ManyToManyField(
        Interest,
        blank=True,
        related_name='newsletters',
        help_text=(
            'Who gets it. Leave empty to send to everyone. Otherwise: people who ticked any of these, '
            "plus people who haven't chosen any interests yet."
        ),
    )
    sent_by = models.ForeignKey(
        User,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name='newsletters_sent',
    )

    class Meta:
        verbose_name = 'Newsletter'
        verbose_name_plural = 'Newsletters'
        ordering = ['-created_at']

    def __str__(self):
        status = f'Sent {self.sent_at:%Y-%m-%d}' if self.sent_at else 'Draft'
        return f'{self.subject} ({status})'

    @property
    def is_draft(self):
        return self.sent_at is None
