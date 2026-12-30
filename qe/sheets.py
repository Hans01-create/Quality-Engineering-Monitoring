"""Baca dan tulis Google Sheets lewat service account."""
import json

import gspread

from .otak import SHEET_ATURAN, SHEET_DATA, SHEET_OUTPUT, nilai_sel

def sambungkan(kredensial_json, sheet_id):
    return gspread.service_account_from_dict(json.loads(kredensial_json)).open_by_key(sheet_id.strip())

# ==== Baca dari & tulis ke Google Sheets ====
WARNA = {'Merah': (0.99, 0.80, 0.80), 'Kuning': (1.0, 0.95, 0.70), 'Hijau': (0.82, 0.94, 0.85)}

def baca_dari_sheets(sh, nama_sheet):
    """Satu request untuk beberapa sheet. Angka dibaca mentah (aman untuk format Indonesia)."""
    resp = sh.values_batch_get([f"'{n}'" for n in nama_sheet], params={'valueRenderOption': 'UNFORMATTED_VALUE'})
    return {n: vr.get('values', []) for n, vr in zip(nama_sheet, resp['valueRanges'])}

def baca_dataset(sh, awalan=''):
    """Baca aturan (Standar_AI, Konstanta) + sheet data dengan awalan tertentu.
    Hasilnya memakai nama dasar (Lebar_XbarR, dst.), jadi otak AI tidak perlu tahu datasetnya.
    Kembalikan None kalau dataset itu belum punya sheet data sama sekali."""
    ada = {w.title for w in sh.worksheets()}
    kurang = [n for n in SHEET_ATURAN if n not in ada]
    if kurang:
        raise ValueError(f'Sheet aturan tidak ditemukan: {kurang}')
    data = [n for n in SHEET_DATA if n not in SHEET_ATURAN and awalan + n in ada]
    if not data:
        return None
    raw = baca_dari_sheets(sh, SHEET_ATURAN + [awalan + n for n in data])
    return {n: raw[n if n in SHEET_ATURAN else awalan + n] for n in SHEET_ATURAN + data}

def warnai_kolom_label(sh, ws, df):
    kolom = [i for i, c in enumerate(df.columns) if c in ('Label', 'Status', 'Label_AI', 'Seharusnya')]
    req = []
    for col in kolom:
        for teks_, (r, g, b) in WARNA.items():
            req.append({'addConditionalFormatRule': {'index': 0, 'rule': {
                'ranges': [{'sheetId': ws.id, 'startRowIndex': 1, 'startColumnIndex': col, 'endColumnIndex': col + 1}],
                'booleanRule': {'condition': {'type': 'TEXT_EQ', 'values': [{'userEnteredValue': teks_}]},
                                'format': {'backgroundColor': {'red': r, 'green': g, 'blue': b}}}}}})
    if req:
        sh.batch_update({'requests': req})

def _kolom(n):
    h = ''
    while n:
        n, r = divmod(n - 1, 26)
        h = chr(65 + r) + h
    return h

def tulis_sheet(sh, nama, df):
    """Timpa isi sheet, lalu bersihkan sisa baris lama. Tidak dikosongkan dulu supaya dashboard tidak sempat blank."""
    data = [list(df.columns)] + [[nilai_sel(v) for v in row] for row in df.itertuples(index=False)]
    baru = False
    try:
        ws = sh.worksheet(nama)
    except gspread.WorksheetNotFound:
        ws = sh.add_worksheet(title=nama, rows=len(data) + 50, cols=len(df.columns) + 2)
        baru = True
    if ws.row_count < len(data):
        ws.add_rows(len(data) - ws.row_count + 50)
    if ws.col_count < len(df.columns):
        ws.add_cols(len(df.columns) - ws.col_count)
    ws.update(values=data, range_name='A1', value_input_option='RAW')
    if not baru and ws.row_count > len(data):
        ws.batch_clear([f'A{len(data) + 1}:{_kolom(ws.col_count)}{ws.row_count}'])
    if baru:
        ws.freeze(rows=1)
        warnai_kolom_label(sh, ws, df)

def tulis_ke_sheets(sh, out, awalan=''):
    """Info_Update ditulis paling akhir: sidik jarinya baru tersimpan kalau sheet lain sudah selesai."""
    for nama in SHEET_OUTPUT:
        tulis_sheet(sh, awalan + nama, out[nama])
