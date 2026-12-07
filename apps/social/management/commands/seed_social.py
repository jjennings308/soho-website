"""
Create the starting social channels and link-in-bio quick links, and the first social post when the post list is empty.

Safe to re-run: records are matched on platform + label (channels) and label
(quick links) and are never overwritten, so edits made in the admin stay.

Channel links come from Site Settings where they are filled in. A channel with
no link there gets an obviously fake REPLACE_ME address and starts switched off
(is_active = False) until someone enters the real one in the admin.
"""

from urllib.parse import urlparse

from django.core.management.base import BaseCommand
from django.urls import reverse

from apps.core.models import SiteSettings
from apps.social.models import QuickLink, SocialChannel, SocialPost
from apps.social.post_links import parse_post_url


def handle_from_url(url):
    """https://www.instagram.com/sohopittsburgh/ → '@sohopittsburgh'."""
    parts = [p for p in urlparse(url).path.split('/') if p]
    if not parts:
        return ''
    name = parts[0]
    return name if name.startswith('@') else f'@{name}'


def channel_specs(site):
    name = site.restaurant_name
    return [
        {
            'platform': 'instagram',
            'label': 'Instagram',
            'source': site.instagram_url,
            'placeholder': 'https://www.instagram.com/REPLACE_ME/',
            'blurb': 'Plates, pours and the dining room at golden hour. Daily stories with tonight’s features.',
            'cta_label': 'Follow on Instagram',
        },
        {
            'platform': 'facebook',
            'label': 'Facebook',
            'source': site.facebook_url,
            'placeholder': 'https://www.facebook.com/REPLACE_ME/',
            'blurb': 'Event listings, holiday hours, private-party announcements and community news.',
            'cta_label': 'Like our Page',
        },
        {
            'platform': 'tiktok',
            'label': 'TikTok',
            'source': '',
            'placeholder': 'https://www.tiktok.com/@REPLACE_ME',
            'blurb': 'Behind the bar: cocktail builds, kitchen moments and game-day energy.',
            'cta_label': 'Watch on TikTok',
        },
        {
            'platform': 'google',
            'label': 'Google',
            'source': site.google_review_url or site.map_directions_url,
            'placeholder': 'https://maps.google.com/?q=REPLACE_ME',
            'handle': name,
            'blurb': 'Directions, hours and guest reviews. Tell us how we did.',
            'cta_label': 'Review us on Google',
        },
        {
            'platform': 'yelp',
            'label': 'Yelp',
            'source': site.yelp_url,
            'placeholder': 'https://www.yelp.com/biz/REPLACE_ME',
            'handle': name,
            'blurb': 'Guest reviews and photos. Tell us how we did.',
            'cta_label': 'Review us on Yelp',
        },
        {
            'platform': 'x',
            'label': 'X',
            'source': site.twitter_url,
            'placeholder': 'https://x.com/REPLACE_ME',
            'blurb': 'News and updates from the North Shore.',
            'cta_label': 'Follow on X',
        },
    ]


# The real @sohopittsburgh post the concept pages showed before the list existed (docs/plans/social-posts.md).
FIRST_POST_URL = 'https://www.instagram.com/p/Dgf2aa6DX22/'


def quick_link_specs(site):
    return [
        {'label': 'Reserve a Table', 'url': site.reservations_url or '#', 'is_primary': True},
        {'label': 'Tonight’s Specials', 'url': reverse('menu:weekly_specials'), 'note': 'Updated daily'},
        {'label': 'Full Menu', 'url': reverse('menu:full')},
        {'label': 'Happy Hour', 'url': '#', 'note': '[Mon–Fri 4–6]'},
        {'label': 'Order Delivery', 'url': reverse('core:online_delivery')},
        {'label': 'Upcoming Events', 'url': reverse('events:calendar')},
        {'label': 'Directions & Parking', 'url': reverse('core:about') + '#contact'},
    ]


class Command(BaseCommand):
    help = 'Create the starting social channels and quick links (safe to re-run; never overwrites).'

    def handle(self, *args, **options):
        site = SiteSettings.load()

        for order, spec in enumerate(channel_specs(site), start=1):
            source = spec.pop('source')
            placeholder = spec.pop('placeholder')
            url = source or placeholder
            handle = spec.pop('handle', '') or (handle_from_url(url) if source else '@REPLACE_ME')
            channel, created = SocialChannel.objects.get_or_create(
                platform=spec['platform'],
                label=spec['label'],
                defaults={**spec, 'url': url, 'handle': handle, 'order': order, 'is_active': bool(source)},
            )
            self.report('Channel', channel, created, '' if source else ' (placeholder link — switched off)')

        for order, spec in enumerate(quick_link_specs(site)):
            link, created = QuickLink.objects.get_or_create(
                label=spec['label'],
                defaults={**spec, 'order': order},
            )
            self.report('Quick link', link, created, ' (no page yet — link is #)' if link.url == '#' else '')

        # Only into an empty list, so a post staff removed doesn't come back on a re-run.
        if not SocialPost.objects.exists():
            parsed = parse_post_url(FIRST_POST_URL)
            post = SocialPost.objects.create(
                url=parsed.url, platform=parsed.platform, post_id=parsed.post_id, kind=parsed.kind
            )
            self.report('Social post', post, True, '')

        self.stdout.write(
            self.style.SUCCESS(
                f'{SocialChannel.objects.count()} channels, {QuickLink.objects.count()} quick links, '
                f'{SocialPost.objects.count()} social posts.'
            )
        )

    def report(self, kind, obj, created, extra):
        state = 'created' if created else 'already there, left as is'
        self.stdout.write(f'{kind} {obj}: {state}{extra if created else ""}')
