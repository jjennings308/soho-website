def get_active_menus() -> dict:
    """
    Returns the correct food and drink menus based on current event mode.
    Always returns a dict — values may be None if no menu holds that role.
    Templates must handle None gracefully.

    Usage in views::

        menus = get_active_menus()
        context['food_menu']  = menus['food']
        context['drink_menu'] = menus['drinks']
        context['event_mode'] = menus['event_mode']
    """
    from apps.events.models import EventDay
    from apps.menu.models import Menu

    event_mode = EventDay.get_current_menu_mode() == 'limited'

    food_role = 'event_food' if event_mode else 'default_food'
    drinks_role = 'event_drinks' if event_mode else 'default_drinks'

    return {
        'food': Menu.objects.filter(role=food_role).first(),
        'drinks': Menu.objects.filter(role=drinks_role).first(),
        'event_mode': event_mode,
    }


def shown_categories(*menus):
    """
    The categories a menu page shows, in page order, for the category bar at its top (James 2026-12-07).
    Same rule as menu/partials/menu_sections.html: a category shows if it has an item placed and available
    (get_category_assignments) or an active option group (get_category_option_groups). Keep the two in step.
    None menus are skipped, so pass food then drinks for the full menu. A category with no public name
    (display_name blank) has no heading on the page, so it has no link either.
    """
    from apps.menu.models import MenuItemCategoryAssignment, OptionGroup, available_now_q

    categories = []
    for menu in menus:
        if menu is None:
            continue
        for assignment in menu.menu_category_assignments.select_related('category'):
            category = assignment.category
            if not category.display_name:
                continue
            has_items = MenuItemCategoryAssignment.objects.filter(
                available_now_q('menu_item__', check_days=False), category=category, is_active=True
            ).exists()
            is_shown = (
                has_items
                or OptionGroup.objects.filter(
                    is_active=True, category_links__category=category, category_links__is_active=True
                ).exists()
            )
            if is_shown:
                categories.append(category)
    return categories
