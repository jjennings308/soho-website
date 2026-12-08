"""
Opening hours, read from the OpeningHours table (one row per weekday).

Everything that shows hours goes through OpeningWeek so the footer, the About
page, the JSON-LD and the social page's "Open now" line always agree. Templates
get it as `opening_hours` from the context processor of the same name.
"""

import json
from dataclasses import dataclass

from django.utils import timezone
from django.utils.functional import cached_property
from django.utils.safestring import mark_safe

DAY_NAMES = ['Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday', 'Sunday']
# Display order: the week starts on Sunday, so Sunday – Thursday reads as one run.
DISPLAY_ORDER = [6, 0, 1, 2, 3, 4, 5]


def format_time(t):
    """11:00 → '11 AM', 23:30 → '11:30 PM', 00:00 → '12 AM'."""
    hour = t.hour % 12 or 12
    suffix = 'AM' if t.hour < 12 else 'PM'
    if t.minute:
        return f'{hour}:{t.minute:02d} {suffix}'
    return f'{hour} {suffix}'


def _days_label(days):
    names = [DAY_NAMES[d] for d in days]
    if len(names) == 1:
        return names[0]
    if len(names) == 2:
        return f'{names[0]} & {names[1]}'
    return f'{names[0]} – {names[-1]}'


@dataclass(frozen=True)
class Status:
    is_open: bool
    time: object = None  # closing time when open, next opening time when closed
    day: str = ''  # '' (today), 'tomorrow' or a weekday name — when closed

    @property
    def text(self):
        if self.is_open:
            return f'Open now · until {format_time(self.time)}'
        if self.time is None:
            return 'Closed'
        when = f'{self.day} {format_time(self.time)}' if self.day else format_time(self.time)
        return f'Closed · opens {when}'


class OpeningWeek:
    def __init__(self, rows, note=''):
        self.by_day = {row.weekday: row for row in rows}
        self.note = note  # SiteSettings.hours_note: the kitchen and late-events note under the hours

    @classmethod
    def load(cls):
        from .models import OpeningHours, SiteSettings

        return cls(OpeningHours.objects.all(), SiteSettings.load().hours_note)

    @cached_property
    def note_lines(self):
        """The note under the hours, one entry per non-blank line."""
        return [line.strip() for line in self.note.splitlines() if line.strip()]

    @staticmethod
    def _key(row):
        return (True, None, None) if row.is_closed else (False, row.opens, row.closes)

    @staticmethod
    def _is_open_day(row):
        return row is not None and not row.is_closed and row.opens is not None and row.closes is not None

    @cached_property
    def lines(self):
        """[(days, hours)] for display, neighbouring days with the same hours grouped."""
        runs = []
        for day in DISPLAY_ORDER:
            row = self.by_day.get(day)
            if row is None:
                continue
            if (
                runs
                and runs[-1][0] == self._key(row)
                and runs[-1][1][-1] == DISPLAY_ORDER[DISPLAY_ORDER.index(day) - 1]
            ):
                runs[-1][1].append(day)
            else:
                runs.append((self._key(row), [day]))
        lines = []
        for (closed, opens, closes), days in runs:
            hours = 'Closed' if closed else f'{format_time(opens)} – {format_time(closes)}'
            lines.append((_days_label(days), hours))
        return lines

    @cached_property
    def schema(self):
        """The JSON-LD openingHoursSpecification list; closed days are left out."""
        groups = {}
        for day in range(7):
            row = self.by_day.get(day)
            if self._is_open_day(row):
                groups.setdefault((row.opens, row.closes), []).append(DAY_NAMES[day])
        return [
            {
                '@type': 'OpeningHoursSpecification',
                'dayOfWeek': days,
                'opens': opens.strftime('%H:%M'),
                'closes': closes.strftime('%H:%M'),
            }
            for (opens, closes), days in groups.items()
        ]

    @property
    def schema_json(self):
        text = json.dumps(self.schema)
        # Safe inside a <script> element.
        text = text.replace('<', '\\u003c').replace('>', '\\u003e').replace('&', '\\u0026')
        return mark_safe(text)

    def status(self, now=None):
        """Open or closed right now (Eastern time), with when it closes or next opens."""
        now = timezone.localtime(now)
        today, t = now.weekday(), now.time()

        yesterday = self.by_day.get((today - 1) % 7)
        if self._is_open_day(yesterday) and yesterday.overnight and t < yesterday.closes:
            return Status(True, yesterday.closes)

        row = self.by_day.get(today)
        if self._is_open_day(row):
            if row.opens <= t and (row.overnight or t < row.closes):
                return Status(True, row.closes)
            if t < row.opens:
                return Status(False, row.opens)

        for ahead in range(1, 8):
            row = self.by_day.get((today + ahead) % 7)
            if self._is_open_day(row):
                day = 'tomorrow' if ahead == 1 else DAY_NAMES[(today + ahead) % 7]
                return Status(False, row.opens, day)
        return Status(False)
