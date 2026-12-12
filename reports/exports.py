import csv

from django.http import HttpResponse
from django.utils import timezone


def csv_response(name, header, rows):
    response = HttpResponse(content_type='text/csv; charset=utf-8')
    response['Content-Disposition'] = f'attachment; filename="{name}-{timezone.localdate()}.csv"'
    response.write('﻿')  # Lets Excel read names such as "Peña" correctly.
    writer = csv.writer(response)
    writer.writerow(header)
    for row in rows:
        writer.writerow([safe_cell(value) for value in row])
    return response


def safe_cell(value):
    """Stop spreadsheet apps from running text such as a customer name as a formula."""
    if isinstance(value, str) and value.startswith(('=', '+', '-', '@', '\t', '\r')):
        return f"'{value}"
    return value


def wants_csv(request):
    return request.GET.get('export') == 'csv'
