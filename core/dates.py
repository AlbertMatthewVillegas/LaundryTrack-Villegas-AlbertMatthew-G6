"""Date range filtering shared by the order list and the reports."""
from django import forms


class DateInput(forms.DateInput):
    input_type = 'date'

    def __init__(self, **kwargs):
        super().__init__(format='%Y-%m-%d', **kwargs)


class DateRangeForm(forms.Form):
    date_from = forms.DateField(label='From', required=False, widget=DateInput())
    date_to = forms.DateField(label='To', required=False, widget=DateInput())

    def clean(self):
        cleaned = super().clean()
        start, end = cleaned.get('date_from'), cleaned.get('date_to')
        if start and end and start > end:
            self.add_error('date_to', 'The end date is before the start date.')
        return cleaned


def filter_dates(queryset, field, start, end):
    if start:
        queryset = queryset.filter(**{f'{field}__date__gte': start})
    if end:
        queryset = queryset.filter(**{f'{field}__date__lte': end})
    return queryset
