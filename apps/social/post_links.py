"""
Check and clean a social media post link that staff paste in (docs/plans/social-posts.md).

parse_post_url() works from the text alone, with no network call, so a short or share link (which only says where
the post is after it is opened) is refused with a hint to copy the address bar instead.
"""

import re
from dataclasses import dataclass
from urllib.parse import parse_qs, urlsplit

from django.core.exceptions import ValidationError

COPY_HINT = 'Open the post and copy the link from the address bar.'

# Hosts whose links only point at a post once opened.
SHORT_LINK_HOSTS = {'vm.tiktok.com', 'vt.tiktok.com', 't.co', 'fb.watch', 'instagr.am', 'fb.me'}

POST = 'post'
VIDEO = 'video'


@dataclass(frozen=True)
class ParsedPost:
    platform: str  # SocialChannel.Platform value: instagram, facebook, tiktok, x
    url: str  # canonical link, stored and used by the embeds
    post_id: str
    kind: str = POST  # Facebook only: post or video


def _host(netloc):
    host = netloc.lower().split(':')[0]
    for prefix in ('www.', 'm.', 'mobile.', 'web.'):
        if host.startswith(prefix):
            host = host[len(prefix) :]
    return host


def _instagram(path, query):
    match = re.match(r'^/(?:[\w.]+/)?(p|reel|reels|tv)/([\w-]+)/?$', path)
    if not match:
        return None
    kind, post_id = match.groups()
    kind = 'reel' if kind == 'reels' else kind
    return ParsedPost('instagram', f'https://www.instagram.com/{kind}/{post_id}/', post_id)


def _facebook(path, query):
    if path.startswith('/share/'):
        raise ValidationError(f'That is a Facebook share link. {COPY_HINT}')
    match = re.match(r'^/([\w.-]+)/posts/([\w-]+)/?$', path)
    if match:
        page, post_id = match.groups()
        return ParsedPost('facebook', f'https://www.facebook.com/{page}/posts/{post_id}', post_id)
    match = re.match(r'^/([\w.-]+)/videos/(?:[\w.-]+/)?(\d+)/?$', path)
    if match:
        page, post_id = match.groups()
        return ParsedPost('facebook', f'https://www.facebook.com/{page}/videos/{post_id}', post_id, VIDEO)
    match = re.match(r'^/reel/(\d+)/?$', path)
    if match:
        post_id = match.group(1)
        return ParsedPost('facebook', f'https://www.facebook.com/reel/{post_id}', post_id, VIDEO)
    if path.rstrip('/') == '/watch' and query.get('v'):
        post_id = query['v'][0]
        if post_id.isdigit():
            return ParsedPost('facebook', f'https://www.facebook.com/watch/?v={post_id}', post_id, VIDEO)
    if path == '/permalink.php' and query.get('story_fbid') and query.get('id'):
        story, page = query['story_fbid'][0], query['id'][0]
        url = f'https://www.facebook.com/permalink.php?story_fbid={story}&id={page}'
        return ParsedPost('facebook', url, story)
    if path.rstrip('/') == '/photo' and query.get('fbid'):
        post_id = query['fbid'][0]
        if post_id.isdigit():
            return ParsedPost('facebook', f'https://www.facebook.com/photo/?fbid={post_id}', post_id)
    return None


def _tiktok(path, query):
    match = re.match(r'^/(@[\w.-]+)/video/(\d+)/?$', path)
    if not match:
        return None
    user, post_id = match.groups()
    return ParsedPost('tiktok', f'https://www.tiktok.com/{user}/video/{post_id}', post_id)


def _x(path, query):
    match = re.match(r'^/(\w+)/status(?:es)?/(\d+)/?$', path)
    if not match:
        return None
    user, post_id = match.groups()
    return ParsedPost('x', f'https://x.com/{user}/status/{post_id}', post_id)


PARSERS = {
    'instagram.com': ('Instagram', _instagram),
    'facebook.com': ('Facebook', _facebook),
    'tiktok.com': ('TikTok', _tiktok),
    'x.com': ('X', _x),
    'twitter.com': ('X', _x),
}


def parse_post_url(text):
    """Return a ParsedPost for a pasted post link, or raise ValidationError saying what's wrong."""
    text = (text or '').strip()
    if not text:
        raise ValidationError('Paste a link to a post.')
    if '://' not in text:
        text = f'https://{text}'
    parts = urlsplit(text)
    if parts.scheme not in ('http', 'https') or not parts.netloc:
        raise ValidationError('That is not a web link.')
    host = _host(parts.netloc)
    if host in SHORT_LINK_HOSTS:
        raise ValidationError(f'That is a short link. {COPY_HINT}')
    if host not in PARSERS:
        raise ValidationError('Only Instagram, Facebook, TikTok and X posts can be added.')
    name, parser = PARSERS[host]
    parsed = parser(parts.path, parse_qs(parts.query))
    if parsed is None:
        raise ValidationError(f'That is not a link to a single {name} post. {COPY_HINT}')
    return parsed
