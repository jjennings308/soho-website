from django import forms
from django.contrib import admin
from django.db.models import Count
from django.utils.html import format_html, mark_safe

from apps.core.forms import DaysOfWeekField
from apps.core.models import ColorScheme

from .models import (
    CategoryOptionGroup,
    Menu,
    MenuCategory,
    MenuCategoryAssignment,
    MenuItem,
    MenuItemAddon,
    MenuItemCategoryAssignment,
    MenuItemImage,
    MenuItemVariation,
    MenuSubCategory,
    OptionChoice,
    OptionGroup,
    PromoSettings,
    placements_blocking_subcategory_delete,
)


def _color_swatch(hex_value):
    """Small color swatch for list_display."""
    if not hex_value:
        return '—'
    return format_html(
        '<span style="display:inline-flex;align-items:center;gap:6px;">'
        '<span style="display:inline-block;width:20px;height:20px;border-radius:3px;'
        'background:{};border:1px solid rgba(0,0,0,.2);flex-shrink:0;"></span>'
        '<code style="font-size:11px;">{}</code>'
        '</span>',
        hex_value,
        hex_value,
    )


def _palette_preview(primary, accent, text, bg):
    """Four-slot palette strip for list_display and readonly_fields."""
    slots = [
        ('Primary', primary),
        ('Accent', accent),
        ('Text', text),
        ('BG', bg),
    ]
    parts = []
    for label, val in slots:
        if val:
            parts.append(
                format_html(
                    '<span style="display:inline-flex;flex-direction:column;'
                    'align-items:center;gap:3px;margin-right:10px;">'
                    '<span style="display:inline-block;width:32px;height:32px;'
                    'border-radius:4px;background:{};border:1px solid rgba(0,0,0,.2);"></span>'
                    '<span style="font-size:10px;color:#666;">{}</span>'
                    '</span>',
                    val,
                    label,
                )
            )
        else:
            parts.append(
                format_html(
                    '<span style="display:inline-flex;flex-direction:column;'
                    'align-items:center;gap:3px;margin-right:10px;">'
                    '<span style="display:inline-block;width:32px;height:32px;'
                    'border-radius:4px;background:#f0f0f0;border:1px dashed #ccc;"></span>'
                    '<span style="font-size:10px;color:#aaa;">{}</span>'
                    '</span>',
                    label,
                )
            )
    return mark_safe(
        '<span style="display:inline-flex;align-items:flex-end;">' + ''.join(str(p) for p in parts) + '</span>'
    )


# =============================================================================
# MENU CATEGORY
# =============================================================================


class CategoryItemAssignmentInline(admin.TabularInline):
    """
    Used inside MenuCategoryAdmin — shows which items are assigned to this
    category and lets staff add, reorder, and configure them directly.
    """

    model = MenuItemCategoryAssignment
    extra = 1
    fields = [
        'menu_item',
        'subcategory',
        'order',
        'override_price',
        'note',
        'is_active',
    ]
    autocomplete_fields = ['menu_item', 'subcategory']
    ordering = ['subcategory__order', 'order']
    verbose_name = 'Item'
    verbose_name_plural = 'Items in this Category'

    def get_queryset(self, request):
        return super().get_queryset(request).select_related('menu_item', 'subcategory')


class CategoryOptionGroupInline(admin.TabularInline):
    """Option groups (sauces, dressings, add-ons) shown at the end of this category."""

    model = CategoryOptionGroup
    extra = 0
    fields = ['group', 'order', 'is_active']
    autocomplete_fields = ['group']
    verbose_name = 'Option group'
    verbose_name_plural = 'Option groups (shown at the end of this category)'


@admin.register(MenuCategory)
class MenuCategoryAdmin(admin.ModelAdmin):
    list_display = [
        'name',
        'display_name',
        'category_type',
        'order',
        'is_active',
        'bg_image_preview',
        'assigned_menu_count',
        'item_count',
    ]
    list_editable = ['order', 'is_active']
    list_filter = ['category_type', 'is_active']
    search_fields = ['name', 'display_name']
    prepopulated_fields = {'slug': ('name',)}
    readonly_fields = ['bg_image_thumbnail']
    inlines = [CategoryOptionGroupInline, CategoryItemAssignmentInline]

    fieldsets = (
        (
            None,
            {
                'fields': (
                    'name',
                    'display_name',
                    'slug',
                    'category_type',
                    'subtitle',
                    'description',
                    'order',
                    'is_active',
                    'show_disclaimer',
                ),
            },
        ),
        (
            'Background Image',
            {
                'fields': ('bg_image_thumbnail', 'background_image'),
                'description': (
                    'Optional background image displayed behind this category section on the menu page. '
                    'A dark overlay is applied automatically for text legibility. '
                    'Recommended: wide landscape photo, at least 1400 × 600 px.'
                ),
            },
        ),
    )

    @admin.display(description='BG')
    def bg_image_preview(self, obj):
        if not obj.background_image:
            return '—'
        return format_html(
            '<img src="{}" style="height:32px;width:56px;object-fit:cover;'
            'border-radius:3px;border:1px solid rgba(0,0,0,.15);">',
            obj.background_image.url,
        )

    @admin.display(description='Background image preview')
    def bg_image_thumbnail(self, obj):
        if not obj.background_image:
            return '(none)'
        return format_html(
            '<img src="{}" style="max-width:400px;max-height:180px;'
            'object-fit:cover;border-radius:4px;border:1px solid rgba(0,0,0,.15);">',
            obj.background_image.url,
        )

    @admin.display(description='Menus using this')
    def assigned_menu_count(self, obj):
        count = obj.menus.count()
        return count if count else '—'

    @admin.display(description='Items')
    def item_count(self, obj):
        count = obj.item_assignments.filter(is_active=True).count()
        return count if count else '—'


# =============================================================================
# OPTION GROUPS
# =============================================================================


class OptionChoiceInline(admin.TabularInline):
    model = OptionChoice
    extra = 1
    fields = ['name', 'upcharge', 'cooked_to_order', 'order', 'is_active']
    ordering = ['order', 'id']


class OptionGroupCategoryInline(admin.TabularInline):
    model = CategoryOptionGroup
    extra = 0
    fields = ['category', 'order', 'is_active']
    autocomplete_fields = ['category']
    verbose_name = 'Category'
    verbose_name_plural = 'Shown in categories'


@admin.register(OptionGroup)
class OptionGroupAdmin(admin.ModelAdmin):
    list_display = ['name', 'is_add_on', 'is_active', 'choice_count', 'category_list']
    list_editable = ['is_active']
    list_filter = ['is_add_on', 'is_active']
    search_fields = ['name', 'slug']
    prepopulated_fields = {'slug': ('name',)}
    fields = ['name', 'slug', 'note', 'is_add_on', 'is_active']
    inlines = [OptionChoiceInline, OptionGroupCategoryInline]

    def get_queryset(self, request):
        return (
            super()
            .get_queryset(request)
            .annotate(
                _choice_count=Count('choices', distinct=True),
            )
            .prefetch_related('categories')
        )

    @admin.display(description='Choices', ordering='_choice_count')
    def choice_count(self, obj):
        return obj._choice_count or '—'

    @admin.display(description='Categories')
    def category_list(self, obj):
        names = [c.name for c in obj.categories.all()]
        return ', '.join(names) if names else '—'


# =============================================================================
# MENU SUB-CATEGORY
# =============================================================================


@admin.register(MenuSubCategory)
class MenuSubCategoryAdmin(admin.ModelAdmin):
    list_display = ['name', 'display_name', 'category', 'order', 'is_active']
    list_editable = ['order', 'is_active']
    list_filter = ['category__category_type', 'category']
    search_fields = ['name', 'display_name']
    prepopulated_fields = {'slug': ('name',)}
    fieldsets = (
        (
            None,
            {
                'fields': ('name', 'display_name', 'slug', 'category', 'description', 'order', 'is_active'),
            },
        ),
    )

    def get_deleted_objects(self, objs, request):
        # An item can be in a category once without a subcategory (2026-12-07); refuse a delete that would
        # leave it there twice, and list the placements to move or remove first.
        deleted, model_count, perms_needed, protected = super().get_deleted_objects(objs, request)
        protected = list(protected) + [
            f'{p.menu_item.name} in {p.category.name} › {p.subcategory.name}: the item would be in '
            f'{p.category.name} twice with no subcategory'
            for p in placements_blocking_subcategory_delete(objs)
        ]
        return deleted, model_count, perms_needed, protected


# =============================================================================
# MENU ITEM
# =============================================================================


class MenuItemVariationInline(admin.TabularInline):
    model = MenuItemVariation
    extra = 0
    fields = ['name', 'price', 'size', 'quantity', 'is_default', 'is_available', 'order']


class MenuItemAddonInline(admin.TabularInline):
    model = MenuItemAddon
    extra = 0
    fields = ['name', 'price', 'is_default', 'is_available', 'order']


class MenuItemImageInline(admin.TabularInline):
    model = MenuItemImage
    extra = 1
    fields = ['media_item', 'is_primary', 'display_order', 'caption']


class MenuItemCategoryAssignmentInline(admin.TabularInline):
    """
    Used inside MenuItemAdmin — shows which categories this item is placed in.
    """

    model = MenuItemCategoryAssignment
    extra = 0
    fields = [
        'category',
        'subcategory',
        'order',
        'override_price',
        'note',
        'is_active',
    ]
    autocomplete_fields = ['category', 'subcategory']
    verbose_name = 'Category Placement'
    verbose_name_plural = 'Category Placements'


class MenuItemAdminForm(forms.ModelForm):
    days_of_week = DaysOfWeekField(required=False)

    class Meta:
        model = MenuItem
        fields = '__all__'


@admin.register(MenuItem)
class MenuItemAdmin(admin.ModelAdmin):
    form = MenuItemAdminForm
    list_display = [
        'name',
        'display_price',
        'is_available',
        'is_featured',
        'is_chef_special',
        'placement_summary',
    ]
    list_editable = ['is_available', 'is_featured']
    list_filter = [
        'is_available',
        'is_featured',
        'is_chef_special',
        'is_seasonal',
        'is_vegetarian',
        'is_vegan',
        'is_gluten_free',
        'is_dairy_free',
        'is_nut_free',
        'contains_shellfish',
        'category_assignments__category__category_type',
    ]
    search_fields = ['name', 'short_description']
    prepopulated_fields = {'slug': ('name',)}
    inlines = [
        MenuItemImageInline,
        MenuItemVariationInline,
        MenuItemAddonInline,
        MenuItemCategoryAssignmentInline,
    ]

    fieldsets = (
        (
            'Identity',
            {
                'fields': ('name', 'slug', 'short_description', 'description'),
            },
        ),
        (
            'Pricing',
            {
                'fields': ('price_display', 'price', 'sale_price', 'has_variations', 'has_addons'),
            },
        ),
        (
            'Dietary & Allergens',
            {
                'fields': (
                    'is_vegetarian',
                    'is_vegan',
                    'is_gluten_free',
                    'is_dairy_free',
                    'is_nut_free',
                    'contains_shellfish',
                    'is_raw',
                    'allergen_info',
                ),
                'classes': ('collapse',),
            },
        ),
        (
            'Details',
            {
                'fields': ('spice_level', 'calories', 'preparation_time'),
                'classes': ('collapse',),
            },
        ),
        (
            'Features',
            {
                'fields': ('is_featured', 'is_chef_special', 'is_new', 'is_seasonal'),
            },
        ),
        (
            'Availability',
            {
                'fields': ('is_available', 'available_from', 'available_until', 'days_of_week'),
            },
        ),
    )

    @admin.display(description='Placed in')
    def placement_summary(self, obj):
        names = list(
            obj.category_assignments.filter(is_active=True)
            .select_related('category')
            .values_list('category__name', flat=True)
        )
        if not names:
            return format_html('<span style="color:{}">—unassigned—</span>', '#aaa')
        return ', '.join(names)


# =============================================================================
# COLOR SCHEME
# =============================================================================


@admin.register(ColorScheme)
class ColorSchemeAdmin(admin.ModelAdmin):
    list_display = ['name', 'palette_preview', 'is_default', 'menu_count', 'updated_at']
    list_editable = ['is_default']
    readonly_fields = ['palette_detail', 'created_at', 'updated_at']

    fieldsets = (
        (
            None,
            {
                'fields': ('name', 'is_default'),
            },
        ),
        (
            'Colors',
            {
                'fields': (
                    'palette_detail',
                    'primary_color',
                    'accent_color',
                    'text_color',
                    'bg_color',
                ),
                'description': ('Enter hex values (e.g. <code>#ffb612</code>). The preview updates after saving.'),
            },
        ),
        (
            'Metadata',
            {
                'fields': ('created_at', 'updated_at'),
                'classes': ('collapse',),
            },
        ),
    )

    @admin.display(description='Palette')
    def palette_preview(self, obj):
        return _palette_preview(obj.primary_color, obj.accent_color, obj.text_color, obj.bg_color)

    @admin.display(description='Menus using this')
    def menu_count(self, obj):
        count = obj.menus.count()
        return count if count else '—'

    @admin.display(description='Preview')
    def palette_detail(self, obj):
        primary = obj.primary_color or '#cccccc'
        accent = obj.accent_color or '#999999'
        text = obj.text_color or '#333333'
        bg = obj.bg_color or '#f5f5f5'
        return format_html(
            '<div style="margin-bottom:12px;">'
            '<div style="background:{bg};border:2px solid {primary};border-radius:6px;'
            'padding:16px 20px;max-width:420px;font-family:sans-serif;">'
            '<div style="display:flex;align-items:center;gap:10px;margin-bottom:8px;">'
            '<span style="display:inline-block;width:12px;height:12px;border-radius:50%;'
            'background:{accent};"></span>'
            '<strong style="color:{primary};font-size:15px;">Menu Heading</strong>'
            '</div>'
            '<p style="color:{text};font-size:13px;margin:0 0 10px;">Sample menu description text.</p>'
            '<span style="display:inline-block;background:{primary};color:{bg};'
            'padding:6px 14px;border-radius:4px;font-size:12px;font-weight:bold;">'
            'View Menu</span>'
            '</div>'
            '<div style="margin-top:10px;display:flex;gap:6px;align-items:center;">'
            '{swatches}'
            '</div></div>',
            bg=bg,
            primary=primary,
            accent=accent,
            text=text,
            swatches=mark_safe(
                ''.join(
                    [
                        str(_color_swatch(obj.primary_color)),
                        str(_color_swatch(obj.accent_color)),
                        str(_color_swatch(obj.text_color)),
                        str(_color_swatch(obj.bg_color)),
                    ]
                )
            ),
        )


# =============================================================================
# PROMO SETTINGS  (singleton legacy fallback)
# =============================================================================


@admin.register(PromoSettings)
class PromoSettingsAdmin(admin.ModelAdmin):
    def has_add_permission(self, request):
        return not PromoSettings.objects.exists()

    def has_delete_permission(self, request, obj=None):
        return False

    fieldsets = (
        (
            'Global Color Fallback',
            {
                'description': (
                    'Last-resort fallback colors when a menu has no color scheme assigned '
                    'and no default scheme exists. '
                    'Leave blank to fall back to theme.css defaults.'
                ),
                'fields': (
                    'promo_primary_color',
                    'promo_accent_color',
                    'promo_text_color',
                    'promo_bg_color',
                ),
            },
        ),
    )


# =============================================================================
# MENU CATEGORY ASSIGNMENT INLINE
# (used inside MenuAdmin — declares which categories this menu uses)
# =============================================================================


class MenuCategoryAssignmentInline(admin.TabularInline):
    model = MenuCategoryAssignment
    extra = 1
    fields = ['category', 'display_order']
    autocomplete_fields = ['category']
    ordering = ['display_order']
    verbose_name = 'Category'
    verbose_name_plural = 'Categories (declared for this menu)'


# =============================================================================
# MENU ITEM CATEGORY ASSIGNMENT  (standalone admin for bulk management)
# =============================================================================


@admin.register(MenuItemCategoryAssignment)
class MenuItemCategoryAssignmentAdmin(admin.ModelAdmin):
    list_display = [
        'menu_item',
        'category',
        'subcategory',
        'display_price_col',
        'override_price',
        'order',
        'is_active',
    ]
    list_editable = ['order', 'is_active', 'override_price']
    list_filter = [
        'category__category_type',
        'category',
        'is_active',
    ]
    search_fields = ['menu_item__name', 'category__name']
    autocomplete_fields = ['menu_item', 'category', 'subcategory']

    @admin.display(description='Effective price')
    def display_price_col(self, obj):
        return obj.display_price


class MenuAdminForm(forms.ModelForm):
    days_of_week = DaysOfWeekField(required=False)

    class Meta:
        model = Menu
        fields = '__all__'


# =============================================================================
# MENU
# =============================================================================


@admin.register(Menu)
class MenuAdmin(admin.ModelAdmin):
    form = MenuAdminForm
    list_display = [
        'title',
        'display_name',
        'menu_type',
        'role',
        'is_default',
        'is_active',
        'homepage_slot',
        'scheme_preview',
        'active_from',
        'active_until',
    ]
    list_editable = ['is_active', 'is_default', 'role']
    list_filter = ['menu_type', 'role', 'is_active', 'homepage_slot', 'is_default']
    search_fields = ['title']
    prepopulated_fields = {'slug': ('title',)}
    readonly_fields = ['resolved_palette_preview']
    inlines = [MenuCategoryAssignmentInline]

    fieldsets = (
        (
            'Identity',
            {
                'fields': ('title', 'display_name', 'slug', 'description'),
            },
        ),
        (
            'Type & Role',
            {
                'fields': ('menu_type', 'is_default', 'role'),
                'description': (
                    'Role controls which menu the site serves on the main menu page. '
                    'Assign default_food / default_drinks for the standard menu, '
                    'event_food / event_drinks for the limited event menu. '
                    'Only one menu may hold each role — saving here automatically '
                    'removes the role from any other menu.'
                ),
            },
        ),
        (
            'Color Scheme',
            {
                'fields': ('color_scheme', 'resolved_palette_preview'),
                'description': (
                    'Assign a color scheme or leave blank to use the default. Primarily useful for promotional menus.'
                ),
            },
        ),
        (
            'Weekly Specials Dates',
            {
                'fields': ('valid_from', 'valid_until'),
                'classes': ('collapse',),
                'description': (
                    'Only used for menu_type=Weekly Specials. '
                    'Set valid_from and valid_until to the week this menu is live. '
                    'The menu auto-hides when valid_until passes.'
                ),
            },
        ),
        (
            'Schedule',
            {
                'fields': ('is_active', 'active_from', 'active_until', 'days_of_week'),
                'classes': ('collapse',),
                'description': 'Leave active_from and active_until blank for a permanently active menu.',
            },
        ),
        (
            'Display',
            {
                'fields': ('homepage_slot', 'homepage_card_image', 'homepage_grid_images'),
                'description': (
                    'Assign this menu to a homepage slot. '
                    'Slot 1 appears left of the hero banner, Slot 2 appears right. '
                    'Only one menu should occupy each slot at a time. '
                    'The image options control the item photo in the hero card and the grid thumbnails.'
                ),
            },
        ),
    )

    @admin.display(description='Scheme')
    def scheme_preview(self, obj):
        scheme = obj.color_scheme
        if scheme is None:
            scheme = ColorScheme.objects.filter(is_default=True).first()
        if scheme is None:
            return '—'
        preview = _palette_preview(
            scheme.primary_color,
            scheme.accent_color,
            scheme.text_color,
            scheme.bg_color,
        )
        label = f'{scheme.name} (default)' if obj.color_scheme is None else scheme.name
        return format_html(
            '{}<br><span style="font-size:11px;color:#666;">{}</span>',
            preview,
            label,
        )

    @admin.display(description='Resolved palette')
    def resolved_palette_preview(self, obj):
        colors = obj.resolve_colors()
        if obj.color_scheme_id:
            source = obj.color_scheme.name
        else:
            default_scheme = ColorScheme.objects.filter(is_default=True).first()
            source = f'{default_scheme.name} (default)' if default_scheme else 'legacy PromoSettings fallback'
        return format_html(
            '{}<div style="margin-top:4px;font-size:11px;color:#666;">Source: {}</div>',
            _palette_preview(
                colors['primary'],
                colors['accent'],
                colors['text'],
                colors['bg'],
            ),
            source,
        )
