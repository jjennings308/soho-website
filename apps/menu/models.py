import os
from decimal import Decimal

from django.core.validators import MinValueValidator
from django.db import models
from django.db.models import F, Q
from django.utils import timezone
from django.utils.text import slugify
from django_ckeditor_5.fields import CKEditor5Field

from apps.core.models import ColorScheme, RecurrenceMixin, ScheduledModel, TimeStampedModel


def format_upcharge(value):
    """'+7' / '+7.5' via the currency filter; '' when value is None or 0.
    The one formatter for add-on and option-choice upcharges."""
    from apps.menu.templatetags.menu_filters import currency

    if value is None:
        return ''
    amount = currency(value)
    return f'+{amount}' if amount else ''


class MenuItemUpload:
    """
    Legacy upload callable — kept here only so old migrations can import it.
    The image field on MenuItem has been replaced by the MenuItemImage through model.
    Do not use this class in new code.
    """

    def __call__(self, instance, filename):
        ext = os.path.splitext(filename)[1]
        return f'menu_items/{instance.slug}{ext}'

    def deconstruct(self):
        return ('apps.menu.models.MenuItemUpload', [], {})


# =============================================================================
# MENU CATEGORY
# =============================================================================


class MenuCategory(TimeStampedModel):
    """
    A named grouping of menu items — e.g. Starters, Burgers, Desserts,
    Signature Cocktails, Beer, Sweet Street, Happy Hour Food.

    category_type determines whether this category belongs on the Food menu
    or the Drinks menu. The Menu itself declares which categories it uses
    via MenuCategoryAssignment.

    Categories are shared infrastructure — the same category can appear on
    multiple Menus. A Menu selects the categories it wants to show; it does
    not own them.
    """

    CATEGORY_TYPE_CHOICES = [
        ('food', 'Food'),
        ('drinks', 'Drinks'),
    ]

    name = models.CharField(max_length=100)
    display_name = models.CharField(
        max_length=100,
        blank=True,
        help_text=(
            'Public-facing name shown on the menu page. '
            'Leave blank to hide the category header entirely. '
            "Use for time-sensitive labels e.g. 'Week of May 25'."
        ),
    )
    slug = models.SlugField(max_length=100, unique=True)
    category_type = models.CharField(
        max_length=10,
        choices=CATEGORY_TYPE_CHOICES,
        default='food',
        help_text=('Food or Drinks — used to determine which menu this category belongs to (food or drinks).'),
    )
    description = models.TextField(blank=True)
    background_image = models.ForeignKey(
        'media.MediaItem',
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name='menu_category_backgrounds',
        limit_choices_to={'owner_type': 'staff'},
        help_text=(
            'Optional background image for this category section on the menu page. '
            'When set, the image fills the section with a dark overlay for text '
            'legibility. Leave blank for the standard alternating background.'
        ),
    )
    subtitle = models.CharField(
        max_length=150,
        blank=True,
        help_text=(
            'Short tagline shown in small caps by the category heading, '
            "e.g. 'Includes your choice of side'. Hidden when the heading is hidden."
        ),
    )
    order = models.PositiveIntegerField(
        default=0,
        help_text='Default display order within this category type. '
        'Per-menu ordering is set on MenuCategoryAssignment.',
    )
    is_active = models.BooleanField(
        default=True, help_text='Inactive categories are hidden everywhere regardless of menu assignment.'
    )
    show_disclaimer = models.BooleanField(
        default=False, help_text='Show the menu footer disclaimer at the bottom of this category section.'
    )

    class Meta:
        ordering = ['category_type', 'order', 'name']
        verbose_name = 'Menu Category'
        verbose_name_plural = 'Menu Categories'

    def __str__(self):
        return f'{self.get_category_type_display()} › {self.name}'


# =============================================================================
# MENU SUB-CATEGORY
# =============================================================================


class MenuSubCategory(TimeStampedModel):
    """
    Optional sub-grouping within a category.
    Example: Category=Beer → SubCategories: On Tap, IPA & Craft, Bottles & Cans.
    Not every category uses sub-categories.
    """

    category = models.ForeignKey(
        MenuCategory,
        on_delete=models.CASCADE,
        related_name='subcategories',
        help_text='The category this sub-category belongs to.',
    )
    name = models.CharField(max_length=100)
    display_name = models.CharField(
        max_length=100,
        blank=True,
        help_text=(
            'Public-facing name shown on the menu page. '
            'Leave blank to hide the category header entirely. '
            "Use for time-sensitive labels e.g. 'Week of May 25'."
        ),
    )
    slug = models.SlugField(max_length=100, unique=True)
    description = models.TextField(blank=True)
    order = models.PositiveIntegerField(default=0, help_text='Order within the parent category (lower numbers first).')
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ['category__order', 'order', 'name']
        verbose_name = 'Menu Sub-Category'
        verbose_name_plural = 'Menu Sub-Categories'

    def __str__(self):
        return f'{self.category.name} › {self.name}'


# =============================================================================
# MENU ITEM  (item library — no inherent menu home)
# =============================================================================


def available_now_q(prefix='', check_days=True):
    """
    Q for "this item is available right now", the database form of
    MenuItem.is_available_now: the Available switch, its days and its time band,
    in local (Eastern) time. A band whose start is after its end runs overnight.

    prefix is the path to the item, e.g. 'menu_item__' on a placement queryset.

    Public pages pass check_days=False: an item on one of its off days still
    shows, with a "Not available today" banner (MenuItem.is_available_today).
    """
    now = timezone.localtime()
    time, day = now.time(), now.weekday()
    start, end = f'{prefix}available_from', f'{prefix}available_until'
    same_day = (Q(**{f'{start}__isnull': True}) | Q(**{f'{start}__lte': time})) & (
        Q(**{f'{end}__isnull': True}) | Q(**{f'{end}__gte': time})
    )
    overnight = Q(**{f'{start}__gt': F(end)}) & (Q(**{f'{start}__lte': time}) | Q(**{f'{end}__gte': time}))
    shown = Q(**{f'{prefix}is_available': True}) & (same_day | overnight)
    if not check_days:
        return shown
    any_day = Q(**{f'{prefix}days_of_week': []}) | Q(**{f'{prefix}days_of_week__contains': day})
    return shown & any_day


class MenuItem(TimeStampedModel, RecurrenceMixin):
    """
    A single item in the item library. Not bound to any specific menu.

    Items are placed onto menus via MenuItemCategoryAssignment, which records
    which category the item appears in, its display order within that category,
    an optional price override, and game-day availability for that placement.

    The same item can appear in multiple categories across multiple menus —
    e.g. Potstickers in Starters (order=3) and Happy Hour Food (order=1) at
    a different price.
    """

    # The dietary ticks, in card order: (field, card code, label) — James 2026-12-07. They replaced the one-value
    # Dietary type dropdown. The card shows the codes with a legend; the pop-up shows the labels. Contains Shellfish
    # is an allergen: the pop-up shows it in its allergen section rather than with the dietary labels.
    DIETARY_TAGS = [
        ('is_vegetarian', 'VE', 'Vegetarian'),
        ('is_vegan', 'VG', 'Vegan Friendly'),
        ('is_gluten_free', 'GF', 'Gluten Friendly'),
        ('is_dairy_free', 'DS', 'Dairy Sensitive'),
        ('is_nut_free', 'NS', 'Nut Sensitive'),
        ('contains_shellfish', 'CS', 'Contains Shellfish'),
    ]

    SPICE_LEVELS = [
        (0, 'Not Spicy'),
        (1, 'Mild'),
        (2, 'Medium'),
        (3, 'Hot'),
        (4, 'Extra Hot'),
    ]

    PRICE_DISPLAY_CHOICES = [
        ('price', 'Show Price'),
        ('market', 'Market Price (MP)'),
        ('hidden', 'Hide Price'),
    ]

    # ── Identity ──────────────────────────────────────────────────────────────
    name = models.CharField(max_length=200)
    slug = models.SlugField(max_length=200, unique=True)
    description = CKEditor5Field(blank=True, help_text='Detailed description shown in the item modal.')
    short_description = models.CharField(max_length=300, blank=True, help_text='Brief description for menu listings.')

    # ── Pricing ───────────────────────────────────────────────────────────────
    price_display = models.CharField(
        max_length=10,
        choices=PRICE_DISPLAY_CHOICES,
        default='price',
        help_text=(
            "'Show Price' displays the price field. "
            "'Market Price' shows 'MP'. "
            "'Hide Price' shows nothing — useful for drinks with no listed price."
        ),
    )
    price = models.DecimalField(
        max_digits=8,
        decimal_places=2,
        blank=True,
        null=True,
        validators=[MinValueValidator(Decimal('0.00'))],
        help_text='Base price. Leave blank for Market Price or Hidden.',
    )
    sale_price = models.DecimalField(
        max_digits=8,
        decimal_places=2,
        blank=True,
        null=True,
        validators=[MinValueValidator(Decimal('0.01'))],
        help_text='Optional sale price. Shown instead of base price when set.',
    )
    has_variations = models.BooleanField(
        default=False, help_text='Check if this item has multiple size/quantity options.'
    )
    has_addons = models.BooleanField(default=False, help_text='Check if this item has add-on options.')
    addons_heading = models.CharField(
        max_length=60,
        blank=True,
        help_text="Heading above the add-ons in the item pop-up, e.g. This week's soups. Blank shows Add-ons.",
    )

    # ── Dietary & Allergens ───────────────────────────────────────────────────
    is_vegetarian = models.BooleanField(default=False)
    is_gluten_free = models.BooleanField(default=False)
    is_vegan = models.BooleanField(default=False)
    is_dairy_free = models.BooleanField(default=False)
    is_nut_free = models.BooleanField(default=False)
    contains_shellfish = models.BooleanField(default=False)
    # Served raw or undercooked (James 2026-12-07): * after the name on menu cards; the pop-up ends with the
    # consumer advisory (content slot menu_footer, edited on the staff Settings page).
    is_raw = models.BooleanField(
        default=False, help_text='Raw or undercooked. Adds * to the name and the raw food disclaimer to the pop-up.'
    )
    allergen_info = models.TextField(blank=True, help_text='Additional allergen warnings.')

    # ── Details ───────────────────────────────────────────────────────────────
    spice_level = models.IntegerField(choices=SPICE_LEVELS, default=0)
    calories = models.PositiveIntegerField(blank=True, null=True)
    preparation_time = models.PositiveIntegerField(blank=True, null=True)

    # ── Feature flags ─────────────────────────────────────────────────────────
    is_featured = models.BooleanField(
        default=False,
        help_text=('Spotlight this item on the home page and menu featured sections. Independent of any promotion.'),
    )
    is_chef_special = models.BooleanField(default=False)
    is_new = models.BooleanField(default=False)
    is_seasonal = models.BooleanField(default=False)

    # ── Availability ──────────────────────────────────────────────────────────
    is_available = models.BooleanField(
        default=True, help_text='Global availability switch. Overrides all menu placements.'
    )
    available_from = models.TimeField(
        blank=True,
        null=True,
        help_text='Time of day this item becomes available (e.g. 11:00 for 11am). Leave blank for no restriction.',
    )
    available_until = models.TimeField(
        blank=True,
        null=True,
        help_text='Time of day this item stops being available (e.g. 16:00 for 4pm). Leave blank for no restriction.',
    )

    class Meta:
        ordering = ['name']
        verbose_name = 'Menu Item'
        verbose_name_plural = 'Menu Items'
        indexes = [
            models.Index(fields=['is_featured', 'is_available']),
        ]

    def __str__(self):
        return self.name

    # ── Properties ────────────────────────────────────────────────────────────

    def sync_option_flags(self):
        """Set has_variations / has_addons from whether the item has any sizes / add-ons.
        Called by the staff item page and the CSV variations / addons imports."""
        has_variations, has_addons = self.variations.exists(), self.addons.exists()
        if (has_variations, has_addons) != (self.has_variations, self.has_addons):
            self.has_variations, self.has_addons = has_variations, has_addons
            self.save(update_fields=['has_variations', 'has_addons', 'updated_at'])

    @property
    def addons_display(self):
        """Available add-ons on one line, printed-menu style: 'Bacon +2 | Guacamole +2'. '' when none.
        Filters in Python so a prefetched addons queryset is reused."""
        parts = []
        for a in self.addons.all():
            if a.is_available:
                parts.append(f'{a.name} {a.display_upcharge}'.strip())
        return ' | '.join(parts)

    @property
    def current_price(self):
        if self.price_display != 'price':
            return None
        return self.sale_price if self.sale_price else self.price

    @property
    def display_price(self):
        from apps.menu.templatetags.menu_filters import currency

        if self.price_display == 'market':
            return 'MP'
        if self.price_display == 'hidden':
            return ''
        if self.has_variations:
            prices = [v.price for v in self.variations.all()]
            if prices:
                lo, hi = min(prices), max(prices)
                return currency(lo) if lo == hi else f'{currency(lo)} – {currency(hi)}'
        if self.is_on_sale:
            return currency(self.sale_price)
        return currency(self.price)

    @property
    def is_on_sale(self):
        if self.price_display != 'price' or self.price is None:
            return False
        return self.sale_price is not None and self.sale_price < self.price

    @property
    def dietary_tags(self):
        """[(code, label)] of the ticked dietary boxes, in DIETARY_TAGS order: the codes on a menu card."""
        return [(code, label) for field, code, label in self.DIETARY_TAGS if getattr(self, field)]

    @property
    def dietary_labels(self):
        """The dietary labels for the item pop-up: dietary_tags without Contains Shellfish (shown with allergens)."""
        return [label for code, label in self.dietary_tags if code != 'CS']

    @property
    def is_available_now(self):
        """
        True if the item is available right now based on all three checks:
        global switch, day of week, and time of day window (local time; a
        window whose start is after its end runs overnight). Public queries
        use available_now_q(), which must agree with this.
        """
        if not self.is_available:
            return False
        if not self.is_active_today():
            return False
        now = timezone.localtime().time()
        start, end = self.available_from, self.available_until
        if start and end and start > end:
            return now >= start or now <= end
        if start and now < start:
            return False
        if end and now > end:
            return False
        return True


# =============================================================================
# MENU ITEM IMAGE  (through model — one item can have multiple images)
# =============================================================================


class MenuItemImage(TimeStampedModel):
    """
    Associates one or more MediaItem images with a MenuItem.
    Exactly one image per item may be marked is_primary=True; this is
    enforced in save() using the same singleton pattern as ColorScheme.is_default.
    """

    menu_item = models.ForeignKey(
        MenuItem,
        on_delete=models.CASCADE,
        related_name='images',
    )
    media_item = models.ForeignKey(
        'media.MediaItem',
        on_delete=models.PROTECT,
        related_name='menu_item_images',
        limit_choices_to={'owner_type': 'staff'},
    )
    is_primary = models.BooleanField(
        default=False,
        help_text=(
            'Mark as the primary image for this item. '
            'Only one image per item may be primary — saving a new primary '
            'automatically demotes the previous one.'
        ),
    )
    display_order = models.PositiveIntegerField(default=0)
    caption = models.CharField(max_length=255, blank=True)

    class Meta:
        ordering = ['display_order']
        unique_together = [('menu_item', 'media_item')]
        verbose_name = 'Menu Item Image'
        verbose_name_plural = 'Menu Item Images'

    def __str__(self):
        flag = ' (primary)' if self.is_primary else ''
        return f'{self.menu_item.name} — {self.media_item.name}{flag}'

    def save(self, *args, **kwargs):
        if self.is_primary:
            # Demote any other primary image for the same menu item
            MenuItemImage.objects.filter(
                menu_item=self.menu_item,
                is_primary=True,
            ).exclude(pk=self.pk).update(is_primary=False)
        super().save(*args, **kwargs)


# =============================================================================
# MENU ITEM VARIATION & ADDON
# =============================================================================


class MenuItemVariation(TimeStampedModel):
    """Size/quantity variants of a MenuItem (e.g. 12oz / 16oz draft pours)."""

    menu_item = models.ForeignKey(MenuItem, on_delete=models.CASCADE, related_name='variations')
    name = models.CharField(max_length=100)
    description = models.CharField(max_length=200, blank=True)
    price = models.DecimalField(max_digits=8, decimal_places=2, validators=[MinValueValidator(Decimal('0.01'))])
    quantity = models.PositiveIntegerField(blank=True, null=True)
    size = models.CharField(max_length=50, blank=True)
    order = models.PositiveIntegerField(default=0)
    is_default = models.BooleanField(default=False)
    is_available = models.BooleanField(default=True)

    class Meta:
        ordering = ['order', 'price']
        verbose_name = 'Menu Item Variation'
        verbose_name_plural = 'Menu Item Variations'
        unique_together = ['menu_item', 'name']

    def __str__(self):
        return f'{self.menu_item.name} — {self.name} (${self.price})'


class MenuItemAddon(TimeStampedModel):
    """Optional add-ons for a MenuItem (e.g. Bacon +2, Guacamole +2)."""

    menu_item = models.ForeignKey(MenuItem, on_delete=models.CASCADE, related_name='addons')
    name = models.CharField(max_length=100)
    description = models.CharField(max_length=200, blank=True, help_text='Shown under the name in the item pop-up.')
    # Blank price allowed (James 2026-12-07): add-ons also list things with no charge, e.g. the soup of each day.
    price = models.DecimalField(
        max_digits=8,
        decimal_places=2,
        null=True,
        blank=True,
        validators=[MinValueValidator(Decimal('0'))],
        help_text='Leave blank for no price.',
    )
    order = models.PositiveIntegerField(default=0)
    is_default = models.BooleanField(default=False)
    is_available = models.BooleanField(default=True)

    class Meta:
        ordering = ['order', 'price']
        verbose_name = 'Menu Item Add-on'
        verbose_name_plural = 'Menu Item Add-ons'
        unique_together = ['menu_item', 'name']

    def __str__(self):
        price = f' (${self.price})' if self.price is not None else ''
        return f'{self.menu_item.name} — {self.name}{price}'

    @property
    def display_upcharge(self):
        return format_upcharge(self.price)


# =============================================================================
# OPTION GROUPS  (category-level choice lists: sauces, dressings, salad add-ons)
# =============================================================================


class OptionGroup(TimeStampedModel):
    """
    A named list of choices shown at the end of a category section, e.g.
    'Signature Sauces & Dry Rubs' or 'Add to Any Salad'. Shared: one group can
    be attached to several categories via CategoryOptionGroup. Not menu items —
    groups never appear in item grids or promo cards.
    """

    name = models.CharField(max_length=80)
    slug = models.SlugField(
        max_length=80,
        unique=True,
        blank=True,
        help_text='Stable ID used by the CSV import/export. Filled from the name when blank.',
    )
    note = models.CharField(
        max_length=200,
        blank=True,
        help_text="Price or short note shown on the right, where an item's price goes, e.g. 7 or Prices vary.",
    )
    is_add_on = models.BooleanField(
        default=False,
        help_text='Tick when the choices cost extra; their upcharges are then shown.',
    )
    is_active = models.BooleanField(default=True)
    categories = models.ManyToManyField(
        MenuCategory,
        through='CategoryOptionGroup',
        related_name='option_groups',
        blank=True,
    )

    class Meta:
        ordering = ['name']
        verbose_name = 'Option Group'
        verbose_name_plural = 'Option Groups'

    def __str__(self):
        return self.name

    def save(self, *args, **kwargs):
        if not self.slug:
            base = slugify(self.name)[:75] or 'group'
            slug, n = base, 2
            while OptionGroup.objects.filter(slug=slug).exclude(pk=self.pk).exists():
                slug, n = f'{base}-{n}', n + 1
            self.slug = slug
        super().save(*args, **kwargs)


class OptionChoice(TimeStampedModel):
    """One choice in an OptionGroup, e.g. 'Buffalo' or 'Steak* +8'."""

    group = models.ForeignKey(OptionGroup, on_delete=models.CASCADE, related_name='choices')
    name = models.CharField(max_length=80)
    upcharge = models.DecimalField(
        max_digits=6,
        decimal_places=2,
        null=True,
        blank=True,
        validators=[MinValueValidator(Decimal('0'))],
        help_text='Extra cost, shown only when the group is an add-on group. Leave blank for none.',
    )
    cooked_to_order = models.BooleanField(
        default=False,
        help_text="Shows * (consumer advisory). Turn on the category's disclaimer so the footnote shows.",
    )
    order = models.PositiveIntegerField(default=0)
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ['order', 'id']
        unique_together = [('group', 'name')]
        verbose_name = 'Option Choice'
        verbose_name_plural = 'Option Choices'

    def __str__(self):
        return f'{self.group.name} — {self.name}'

    @property
    def display_upcharge(self):
        return format_upcharge(self.upcharge)


class CategoryOptionGroup(TimeStampedModel):
    """Attaches an OptionGroup to a MenuCategory, with its position in that category."""

    category = models.ForeignKey(
        MenuCategory,
        on_delete=models.CASCADE,
        related_name='option_group_links',
    )
    group = models.ForeignKey(
        OptionGroup,
        on_delete=models.CASCADE,
        related_name='category_links',
    )
    order = models.PositiveIntegerField(default=0)
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ['order', 'id']
        unique_together = [('category', 'group')]
        verbose_name = 'Category Option Group'
        verbose_name_plural = 'Category Option Groups'

    def __str__(self):
        return f'{self.category.name} → {self.group.name}'


class PromoSettings(models.Model):
    """
    Singleton — legacy global color fallback.
    Used as last resort in Menu.resolve_colors() when no scheme is assigned
    and no default scheme exists. Can be removed once all menus use schemes.
    """

    promo_primary_color = models.CharField(max_length=30, blank=True)
    promo_accent_color = models.CharField(max_length=30, blank=True)
    promo_text_color = models.CharField(max_length=30, blank=True)
    promo_bg_color = models.CharField(max_length=30, blank=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = 'Promo Settings'
        verbose_name_plural = 'Promo Settings'

    def __str__(self):
        return 'Promo Settings'

    def save(self, *args, **kwargs):
        self.pk = 1
        super().save(*args, **kwargs)

    @classmethod
    def load(cls):
        obj, _ = cls.objects.get_or_create(pk=1)
        return obj


# =============================================================================
# MENU  (unified — replaces MenuPromotion; default menu IS the regular menu)
# =============================================================================


class Menu(RecurrenceMixin, ScheduledModel):
    """
    A named collection of menu items, unified across regular menus and
    promotional menus.

    menu_type controls rendering:
        'food'   — food menu; assign role=default_food or event_food
        'drinks' — drinks menu; assign role=default_drinks or event_drinks
        'promo'  — promotional menu; uses color_scheme and homepage_slot

    The active food and drinks menus are selected by role via get_active_menus(),
    not by is_default. is_default is legacy — prefer role for new menus.
    Non-default menus are promos, happy hour, specials, etc.

    Categories are declared via MenuCategoryAssignment. Items within each
    category are placed via MenuItemCategoryAssignment.

    Color resolution for non-default menus (resolve_colors()):
        1. This menu's assigned color_scheme FK
        2. ColorScheme flagged is_default
        3. PromoSettings singleton (legacy fallback)
    """

    MENU_TYPE_CHOICES = [
        ('food', 'Food'),
        ('drinks', 'Drinks'),
        ('promo', 'Promotion'),
        ('weekly_specials', 'Weekly Specials'),
    ]

    # ── Identity ──────────────────────────────────────────────────────────────
    title = models.CharField(max_length=200)
    slug = models.SlugField(max_length=200, unique=True)
    description = models.TextField(blank=True)
    display_name = models.CharField(
        max_length=200,
        blank=True,
        help_text=(
            'Public-facing name shown on the menu page and nav. '
            'Leave blank to use the internal name field. '
            "Use for seasonal or time-sensitive labels e.g. 'Summer Cocktails' or 'Week of May 25 Specials'."
        ),
    )

    # ── Type & default ────────────────────────────────────────────────────────
    menu_type = models.CharField(
        max_length=20,
        choices=MENU_TYPE_CHOICES,
        default='promo',
        help_text=('Food or Drinks for role-assigned menus. Promotion enables color scheme and homepage display.'),
    )
    is_default = models.BooleanField(
        default=False,
        help_text=(
            'Legacy flag — the active menu is now selected by role, not is_default. Leave unchecked for new menus.'
        ),
    )

    # ── Color scheme (promos) ─────────────────────────────────────────────────
    color_scheme = models.ForeignKey(
        ColorScheme,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='menus',
        help_text='Color scheme for this menu. Leave blank to use the default scheme.',
    )

    # ── Homepage display ──────────────────────────────────────────────────────────
    HOMEPAGE_SLOT_CHOICES = [
        ('none', 'None'),
        ('slot_1', 'Homepage Slot 1 (left)'),
        ('slot_2', 'Homepage Slot 2 (right)'),
    ]

    homepage_slot = models.CharField(
        max_length=10,
        choices=HOMEPAGE_SLOT_CHOICES,
        default='none',
        help_text=(
            'Assign this promo menu to a homepage display slot. '
            'Slot 1 appears left of the hero banner, Slot 2 appears right. '
            'Only one menu should occupy each slot at a time.'
        ),
    )

    HOMEPAGE_CARD_IMAGE_CHOICES = [
        ('image', 'Item photo (emoji if missing)'),
        ('placeholder', 'Emoji placeholder'),
        ('text', 'Text only'),
    ]

    homepage_card_image = models.CharField(
        max_length=12,
        choices=HOMEPAGE_CARD_IMAGE_CHOICES,
        default='image',
        help_text=(
            'What the card beside the hero shows: the item photo '
            '(an emoji if the item has none), an emoji only, or text only.'
        ),
    )

    homepage_grid_images = models.BooleanField(
        default=True,
        help_text=("Show small item photos in this slot's 3x3 homepage grid. Turn off to make the grid text-only."),
    )

    # ── Role ──────────────────────────────────────────────────────────────────
    ROLE_CHOICES = [
        ('none', 'No special role'),
        ('default_food', 'Default Food Menu'),
        ('default_drinks', 'Default Drinks Menu'),
        ('event_food', 'Event Food Menu'),
        ('event_drinks', 'Event Drinks Menu'),
    ]

    role = models.CharField(
        max_length=20,
        choices=ROLE_CHOICES,
        default='none',
        help_text=(
            'Functional role used by views to select the correct menu. '
            "Only one menu may hold each non-'none' role at a time — "
            'assigning a role here automatically removes it from any other menu.'
        ),
    )

    # ── Weekly specials date bounds ───────────────────────────────────────────
    valid_from = models.DateField(
        null=True, blank=True, help_text='First day this specials menu is valid. Leave blank for non-specials menus.'
    )
    valid_until = models.DateField(
        null=True, blank=True, help_text='Last day this specials menu is valid. Menu auto-hides after this date.'
    )

    # ── Categories (declared via through table) ───────────────────────────────
    categories = models.ManyToManyField(
        MenuCategory,
        through='MenuCategoryAssignment',
        related_name='menus',
        blank=True,
    )

    class Meta:
        ordering = ['menu_type', 'title']
        verbose_name = 'Menu'
        verbose_name_plural = 'Menus'

    def __str__(self):
        marker = ' (default)' if self.is_default else ''
        return f'{self.title}{marker}'

    def save(self, *args, **kwargs):
        if self.role != 'none':
            # Demote any other menu currently holding this role
            Menu.objects.filter(role=self.role).exclude(pk=self.pk).update(role='none')
        super().save(*args, **kwargs)

    # ── Properties ────────────────────────────────────────────────────────────

    @property
    def is_showing_now(self):
        """
        Active, within its dates and on one of its days (local time). The staff
        dashboard's Active pill. Public pages check is_currently_active only and
        show a "Not available today" banner on off days (is_available_today).
        """
        return self.is_currently_active and self.is_active_today()

    def resolve_colors(self):
        """
        Returns resolved hex values for all four color slots.

        Resolution order:
            1. This menu's assigned color_scheme FK
            2. ColorScheme flagged is_default
            3. PromoSettings singleton (legacy fallback)
        """
        scheme = self.color_scheme
        if scheme is None:
            scheme = ColorScheme.objects.filter(is_default=True).first()
        if scheme is not None:
            return scheme.as_dict()
        defaults = PromoSettings.load()
        return {
            'primary': defaults.promo_primary_color,
            'accent': defaults.promo_accent_color,
            'text': defaults.promo_text_color,
            'bg': defaults.promo_bg_color,
        }

    def get_categories(self, category_type=None):
        """
        Returns assigned categories ordered by their MenuCategoryAssignment
        display_order. Optionally filter by category_type ('food'/'drinks').
        """
        qs = (
            self.menu_category_assignments.select_related('category')
            .filter(category__is_active=True)
            .order_by('display_order')
        )
        if category_type:
            qs = qs.filter(category__category_type=category_type)
        return [a.category for a in qs]

    @classmethod
    def get_current_specials(cls):
        from django.utils import timezone

        today = timezone.localdate()
        return cls.objects.filter(
            menu_type='weekly_specials',
            is_active=True,
            valid_from__lte=today,
            valid_until__gte=today,
        ).first()


# =============================================================================
# MENU CATEGORY ASSIGNMENT
# (Menu declares which categories it uses, and in what order)
# =============================================================================


class MenuCategoryAssignment(models.Model):
    """
    Declares that a Menu uses a specific MenuCategory, and at what display order.

    This is the menu's scope declaration — "this menu shows these categories."
    Item placement within a category is handled by MenuItemCategoryAssignment.
    """

    menu = models.ForeignKey(Menu, on_delete=models.CASCADE, related_name='menu_category_assignments')
    category = models.ForeignKey(MenuCategory, on_delete=models.CASCADE, related_name='menu_assignments')
    display_order = models.PositiveIntegerField(
        default=0, help_text='Order in which this category appears within this menu.'
    )

    class Meta:
        ordering = ['display_order']
        unique_together = ['menu', 'category']
        verbose_name = 'Menu Category Assignment'
        verbose_name_plural = 'Menu Category Assignments'

    def __str__(self):
        return f'{self.menu.title} → {self.category.name} (order {self.display_order})'


# =============================================================================
# MENU ITEM CATEGORY ASSIGNMENT
# (Places an item into a category, with per-placement order and overrides)
# =============================================================================


class MenuItemCategoryAssignment(models.Model):
    """
    Places a MenuItem into a MenuCategory at a specific position.

    Key design points:
    - The same item can appear in multiple categories across multiple menus, and in
      several subcategories of one category (once per subcategory).
    - order is per-placement, not per-item — Potstickers can be #3 in Starters
      and #1 in Happy Hour Food.
    - override_price replaces the item's base price for this placement only.
      The item's own price is never modified.
    - note is a short callout shown on the item in this placement only,
      e.g. 'Limited time!' or 'Half price during Happy Hour'.
    - Event menu visibility is controlled by role-based menu switching
      (Menu.role = event_food / event_drinks) — not per-item flags.
    """

    menu_item = models.ForeignKey(MenuItem, on_delete=models.CASCADE, related_name='category_assignments')
    category = models.ForeignKey(MenuCategory, on_delete=models.CASCADE, related_name='item_assignments')
    subcategory = models.ForeignKey(
        MenuSubCategory,
        on_delete=models.SET_NULL,
        related_name='item_assignments',
        null=True,
        blank=True,
        help_text=(
            'Optional sub-grouping within the category (e.g. On Tap, Bottles & Cans). An item can be placed in '
            'several subcategories of the same category, each with its own position, price and note.'
        ),
    )
    order = models.PositiveIntegerField(
        default=0, help_text='Display order within this category. Independent per placement.'
    )
    override_price = models.DecimalField(
        max_digits=8,
        decimal_places=2,
        blank=True,
        null=True,
        validators=[MinValueValidator(Decimal('0.00'))],
        help_text=(
            "Price for this placement only — overrides the item's base price. "
            'Used for Happy Hour, specials pricing, etc. '
            "Leave blank to use the item's standard price."
        ),
    )
    note = models.CharField(
        max_length=200,
        blank=True,
        help_text=(
            'Short callout shown on this item in this placement only, '
            "e.g. 'Half price during Happy Hour' or 'Limited time!'."
        ),
    )
    is_active = models.BooleanField(
        default=True, help_text='Uncheck to hide this item from this category without removing the assignment.'
    )

    class Meta:
        ordering = ['category__order', 'subcategory__order', 'order']
        # Once per subcategory, so an item can be both On Tap and Bottles in Beer (James 2026-12-07).
        # nulls_distinct=False: "no subcategory" still counts once per category.
        constraints = [
            models.UniqueConstraint(
                fields=['menu_item', 'category', 'subcategory'],
                nulls_distinct=False,
                name='menu_placement_item_category_subcategory_uniq',
                violation_error_message='This item is already in that category and subcategory.',
            )
        ]
        verbose_name = 'Item Category Assignment'
        verbose_name_plural = 'Item Category Assignments'

    def __str__(self):
        price_note = f' (override ${self.override_price})' if self.override_price else ''
        return f'{self.menu_item.name} → {self.category.name}{price_note}'

    @property
    def display_price(self):
        """
        Returns the effective display price for this placement.
        Resolution order: override_price → item's own display_price logic.
        """
        if self.override_price is not None:
            from apps.menu.templatetags.menu_filters import currency

            return currency(self.override_price)
        return self.menu_item.display_price


def placements_blocking_subcategory_delete(subcategories):
    """
    Placements that stop these subcategories being deleted. Deleting a subcategory sets its placements' subcategory
    to none, and an item may be in a category only once with no subcategory, so a placement blocks the delete when
    its item would then be in the category twice without one.
    """
    placements = list(
        MenuItemCategoryAssignment.objects.filter(subcategory__in=subcategories).select_related(
            'menu_item', 'category', 'subcategory'
        )
    )
    keys = {(p.menu_item_id, p.category_id) for p in placements}
    without_subcategory = set(
        MenuItemCategoryAssignment.objects.filter(
            subcategory__isnull=True, menu_item_id__in={k[0] for k in keys}, category_id__in={k[1] for k in keys}
        ).values_list('menu_item_id', 'category_id')
    )
    left_without = {}
    for placement in placements:
        key = (placement.menu_item_id, placement.category_id)
        left_without[key] = left_without.get(key, 0) + 1
    return [
        p
        for p in placements
        if left_without[(p.menu_item_id, p.category_id)] + ((p.menu_item_id, p.category_id) in without_subcategory) > 1
    ]
