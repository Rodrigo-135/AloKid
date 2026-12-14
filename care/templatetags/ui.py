from django import template
from django.templatetags.static import static
from django.utils.html import format_html

register = template.Library()


@register.filter
def clp(number):
    return f"${int(number):,}".replace(",", ".")


@register.simple_tag
def icon(name):
    return format_html(
        '<svg class="icon" aria-hidden="true" width="20" height="20" fill="none" '
        'stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">'
        '<use href="{}#{}"></use></svg>', static("care/vendor/icons.svg"), name,
    )
