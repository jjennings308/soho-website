"""
Three alternative social pages for the client to compare (docs/plans/social-app.md,
Phase 2). Each view passes the channels and quick links; the page layout
depends on them, so the view owns that data.
"""

from django.utils import timezone
from django.views.generic import TemplateView

from apps.events.models import EventDay

from .models import QuickLink, SocialChannel

# Placeholder posts until the Instagram feed sync is built (a later phase).
WALL_POSTS = [
    ('Cocktail', 'New winter old fashioned'),
    ('Dish', 'Tonight’s feature'),
    ('Bar', 'Game day on the North Shore'),
    ('Team', 'Meet the kitchen'),
    ('Dish', 'Weekend brunch'),
    ('Room', 'Private dining room'),
    ('Cocktail', 'Happy hour pours'),
    ('Event', 'Live music Friday'),
]

FEED_POSTS = [
    ('Dish photo', 'Instagram', '2h', 'Tonight’s feature'),
    ('Cocktail video', 'TikTok', '1d', 'How we build the house old fashioned'),
    ('Event photo', 'Facebook', '2d', 'Holiday hours are posted'),
    ('Bar photo', 'Instagram', '3d', 'Game day crowd'),
    ('Team photo', 'Instagram', '4d', 'Meet the kitchen'),
    ('Room photo', 'Facebook', '5d', 'Book the private room for the holidays'),
]

HASHTAG = '#[SoHoPGH]'

# A real post from @sohopittsburgh, shown with Instagram's embed as the sample of what the feed
# will look like. Replaced by the newest synced post once the Instagram feed sync is built.
FEATURED_POST_URL = 'https://www.instagram.com/p/Dgf2aa6DX22/'


class ConceptView(TemplateView):
    concept = None  # 'a', 'b' or 'c'

    def get_template_names(self):
        return [f'social/concept_{self.concept}.html']

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        channels = list(SocialChannel.objects.active())
        by_platform = {}
        for channel in channels:
            by_platform.setdefault(channel.platform, channel)
        context.update(
            {
                'channels': channels,
                'quick_links': QuickLink.objects.active(),
                'instagram': by_platform.get('instagram'),
                'facebook': by_platform.get('facebook'),
                'google': by_platform.get('google'),
                'hashtag': HASHTAG,
                'featured_post_url': FEATURED_POST_URL,
            }
        )
        return context


class ConceptAView(ConceptView):
    concept = 'a'

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['posts'] = [{'label': label, 'caption': caption} for label, caption in WALL_POSTS[:4]]
        return context


class ConceptBView(ConceptView):
    concept = 'b'


class ConceptCView(ConceptView):
    concept = 'c'

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['events'] = EventDay.objects.filter(is_active=True, date__gte=timezone.localdate()).order_by(
            'date', 'game_time'
        )[:3]
        context['posts'] = [
            {'label': label, 'source': source, 'when': when, 'caption': caption}
            for label, source, when, caption in FEED_POSTS[1:]
        ]
        return context
