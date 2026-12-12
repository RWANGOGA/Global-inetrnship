"""CSV writer that neutralises spreadsheet formula injection.

Exports contain text typed by students and employers (names, statements,
titles). Excel and Google Sheets execute a cell that starts with ``=``, ``+``,
``-``, ``@``, tab or carriage return, so an applicant named ``=HYPERLINK(...)``
could run a formula on the administrator's machine. Such cells are prefixed
with an apostrophe, which spreadsheets display as plain text.
"""
import csv

_TRIGGERS = ("=", "+", "-", "@", "\t", "\r")


def _clean(value):
    if isinstance(value, str) and value.startswith(_TRIGGERS):
        # Plain negative numbers stay numbers.
        try:
            float(value)
            return value
        except ValueError:
            return "'" + value
    return value


class _SafeWriter:
    def __init__(self, stream, **kwargs):
        self._writer = csv.writer(stream, **kwargs)

    def writerow(self, row):
        return self._writer.writerow([_clean(v) for v in row])

    def writerows(self, rows):
        for row in rows:
            self.writerow(row)


def safe_csv_writer(stream, **kwargs) -> _SafeWriter:
    return _SafeWriter(stream, **kwargs)
