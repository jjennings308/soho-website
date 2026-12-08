from django import template

register = template.Library()


@register.simple_tag(takes_context=True)
def restaurant_json_ld(context):
    """The schema.org Restaurant JSON for base.html, with absolute links from SITE_URL."""
    from apps.core.structured_data import restaurant_data, script_json

    return script_json(restaurant_data(context.get('site_settings'), context.get('opening_hours')))
