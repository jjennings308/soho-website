"""
Plain-text editing of a content slot's active block, for staff portal fields that edit one piece of copy (e.g. the
raw food disclaimer, slot menu_footer, on the Settings page — James 2026-12-07).

The block body is rich text (HTML). Staff edit it as plain text: one paragraph per line.
"""

import html

from django.db import transaction
from django.utils.html import escape, strip_tags

from apps.content.models import ContentBlock, ContentSlot


def slot_text(slug):
    """The slot's active block as plain text, one paragraph per line; '' if there is none."""
    slot = ContentSlot.objects.filter(slug=slug).first()
    block = slot.get_active_block() if slot else None
    if block is None or not block.body:
        return ''
    paragraphs = block.body.replace('</p>', '\n').replace('<br>', '\n').replace('<br/>', '\n').replace('<br />', '\n')
    return '\n'.join(line.strip() for line in html.unescape(strip_tags(paragraphs)).splitlines() if line.strip())


@transaction.atomic
def set_slot_text(slug, label, text):
    """Save plain text as the slot's active block: one <p> per non-blank line. Creates the slot and block if missing;
    otherwise updates the active block in place (its dates and days are kept)."""
    slot, _ = ContentSlot.objects.get_or_create(slug=slug, defaults={'label': label})
    body = ''.join(f'<p>{escape(line.strip())}</p>' for line in text.splitlines() if line.strip())
    block = slot.get_active_block()
    if block is None:
        block = ContentBlock(slot=slot, label='Staff portal', is_active=True)
    block.body = body
    block.save()
    return block
