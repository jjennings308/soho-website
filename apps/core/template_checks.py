"""Checks that keep colours out of page templates (AGENTS.md, Templates and design system; plans S6 and S6b).

Used by the staff portal's and the public site's template tests. Colours belong in static/src/input.css (classes
and tokens) and, when they come from a record, in component templates.
"""

import re

# style="…" but not Alpine's :style="…" (checked separately).
STYLE_ATTR = re.compile(r'(?<![:\w-])style="([^"]*)"', re.S)
ALPINE_STYLE = re.compile(r'(?::style|x-bind:style)="([^"]*)"', re.S)
# A colour declaration or value. "transition: color 0.15s" names a property, so it is allowed.
COLOUR = re.compile(
    r'(?<![\w-])(?:color|background(?:-color)?|border(?:-[a-z]+)?-color|accent-color|fill|stroke)\s*:'
    r'|var\(--color-|#[0-9a-fA-F]{3,8}\b|\b(?:rgba?|hsla?)\(',
    re.I,
)
# Inline handlers that restyle an element on hover (use :hover in CSS).
HOVER_HANDLER = re.compile(r'\bonmouse(?:over|out|enter|leave)="[^"]*\.style\.(?:color|background|borderColor)', re.I)


def colour_problems(text):
    """(line, what) for each <style> block, inline colour or inline colour hover in a template's text."""
    problems = []
    for match in re.finditer(r'<style\b', text):
        problems.append((text.count('\n', 0, match.start()) + 1, '<style> block'))
    for pattern in (STYLE_ATTR, ALPINE_STYLE):
        for match in pattern.finditer(text):
            if COLOUR.search(match.group(1)):
                problems.append((text.count('\n', 0, match.start()) + 1, ' '.join(match.group(1).split())[:120]))
    for match in HOVER_HANDLER.finditer(text):
        problems.append((text.count('\n', 0, match.start()) + 1, 'hover handler that sets a colour'))
    return sorted(problems)
