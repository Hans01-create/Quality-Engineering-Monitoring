"""Tiruan Google Sheets di memori, supaya tes tidak butuh internet."""
import re

import gspread


def _kol(h):
    n = 0
    for c in h:
        n = n * 26 + ord(c) - 64
    return n


class WS:
    def __init__(self, title, data, id_=1):
        self.title, self.data, self.id = title, [list(r) for r in data], id_
        self.row_count, self.col_count = max(1000, len(data)), 26

    def update(self, values, range_name='A1', value_input_option='RAW'):
        h, b = re.match(r'([A-Z]+)(\d+)', range_name).groups()
        r0, c0 = int(b) - 1, _kol(h) - 1
        for i, row in enumerate(values):
            while len(self.data) <= r0 + i: self.data.append([])
            t = self.data[r0 + i]
            t += [''] * (c0 + len(row) - len(t))
            t[c0:c0 + len(row)] = row

    def batch_clear(self, ranges):
        for r in ranges:
            del self.data[int(re.match(r'[A-Z]+(\d+)', r).group(1)) - 1:]

    def append_rows(self, rows, value_input_option='RAW'): self.data += [list(r) for r in rows]
    def get_all_values(self): return [[str(c) for c in r] for r in self.data]
    def freeze(self, rows): pass
    def add_rows(self, n): self.row_count += n
    def add_cols(self, n): self.col_count += n


class Spreadsheet:
    def __init__(self, isi): self.ws = {k: WS(k, v) for k, v in isi.items()}
    def worksheets(self): return list(self.ws.values())
    def batch_update(self, _): pass

    def worksheet(self, n):
        if n not in self.ws: raise gspread.WorksheetNotFound(n)
        return self.ws[n]

    def add_worksheet(self, title, rows, cols):
        self.ws[title] = WS(title, []); return self.ws[title]

    def values_batch_get(self, ranges, params=None):
        return {'valueRanges': [{'values': [list(r) for r in self.ws[r_.strip("'")].data]} for r_ in ranges]}

    def values_get(self, r, params=None):
        return {'values': [list(x)[:16] for x in self.ws[r.split('!')[0]].data]}
