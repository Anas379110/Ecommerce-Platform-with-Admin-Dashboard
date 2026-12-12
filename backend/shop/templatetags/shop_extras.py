from django import template

register = template.Library()


@register.filter
def major_price(minor_units):
    """18900 -> '189.00'; prices are stored in minor units server-side."""
    try:
        return f'{int(minor_units) / 100:.2f}'
    except (TypeError, ValueError):
        return ''


@register.simple_tag(takes_context=True)
def absolute_uri(context, path):
    """Absolute URL for a local path, for Open Graph tags."""
    return context['request'].build_absolute_uri(path)
