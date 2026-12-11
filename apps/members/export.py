"""
Newsletter subscriber export: who can get a newsletter, and what they asked to hear about.

One row per confirmed, still-subscribed member (the people `audience()` starts from). Columns: name, email, then one
column per active interest holding Y (ticked), N (ticked others but not this) or blank (ticked nothing, so they get
every newsletter). Then `source`, the sign-up source's link name (blank if unknown). Hidden interests get no
column. UTF-8 with a BOM so Excel opens it cleanly (AGENTS.md CSV rules).
Shared by the staff portal download and the `export_members` command.
"""

import csv
import io

from apps.members.models import Interest, SoHoMember

# A cell starting with one of these is read as a formula by Excel and Sheets; a leading quote makes it plain text.
FORMULA_STARTS = ('=', '+', '-', '@', '\t', '\r')


def _plain(text):
    return f"'{text}" if text.startswith(FORMULA_STARTS) else text


def export_csv():
    interests = list(Interest.objects.filter(is_active=True))
    members = (
        SoHoMember.objects.filter(is_active=True, is_email_subscribed=True)
        .select_related('source')
        .prefetch_related('interests')
        .order_by('email')
    )
    out = io.StringIO()
    out.write('﻿')
    writer = csv.writer(out)
    writer.writerow(['name', 'email', *[_plain(i.name) for i in interests], 'source'])
    for member in members:
        ticked = {i.pk for i in member.interests.all()}  # prefetched: no query per member
        marks = ['' if not ticked else ('Y' if i.pk in ticked else 'N') for i in interests]
        writer.writerow(
            [
                _plain(f'{member.first_name} {member.last_name}'.strip()),
                _plain(member.email),
                *marks,
                member.source.slug if member.source else '',
            ]
        )
    return out.getvalue()
