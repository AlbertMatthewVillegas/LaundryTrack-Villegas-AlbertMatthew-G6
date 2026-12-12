from django import template

register = template.Library()


@register.filter
def peso(value):
    return f'₱{value:,.2f}'


@register.filter
def kilos(value):
    return f'{value:,.2f} kg'


@register.filter
def days(count):
    if count == 0:
        return 'Today'
    return f'{count} day' if count == 1 else f'{count} days'
