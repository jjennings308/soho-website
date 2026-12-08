# apps/menu/templatetags/menu_tags.py
import json

from django import template
from django.db.models import Prefetch
from django.utils.safestring import mark_safe

register = template.Library()


# =============================================================================
# INTERNAL HELPERS
# =============================================================================


def _get_item_primary_image(item):
    """
    Returns the MenuItemImage for a MenuItem that should be used as the
    primary display image, or None if the item has no images.

    Priority: is_primary=True first, then lowest display_order.

    Uses '_prefetched_images' (to_attr from get_category_assignments) when
    available to avoid per-item DB queries in list views.
    """
    images = getattr(item, '_prefetched_images', None)
    if images is None:
        images = list(item.images.select_related('media_item').order_by('-is_primary', 'display_order')[:1])
    return images[0] if images else None


def _currency(value):
    """The currency filter as a string, for use inside Python tag logic."""
    from apps.menu.templatetags.menu_filters import currency

    return str(currency(value))


def _assignment_to_json_data(assignment):
    """
    Builds the full JSON payload for a MenuItemCategoryAssignment.

    display_price resolution:
        override_price on the assignment takes precedence over the item's
        own price logic — this is how Happy Hour / promo pricing works.

    Called by both item_to_json (filter) and assignment_to_json (tag).
    """
    item = assignment.menu_item

    # Images — all MenuItemImage records, primary first
    all_images = getattr(item, '_prefetched_images', None)
    if all_images is None:
        all_images = list(item.images.select_related('media_item').order_by('-is_primary', 'display_order'))

    gallery = [
        {'url': img.media_item.file.url, 'alt': img.media_item.alt_text or item.name}
        for img in all_images
        if img.media_item and img.media_item.file
    ]

    primary_url = gallery[0]['url'] if gallery else None

    # Variations
    variations = [
        {
            'name': v.name,
            'price': _currency(v.price),
            'size': v.size or '',
            'quantity': v.quantity,
            'is_default': v.is_default,
        }
        for v in item.variations.all()
    ]

    # Add-ons
    addons = [
        {
            'name': a.name,
            'description': a.description,  # shown under the name in the pop-up (James 2026-12-07)
            'price': a.display_upcharge,  # "+2"; "" for none or a blank price (shared formatter)
            'is_default': a.is_default,
        }
        for a in item.addons.all()
    ]

    # Effective display price — assignment override takes precedence
    display_price = assignment.display_price

    # Per-placement note (e.g. 'Half price during Happy Hour')
    note = assignment.note or ''

    return {
        # Identity
        'id': item.pk,
        'name': item.name,
        'slug': item.slug,
        # Descriptions
        'description': item.description or '',
        'short_description': item.short_description or '',
        # Images — primary MenuItemImage through-model
        'primary_image': primary_url,
        'has_image': bool(primary_url),
        'gallery': gallery,
        # Pricing — uses assignment override if set
        'price_display': item.price_display,
        'display_price': display_price,
        'is_on_sale': item.is_on_sale,
        # Placement-specific
        'note': note,
        # Variations & add-ons
        'has_variations': item.has_variations,
        'variations': variations,
        'has_addons': item.has_addons,
        'addons': addons,
        'addons_heading': item.addons_heading,
        # Dietary & allergens
        'dietary_labels': item.dietary_labels,
        'contains_shellfish': item.contains_shellfish,
        'is_raw': item.is_raw,
        'allergen_info': item.allergen_info or '',
        # Feature flags
        'is_featured': item.is_featured,
        'is_chef_special': item.is_chef_special,
        'is_new': item.is_new,
        'is_seasonal': item.is_seasonal,
    }


# =============================================================================
# FILTERS
# =============================================================================


@register.filter(is_safe=True)
def item_to_json(assignment):
    """
    Serializes a MenuItemCategoryAssignment to a JSON string safe for
    inline use in Alpine x-on:click / data-item attributes.

    The assignment's override_price is used for display_price when set,
    so promo/happy-hour pricing flows through automatically.

    Usage:
        data-item='{{ assignment|item_to_json }}'
    """
    data = _assignment_to_json_data(assignment)
    json_str = json.dumps(data, ensure_ascii=False)
    # Escape single quotes so they don't break data-item='...'
    json_str = json_str.replace("'", '&#39;')
    return mark_safe(json_str)


# =============================================================================
# SIMPLE TAGS
# =============================================================================


@register.simple_tag
def get_primary_media(obj):
    """
    Returns the primary MediaItem for a MenuItem, or None.

    Looks up the is_primary=True MenuItemImage first; falls back to the
    first image by display_order if none is marked primary.

    Usage:
        {% get_primary_media assignment.menu_item as primary_image %}
        {% if primary_image %}
            <img src="{{ primary_image.file.url }}" alt="{{ primary_image.alt_text }}">
        {% endif %}
    """
    img = _get_item_primary_image(obj)
    return img.media_item if img else None


@register.simple_tag
def get_category_assignments(category):
    """
    Returns active MenuItemCategoryAssignment records for a category,
    with menu_item, subcategory, and media prefetched.

    Item visibility is now controlled entirely by which menu is active
    (role-based switching via get_active_menus()). No per-item filtering
    is applied here.

    Usage:
        {% get_category_assignments category as assignments %}
    """
    from apps.menu.models import (
        MenuItemAddon,
        MenuItemCategoryAssignment,
        MenuItemImage,
        MenuItemVariation,
        available_now_q,
    )

    return (
        MenuItemCategoryAssignment.objects.filter(
            available_now_q('menu_item__', check_days=False),
            category=category,
            is_active=True,
        )
        .select_related(
            'menu_item',
            'subcategory',
        )
        .prefetch_related(
            Prefetch(
                'menu_item__images',
                queryset=MenuItemImage.objects.select_related('media_item').order_by('-is_primary', 'display_order'),
                to_attr='_prefetched_images',
            ),
            Prefetch(
                'menu_item__variations',
                queryset=MenuItemVariation.objects.filter(is_available=True).order_by('order', 'price'),
            ),
            Prefetch(
                'menu_item__addons',
                queryset=MenuItemAddon.objects.filter(is_available=True).order_by('order', 'price'),
            ),
        )
        .order_by('subcategory__order', 'order')
    )


@register.simple_tag
def get_category_option_groups(category):
    """
    Active option groups shown at the end of a category section, in the
    category's order, each with its active choices prefetched as
    `active_choices`. A group shows only if both the group and its link to
    this category are active. Two queries per category.

    Usage (once per category, in menu_sections.html):
        {% get_category_option_groups category as option_groups %}
    """
    from apps.menu.models import OptionChoice, OptionGroup

    return list(
        OptionGroup.objects.filter(
            is_active=True,
            category_links__category=category,
            category_links__is_active=True,
        )
        .order_by('category_links__order', 'name')
        .prefetch_related(
            Prefetch(
                'choices',
                queryset=OptionChoice.objects.filter(is_active=True).order_by('order', 'id'),
                to_attr='active_choices',
            ),
        )
    )


@register.simple_tag
def get_menu_by_role(role):
    """
    Returns the active Menu holding the given role, or None.

    Args:
        role: 'default_food', 'default_drinks', 'event_food', or 'event_drinks'.

    Usage:
        {% get_menu_by_role 'default_food' as food_menu %}
        {% get_menu_by_role 'event_food' as event_food_menu %}
    """
    from apps.menu.models import Menu

    return Menu.objects.filter(role=role, is_active=True).first()


@register.simple_tag
def dietary_legend():
    """[(code, label)] for every dietary code a menu card can show, in card order (_dietary_legend.html)."""
    from apps.menu.models import MenuItem

    return [(code, label) for _, code, label in MenuItem.DIETARY_TAGS]
