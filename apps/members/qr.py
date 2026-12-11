"""QR codes for sign-up sources: <SITE_URL>/subscribe/?src=<slug>, as SVG (for print) or PNG."""

import io

import segno
from django.conf import settings
from django.http import HttpResponse

QR_FORMATS = {'svg': 'image/svg+xml', 'png': 'image/png'}


def subscribe_url(slug):
    return f'{settings.SITE_URL}/subscribe/?src={slug}'


def qr_response(slug, fmt):
    # Error level M survives a smudged table card; a 4-module quiet zone is what scanners expect.
    code = segno.make(subscribe_url(slug), error='m')
    buffer = io.BytesIO()
    code.save(buffer, kind=fmt, scale=10, border=4)
    response = HttpResponse(buffer.getvalue(), content_type=QR_FORMATS[fmt])
    response['Content-Disposition'] = f'attachment; filename="soho-subscribe-{slug}.{fmt}"'
    return response
