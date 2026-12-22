import os

from django.core.exceptions import ValidationError
from django.core.validators import RegexValidator
from django.db import models
from django.db.models import Q
from django.utils import timezone
from django_ckeditor_5.fields import CKEditor5Field


class SiteUpload:
    """Always writes to site/<name>.<ext> — no random suffix."""

    def __init__(self, name):
        self.name = name

    def __call__(self, instance, filename):
        ext = os.path.splitext(filename)[1]
        return f'site/{self.name}{ext}'

    def deconstruct(self):
        return ('apps.core.models.SiteUpload', [self.name], {})


class SlugUpload:
    """Always writes to <folder>/<slug>.<ext> — one file per record, no suffix."""

    def __init__(self, folder):
        self.folder = folder

    def __call__(self, instance, filename):
        ext = os.path.splitext(filename)[1]
        return f'{self.folder}/{instance.slug}{ext}'

    def deconstruct(self):
        return ('apps.core.models.SlugUpload', [self.folder], {})


# =============================================================================
# BASE MODELS
# =============================================================================


class ScheduledQuerySet(models.QuerySet):
    def active(self):
        now = timezone.now()
        return self.filter(
            is_active=True,
        ).filter(
            Q(active_from__isnull=True) | Q(active_from__lte=now),
            Q(active_until__isnull=True) | Q(active_until__gte=now),
        )


class ScheduledManager(models.Manager):
    def get_queryset(self):
        return ScheduledQuerySet(self.model, using=self._db)

    def active(self):
        return self.get_queryset().active()


class TimeStampedModel(models.Model):
    """
    Abstract base providing created_at and updated_at timestamps.
    Inherit this for any model that needs audit trail fields but
    does not require scheduling or active/inactive control.
    """

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        abstract = True


class ScheduledModel(TimeStampedModel):
    """
    Abstract base extending TimeStampedModel with scheduling fields.

    is_active    — manual editorial override; master switch regardless of dates.
    active_from  — date/time this record becomes visible (null = immediately).
    active_until — date/time this record expires (null = never).

    is_currently_active — property combining all three checks.
    objects.active()    — queryset filtering at the DB level.

    Inherit this for any model that needs date-range scheduling:
        Menu, ContentBlock, and any future scheduled model.
    """

    is_active = models.BooleanField(
        default=True, help_text='Master switch. Uncheck to hide regardless of scheduled dates.'
    )
    active_from = models.DateTimeField(
        null=True, blank=True, help_text='Date and time this becomes visible. Leave blank for immediate.'
    )
    active_until = models.DateTimeField(
        null=True, blank=True, help_text='Date and time this expires. Leave blank for no expiry.'
    )

    objects = ScheduledManager()

    class Meta:
        abstract = True

    @property
    def is_currently_active(self):
        """
        True if the manual switch is on and now falls within the date range.
        is_active=False always wins regardless of dates.
        """
        if not self.is_active:
            return False
        now = timezone.now()
        if self.active_from and now < self.active_from:
            return False
        if self.active_until and now > self.active_until:
            return False
        return True


class RecurrenceMixin(models.Model):
    """
    Abstract mixin adding day-of-week recurrence to a scheduled model.
    days_of_week stores a list of integers matching Python's weekday():
        0=Monday, 1=Tuesday, ... 6=Sunday.
    An empty list means no restriction — active every day.

    Use alongside ScheduledModel:
        class Menu(RecurrenceMixin, ScheduledModel): ...
    """

    DAYS_OF_WEEK = [
        (0, 'Monday'),
        (1, 'Tuesday'),
        (2, 'Wednesday'),
        (3, 'Thursday'),
        (4, 'Friday'),
        (5, 'Saturday'),
        (6, 'Sunday'),
    ]

    days_of_week = models.JSONField(
        default=list,
        blank=True,
        help_text=(
            'Days this is active. Leave empty for every day. Uses Python weekday integers: 0=Monday … 6=Sunday.'
        ),
    )

    class Meta:
        abstract = True

    def is_active_today(self):
        """
        True if today's weekday is in days_of_week, or if no days are set.
        Call this alongside is_currently_active — they are separate checks.
        """
        if not self.days_of_week:
            return True
        return timezone.localdate().weekday() in self.days_of_week

    @property
    def is_available_today(self):
        """Template-friendly is_active_today(): no days ticked, or today is one of them."""
        return self.is_active_today()

    @property
    def available_days_display(self):
        """
        The ticked days as words, for "Available …" banners: 'Saturday',
        'Saturday and Sunday', a run 'Friday–Sunday' (wrapping the week end too,
        'Saturday–Monday'), otherwise 'Tue, Thu, Sat'. '' when no days are ticked.
        """
        return self._days_text(short=False)

    @property
    def available_days_short(self):
        """
        available_days_display in short day names, for small labels such as the
        hero card's corner pill: 'Sat', 'Sat & Sun', 'Mon–Fri', 'Tue, Thu, Sat'.
        """
        return self._days_text(short=True)

    def _days_text(self, short):
        names = dict(self.DAYS_OF_WEEK)
        days = sorted({d for d in self.days_of_week if d in names})
        if not days:
            return ''
        if len(days) == 7:
            return 'every day'

        def name(day):
            return names[day][:3] if short else names[day]

        if len(days) == 1:
            return name(days[0])
        if len(days) == 2:
            joiner = ' & ' if short else ' and '
            return f'{name(days[0])}{joiner}{name(days[1])}'
        # A single run of days, possibly over Sunday → Monday: exactly one day starts it.
        starts = [d for d in days if (d - 1) % 7 not in days]
        if len(starts) == 1:
            first = starts[0]
            last = next(d for d in days if (d + 1) % 7 not in days)
            return f'{name(first)}–{name(last)}'
        return ', '.join(names[d][:3] for d in days)

    def get_active_days_display(self):
        """Returns a human-readable list of active days, e.g. ['Monday', 'Tuesday']."""
        day_map = dict(self.DAYS_OF_WEEK)
        return [day_map[d] for d in self.days_of_week if d in day_map]


# =============================================================================
# SITE SETTINGS
# =============================================================================


class SiteSettings(models.Model):
    """
    Singleton (pk=1 always) — global site configuration.

    Editable copy (taglines, body text, hours, etc.) lives in apps/content
    and is managed via ContentSlot / ContentBlock. Use the content_tags
    template tag to render those blocks:

        {% load content_tags %}
        {% get_active_block 'hours_text' as block %}
        {{ block.body|safe }}

    Slots that correspond to removed fields:
        tagline             → 'site_tagline'
        description         → 'site_description'
        hours_text          → 'hours_text'
        short_about_text    → 'about_short'
        catering_text       → 'catering_body'
        maintenance_message → 'maintenance_message'
    """

    restaurant_name = models.CharField(max_length=200, default='Your Restaurant')

    phone_regex = RegexValidator(
        regex=r'^\+?1?\d{9,15}$',
        message="Phone number must be entered in the format: '+999999999'. Up to 15 digits allowed.",
    )
    phone = models.CharField(validators=[phone_regex], max_length=17, blank=True)
    email = models.EmailField(blank=True)
    notification_email = models.EmailField(
        blank=True,
        help_text='Internal address for staff alerts (new inquiries, etc.). Falls back to the contact email above if blank.',
    )

    address_line1 = models.CharField(max_length=200, blank=True)
    address_line2 = models.CharField(max_length=200, blank=True)
    city = models.CharField(max_length=100, blank=True)
    state = models.CharField(max_length=100, blank=True)
    zip_code = models.CharField(max_length=20, blank=True)
    country = models.CharField(max_length=100, blank=True, default='USA')

    # Shown under the opening hours wherever they appear (James 2026-12-07); one line per line typed.
    # Set on the staff Hours page with the hours themselves.
    hours_note = models.TextField(
        max_length=300,
        blank=True,
        default='Kitchen closes one hour before closing.\nWe may stay open later for special events.',
        help_text='Shown under the hours on the website. One line per line. Leave blank for none.',
    )

    facebook_url = models.URLField(blank=True)
    instagram_url = models.URLField(blank=True)
    twitter_url = models.URLField(blank=True)
    yelp_url = models.URLField(blank=True)
    google_review_url = models.URLField(blank=True, help_text="Google Maps 'Write a review' link")
    yelp_review_url = models.URLField(blank=True, help_text='Yelp reviews page link')
    opentable_review_url = models.URLField(blank=True, help_text='OpenTable reviews page link')
    rewardsnetwork_review_url = models.URLField(blank=True, help_text='Rewards Network reviews page link')
    map_embed_url = models.URLField(
        blank=True,
        help_text='Google Maps embed URL (src= from the iframe). When set, overrides the auto-generated map.',
    )

    reservations_url = models.URLField(
        blank=True, help_text='OpenTable or other reservations link. Used for the Reservations button on the homepage.'
    )

    # ── Online Delivery ───────────────────────────────────────────────────────
    doordash_url = models.URLField(blank=True, help_text='DoorDash store page URL.')
    grubhub_url = models.URLField(blank=True, help_text='Grubhub store page URL.')
    ubereats_url = models.URLField(blank=True, help_text='Uber Eats store page URL.')

    meta_description = models.TextField(blank=True, max_length=160)
    meta_keywords = models.CharField(max_length=255, blank=True)

    logo = models.ImageField(upload_to=SiteUpload('logo'), blank=True, null=True)
    favicon = models.ImageField(upload_to=SiteUpload('favicon'), blank=True, null=True)

    maintenance_mode = models.BooleanField(default=False)

    # ── Event / Game Day Overrides ────────────────────────────────────────────
    force_game_day_mode = models.BooleanField(
        default=False,
        help_text=(
            'Force limited menu mode on regardless of the event calendar. '
            'Useful for unexpected busy periods not on the schedule. '
            'Remember to uncheck this after the situation passes.'
        ),
    )
    force_full_menu = models.BooleanField(
        default=False,
        help_text=(
            'Force full menu on regardless of the event calendar or game day mode. '
            'Takes precedence over force_game_day_mode. '
            'Use this to override a calendar event that was cancelled or rescheduled.'
        ),
    )

    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = 'Site Settings'
        verbose_name_plural = 'Site Settings'

    def __str__(self):
        return f'Site Settings - {self.restaurant_name}'

    def save(self, *args, **kwargs):
        self.pk = 1
        super().save(*args, **kwargs)

    @classmethod
    def load(cls):
        obj, created = cls.objects.get_or_create(pk=1)
        return obj

    @property
    def map_directions_url(self):
        from urllib.parse import quote

        parts = [self.address_line1, self.address_line2, self.city, self.state, self.zip_code]
        address_str = ', '.join(p for p in parts if p)
        return f'https://maps.google.com/?q={quote(address_str)}' if address_str else ''


# ── Banner ────────────────────────────────────────────────────────────────────

BACKGROUND_COLOR_CHOICES = [
    ('bg-primary', 'Page Background (near-white)'),
    ('bg-secondary', 'Warm Cream'),
    ('bg-tertiary', 'Warm Linen'),
    ('bg-surface', 'Light Panel Surface'),
    ('bg-surface-raised', 'Raised Panel Surface'),
    ('white', 'White'),
    ('accent-red-light', 'Red Tint'),
]

TEXT_COLOR_CHOICES = [
    ('text-primary', 'Warm Near-Black'),
    ('text-secondary', 'Medium Brown'),
    ('text-tertiary', 'Dark Charcoal'),
    ('text-heading', 'Near-Black Heading'),
    ('text-accent', 'Gold Accent'),
    ('steeler-black', 'Black'),
    ('white', 'White'),
]


class OpeningHours(TimeStampedModel):
    """
    The restaurant's weekly hours, one row per weekday — the single source for
    the footer, the About page, the JSON-LD and the social page's "Open now".
    Read them through apps.core.hours.OpeningWeek, not directly.
    """

    class Weekday(models.IntegerChoices):
        MONDAY = 0, 'Monday'
        TUESDAY = 1, 'Tuesday'
        WEDNESDAY = 2, 'Wednesday'
        THURSDAY = 3, 'Thursday'
        FRIDAY = 4, 'Friday'
        SATURDAY = 5, 'Saturday'
        SUNDAY = 6, 'Sunday'

    weekday = models.PositiveSmallIntegerField(choices=Weekday.choices, unique=True)
    is_closed = models.BooleanField(default=False, help_text="Tick for a day the restaurant doesn't open.")
    opens = models.TimeField(null=True, blank=True)
    closes = models.TimeField(
        null=True,
        blank=True,
        help_text='A closing time at or before the opening time means after midnight (e.g. 12:00 AM).',
    )

    class Meta:
        ordering = ['weekday']
        verbose_name = 'Opening hours'
        verbose_name_plural = 'Opening hours'

    def __str__(self):
        return self.get_weekday_display()

    @property
    def overnight(self):
        """True when the closing time falls after midnight."""
        return not self.is_closed and self.closes is not None and self.closes <= self.opens

    def clean(self):
        from django.core.exceptions import ValidationError

        if self.is_closed:
            return
        errors = {}
        if self.opens is None:
            errors['opens'] = 'Enter an opening time, or tick Closed.'
        if self.closes is None:
            errors['closes'] = 'Enter a closing time, or tick Closed.'
        if not errors and self.opens == self.closes:
            errors['closes'] = 'Closing time must differ from the opening time.'
        if errors:
            raise ValidationError(errors)


class Banner(TimeStampedModel):
    slug = models.SlugField(
        max_length=100,
        unique=True,
        help_text="Referenced in the view, e.g. 'hero', 'grubhub'. Never change after deploy.",
    )
    label = models.CharField(max_length=200, help_text="Admin-only label, e.g. 'Home Hero Banner'")

    content_group = models.ForeignKey(
        'content.ContentGroup',
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name='banners',
        help_text='Content group supplying title, body, and button slots for this banner.',
    )

    bg_color = models.CharField(
        max_length=50,
        choices=BACKGROUND_COLOR_CHOICES,
        default='bg-primary',
    )
    text_color = models.CharField(
        max_length=50,
        choices=TEXT_COLOR_CHOICES,
        default='text-primary',
    )
    image_alt = models.CharField(max_length=255, blank=True)
    image_opacity = models.DecimalField(
        max_digits=3, decimal_places=2, default=0.40, help_text='0.00 = invisible, 1.00 = full opacity.'
    )
    image_only = models.BooleanField(
        default=False, help_text='When checked, all text and buttons are hidden — image background only.'
    )

    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ['slug']
        verbose_name = 'Banner'
        verbose_name_plural = 'Banners'

    def __str__(self):
        return self.label

    @property
    def has_title(self):
        """True when the banner's content group prints a title <h1>."""
        return bool(self.content_group and self.content_group.has_title)

    @property
    def random_image(self):
        """Returns a random active BannerImage using prefetched data when available."""
        import random

        active = [img for img in self.images.all() if img.is_active]
        return random.choice(active) if active else None


class BannerImage(TimeStampedModel):
    """
    Associates one or more MediaItem images with a Banner.
    When multiple images are active, Banner.random_image picks one per load
    — creating a lightweight rotating hero effect.
    """

    banner = models.ForeignKey(
        Banner,
        on_delete=models.CASCADE,
        related_name='images',
    )
    media_item = models.ForeignKey(
        'media.MediaItem',
        on_delete=models.PROTECT,
        related_name='banner_images',
        limit_choices_to={'owner_type': 'staff'},
    )
    is_active = models.BooleanField(
        default=True,
        help_text='Uncheck to temporarily hide this image without removing it.',
    )
    display_order = models.PositiveIntegerField(default=0)

    class Meta:
        ordering = ['display_order']
        unique_together = [('banner', 'media_item')]
        verbose_name = 'Banner Image'
        verbose_name_plural = 'Banner Images'

    def __str__(self):
        return f'{self.banner.label} — {self.media_item.name}'


# ── Panel Side ───────────────────────────────────────────────────────────────


class PanelSide(TimeStampedModel):
    """
    One side of a 50/50 split section. Two PanelSide records are paired
    in the view as left= and right= when including 50_50.html.

    component='content' → renders ContentGroup slots (title, body, button).
    component='image'   → renders a full-bleed MediaItem image.
    component='map'     → renders a Google Maps embed (URL from SiteSettings).

    Image panels can be reused across pages by referencing the same slug
    in multiple views — pair with a different content panel each time.
    """

    class Component(models.TextChoices):
        CONTENT = 'content', 'Content (uses ContentGroup)'
        MAP = 'map', 'Google Maps Embed'
        IMAGE = 'image', 'Full-bleed Image'

    slug = models.SlugField(
        max_length=100,
        unique=True,
        help_text="Referenced in the view, e.g. 'front-door-image', 'about-text'. Never change after deploy.",
    )
    label = models.CharField(max_length=200, help_text="Admin-only label, e.g. 'Front Door Image Panel'")

    component = models.CharField(
        max_length=20,
        choices=Component.choices,
        default=Component.CONTENT,
        help_text='What this panel side renders.',
    )

    content_group = models.ForeignKey(
        'content.ContentGroup',
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name='panel_sides',
        help_text='Content group for this panel side. Only used when component is Content.',
    )

    # ── Shared ────────────────────────────────────────────────────────────────
    bg_color = models.CharField(
        max_length=50,
        choices=BACKGROUND_COLOR_CHOICES,
        default='bg-primary',
        help_text='Background color. For image panels, shows while image loads.',
    )
    text_color = models.CharField(
        max_length=50,
        choices=TEXT_COLOR_CHOICES,
        default='text-primary',
    )

    # ── Image mode fields ─────────────────────────────────────────────────────
    image = models.ForeignKey(
        'media.MediaItem',
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name='panels',
        limit_choices_to={'owner_type': 'staff'},
        help_text='Select from the media library.',
    )
    image_alt = models.CharField(max_length=255, blank=True)
    image_fallback_url = models.CharField(
        max_length=500, blank=True, help_text="Static fallback path, e.g. '/static/img/front_door.webp'."
    )

    # ── Horizontal Align fields ─────────────────────────────────────────────────────
    PANEL_HALIGN_CHOICES = [
        ('flex-start', 'Left'),
        ('center', 'Center'),
        ('flex-end', 'Right'),
    ]

    HALIGN_TO_TEXT = {
        'flex-start': 'left',
        'center': 'center',
        'flex-end': 'right',
    }

    horizontal_align = models.CharField(
        max_length=12,
        choices=PANEL_HALIGN_CHOICES,
        default='flex-start',
        blank=True,
    )

    # ── Vertical Align fields ─────────────────────────────────────────────────────
    PANEL_ALIGN_CHOICES = [
        ('flex-start', 'Top'),
        ('center', 'Middle'),
        ('flex-end', 'Bottom'),
    ]

    vertical_align = models.CharField(
        max_length=12,
        choices=PANEL_ALIGN_CHOICES,
        default='center',
        blank=True,
    )

    is_active = models.BooleanField(default=True)

    @property
    def text_align(self):
        return self.HALIGN_TO_TEXT.get(self.horizontal_align, 'left')

    class Meta:
        ordering = ['slug']
        verbose_name = 'Panel Side'
        verbose_name_plural = 'Panel Sides'

    def __str__(self):
        return self.label


# =============================================================================
# EVENT INQUIRY
# =============================================================================


class EventInquiry(TimeStampedModel):
    CONTACT_CHOICES = [('email', 'Email'), ('phone', 'Phone')]
    EVENT_TYPE_CHOICES = [
        ('private_party', 'Private Party'),
        ('corporate', 'Corporate Event'),
        ('birthday', 'Birthday'),
        ('other', 'Other'),
    ]
    MENU_CHOICES = [
        ('full', 'Full Menu'),
        ('limited', 'Limited Menu'),
        ('not_sure', 'Not Sure / Flexible'),
    ]
    STATUS_CHOICES = [
        ('new', 'New'),
        ('contacted', 'Contacted'),
        ('closed', 'Closed'),
        ('spam', 'Spam'),
    ]

    name = models.CharField(max_length=200)
    email = models.EmailField()
    phone = models.CharField(max_length=30)
    preferred_contact = models.CharField(max_length=10, choices=CONTACT_CHOICES, default='email')
    event_type = models.CharField(max_length=20, choices=EVENT_TYPE_CHOICES, default='private_party')
    guest_count = models.PositiveIntegerField(null=True, blank=True)
    preferred_date = models.DateField(null=True, blank=True)
    menu_preference = models.CharField(max_length=10, choices=MENU_CHOICES, default='not_sure')
    message = models.TextField(blank=True)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='new')
    spam_reason = models.CharField(
        max_length=200,
        blank=True,
        help_text='Why the spam checks flagged this inquiry (see apps/core/spam.py).',
    )

    class Meta:
        verbose_name = 'Event Inquiry'
        verbose_name_plural = 'Event Inquiries'
        ordering = ['-created_at']

    def __str__(self):
        return f'{self.name} — {self.get_event_type_display()} ({self.preferred_date or "date TBD"})'


# =============================================================================
# COLOR SCHEME
# =============================================================================


class ColorScheme(TimeStampedModel):
    """
    A named, reusable color palette. Used by menus, popups, and any other
    site feature that needs a consistent seasonal or branded color set.
    """

    name = models.CharField(
        max_length=100, unique=True, help_text="Internal label, e.g. 'Black & Gold', 'Holiday Red'."
    )
    primary_color = models.CharField(max_length=30, blank=True, help_text='Main color (hex, e.g. #ffb612).')
    accent_color = models.CharField(max_length=30, blank=True, help_text='Secondary / highlight color (hex).')
    text_color = models.CharField(max_length=30, blank=True, help_text='Text color (hex).')
    bg_color = models.CharField(max_length=30, blank=True, help_text='Background color (hex).')
    is_default = models.BooleanField(
        default=False,
        help_text=(
            'Use this scheme when a menu has no scheme assigned. '
            'Saving a new default clears the flag on the previous one.'
        ),
    )

    class Meta:
        ordering = ['-is_default', 'name']
        verbose_name = 'Color Scheme'
        verbose_name_plural = 'Color Schemes'

    def __str__(self):
        return f'{self.name} (default)' if self.is_default else self.name

    def save(self, *args, **kwargs):
        if self.is_default:
            ColorScheme.objects.exclude(pk=self.pk).filter(is_default=True).update(is_default=False)
        super().save(*args, **kwargs)

    def as_dict(self):
        return {
            'primary': self.primary_color,
            'accent': self.accent_color,
            'text': self.text_color,
            'bg': self.bg_color,
        }


# =============================================================================
# SITE POPUP
# =============================================================================


class SitePopupQuerySet(models.QuerySet):
    def live(self, now=None):
        """Popups that may show right now: switched on and inside their dates, highest priority first."""
        now = now or timezone.now()
        return (
            self.filter(is_active=True)
            .filter(Q(starts_at__isnull=True) | Q(starts_at__lte=now))
            .filter(Q(ends_at__isnull=True) | Q(ends_at__gt=now))
            .order_by('-priority', '-created_at')
        )


class SitePopup(TimeStampedModel):
    title = models.CharField(max_length=100, help_text='Internal name — not shown to visitors')
    heading = models.CharField(max_length=200)
    # Rich text. Plain text saved before this was a CKEditor field is still valid HTML.
    body = CKEditor5Field(blank=True, config_name='popup')
    cta_label = models.CharField(max_length=100, blank=True, verbose_name='Button label')
    cta_url = models.URLField(blank=True, verbose_name='Button URL')
    image = models.ForeignKey(
        'media.MediaItem',
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name='popups',
        limit_choices_to={'owner_type': 'staff'},
    )
    bg_color = models.CharField(max_length=20, default='#1a1a1a', verbose_name='Background colour')
    text_color = models.CharField(max_length=20, default='#ffffff', verbose_name='Text colour')
    primary_color = models.CharField(max_length=20, default='#c9972a', verbose_name='Primary/heading colour')
    accent_color = models.CharField(max_length=20, default='#c9972a', verbose_name='Accent/button colour')
    show_delay = models.PositiveIntegerField(default=2, help_text='Seconds before the popup appears')
    is_active = models.BooleanField(default=False)
    # Scheduling (site popups plan D1): several popups can be active; the highest priority one the visitor
    # qualifies for is shown, and only within its dates.
    priority = models.IntegerField(default=0, help_text='Higher numbers win when more than one popup could show.')
    starts_at = models.DateTimeField(null=True, blank=True, help_text='Leave blank to start straight away.')
    ends_at = models.DateTimeField(null=True, blank=True, help_text='Leave blank to run until switched off.')
    # What the popup offers for joining the mailing list (plan D2, D3). The main button (cta_label + cta_url) works
    # independently of this.
    SUBSCRIBE_NONE, SUBSCRIBE_BUTTON, SUBSCRIBE_FORM = 'none', 'button', 'form'
    SUBSCRIBE_MODE_CHOICES = [
        (SUBSCRIBE_NONE, 'Nothing'),
        (SUBSCRIBE_BUTTON, 'A "Join our list" button that opens the subscribe page'),
        (SUBSCRIBE_FORM, 'The signup form inside the popup'),
    ]
    subscribe_mode = models.CharField(max_length=10, choices=SUBSCRIBE_MODE_CHOICES, default=SUBSCRIBE_NONE)
    hide_from_subscribers = models.BooleanField(
        default=False,
        help_text='Never open this popup for people who already subscribed. When off, they still see it, '
        'without its subscribe button or form.',
    )
    # When, where and how it appears (plan D4, D5, D9, D10).
    dismiss_days = models.PositiveIntegerField(
        default=14, help_text='After a visitor closes it, days before it can show to them again.'
    )
    SHOW_ALL_BUT_MENU, SHOW_HOME, SHOW_ALL = 'all_but_menu', 'home', 'all'
    SHOW_ON_CHOICES = [
        (SHOW_ALL_BUT_MENU, 'Every page except the menu pages'),
        (SHOW_HOME, 'Home page only'),
        (SHOW_ALL, 'Every page, including the menu pages'),
    ]
    show_on = models.CharField(max_length=12, choices=SHOW_ON_CHOICES, default=SHOW_ALL_BUT_MENU)
    TRIGGER_DELAY, TRIGGER_SCROLL = 'delay', 'scroll'
    TRIGGER_CHOICES = [(TRIGGER_DELAY, 'After a delay'), (TRIGGER_SCROLL, 'After scrolling part of the page')]
    trigger = models.CharField(max_length=10, choices=TRIGGER_CHOICES, default=TRIGGER_DELAY)
    scroll_percent = models.PositiveSmallIntegerField(
        default=50, help_text='For the scroll trigger: how far down the page, from 10 to 90 percent.'
    )
    STYLE_MODAL, STYLE_SLIDE_IN = 'modal', 'slide_in'
    STYLE_CHOICES = [
        (STYLE_MODAL, 'Centred, with the page dimmed behind it'),
        (STYLE_SLIDE_IN, 'Slide-in card in the corner'),
    ]
    style = models.CharField(max_length=10, choices=STYLE_CHOICES, default=STYLE_MODAL)

    objects = SitePopupQuerySet.as_manager()

    class Meta:
        ordering = ['-created_at']
        verbose_name = 'Site Popup'
        verbose_name_plural = 'Site Popups'

    def __str__(self):
        return self.title

    @property
    def has_button(self):
        """The main button needs both a label and a link."""
        return bool(self.cta_label and self.cta_url)

    STATUS_LIVE, STATUS_SCHEDULED, STATUS_EXPIRED, STATUS_OFF = 'live', 'scheduled', 'expired', 'off'
    STATUS_LABELS = {STATUS_LIVE: 'Live', STATUS_SCHEDULED: 'Scheduled', STATUS_EXPIRED: 'Expired', STATUS_OFF: 'Off'}

    def status(self, now=None):
        """Live (on and inside its dates), Scheduled (on, starts later), Expired (on, ended) or Off (plan D22)."""
        now = now or timezone.now()
        if not self.is_active:
            return self.STATUS_OFF
        if self.starts_at and self.starts_at > now:
            return self.STATUS_SCHEDULED
        if self.ends_at and self.ends_at <= now:
            return self.STATUS_EXPIRED
        return self.STATUS_LIVE

    @property
    def status_label(self):
        return self.STATUS_LABELS[self.status()]

    def clean(self):
        errors = {}
        if self.starts_at and self.ends_at and self.ends_at <= self.starts_at:
            errors['ends_at'] = 'The end must be after the start.'
        if not 10 <= self.scroll_percent <= 90:
            errors['scroll_percent'] = 'Choose a number from 10 to 90.'
        if errors:
            raise ValidationError(errors)

    def activate(self):
        # Several popups can be on at once (plan D1); priority and dates decide which one shows.
        self.is_active = True
        self.save(update_fields=['is_active'])

    def deactivate(self):
        self.is_active = False
        self.save(update_fields=['is_active'])

    @classmethod
    def get_active(cls):
        """The popup that shows now: the highest-priority live one. Until phase 3 the site shows only this one."""
        return cls.objects.live().first()


# =============================================================================
# REVIEWS
# =============================================================================


class Review(TimeStampedModel):
    SOURCE_CHOICES = [
        ('manual', 'Manual'),
        ('google', 'Google'),
        ('yelp', 'Yelp'),
        ('opentable', 'OpenTable'),
        ('rewardsnetwork', 'Rewards Network'),
    ]

    source_id = models.CharField(
        max_length=200,
        blank=True,
        db_index=True,
        help_text="Platform's own review ID — used to skip duplicates on re-import.",
    )
    reviewer_name = models.CharField(max_length=100)
    reviewer_location = models.CharField(max_length=100, blank=True)
    rating = models.PositiveSmallIntegerField(
        default=5,
        choices=[(i, str(i)) for i in range(1, 6)],
    )
    body = models.TextField()
    source = models.CharField(max_length=20, choices=SOURCE_CHOICES, default='google')
    is_featured = models.BooleanField(
        default=False, help_text='Show on the homepage sampling (up to 3 featured reviews displayed).'
    )
    is_active = models.BooleanField(default=True)
    display_order = models.PositiveIntegerField(default=0)

    class Meta:
        ordering = ['display_order', '-created_at']
        verbose_name = 'Review'
        verbose_name_plural = 'Reviews'

    def __str__(self):
        return f'{self.reviewer_name} ({self.get_source_display()}, {self.rating}★)'

    @property
    def star_range(self):
        return range(self.rating)

    @property
    def empty_star_range(self):
        return range(5 - self.rating)
