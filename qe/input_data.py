"""Satu pintu masuk data baru: sheet Input_Data disortir ke chart masing-masing di memori.
Sheet historis tidak pernah diubah, dan data baru tidak ikut menghitung batas (Phase II)."""
import copy

from .otak import angka, teks

SHEET_INPUT = 'Input_Data'
RENTANG = 'A:P'                       # kolom R dst. berisi panduan, tidak dibaca
KOLOM_STATUS = 'Status_Sistem'
NILAI = [f'Nilai_{i}' for i in range(1, 13)]

# kolom ID di sheet tujuan, awalan ID di hasil, jumlah nilai wajib, rentang masuk akal (penangkap salah titik/koma)
JENIS = {
    'Lebar_XbarR':        ('Subgroup',  'SG',      5,  (100, 400)),
    'Tread_XbarS':        ('Subgroup',  'SG',      12, (1, 20)),
    'RFV_IMR':            ('Observasi', 'Obs',     1,  (0, 500)),
    'Cacat_p':            ('Periode',   'Periode', 1,  None),
    'Cacat_u':            ('Periode',   'Periode', 1,  None),
    'Diameter_Histogram': ('No_Ban',    'Ban',     1,  (300, 1200)),
    'Mooney_BoxPlot':     ('Lot',       'Lot',     2,  (10, 150)),
}


def _kosong(v):
    return v is None or str(v).strip() == ''


def _periksa(jenis, n, sel):
    """Kembalikan (nilai, pesan_error)."""
    if jenis not in JENIS:
        return None, f'Jenis_Chart "{jenis}" tidak dikenal' if jenis else 'Jenis_Chart belum dipilih'
    _, _, wajib, rentang = JENIS[jenis]
    for i, v in enumerate(sel):
        if i < wajib and _kosong(v):
            return None, f'Nilai_{i + 1} kosong (butuh {wajib} nilai)'
        if i >= wajib and not _kosong(v):
            return None, f'Nilai_{i + 1} harus kosong ({jenis} hanya {wajib} nilai)'
    x = [angka(v) for v in sel[:wajib]]
    for i, v in enumerate(x):
        if v != v:
            return None, f'Nilai_{i + 1} bukan angka'
        if rentang and not rentang[0] <= v <= rentang[1]:
            return None, f'Nilai_{i + 1} = {teks(v)} tidak masuk akal, cek titik/koma'
    if jenis in ('Cacat_p', 'Cacat_u'):
        nn, k = angka(n), x[0]
        if not nn > 0 or nn != int(nn):
            return None, 'n_Diperiksa harus bilangan bulat lebih dari 0'
        if k < 0 or k != int(k):
            return None, 'Nilai_1 (jumlah cacat) harus bilangan bulat, minimal 0'
        if jenis == 'Cacat_p' and k > nn:
            return None, 'Ban cacat lebih banyak dari ban yang diperiksa'
        x = [nn, k]
    return x, None


def gabungkan(raw, values):
    """raw = data historis, values = isi Input_Data (baris 1 = header).
    Hasil: (raw gabungan, catatan tiap baris input). raw asli tidak diubah."""
    raw, catatan = copy.deepcopy(raw), []
    if not values:
        return raw, catatan
    header = [str(h).strip() for h in values[0]]
    hilang = [k for k in ['Jenis_Chart', 'n_Diperiksa', KOLOM_STATUS] + NILAI if k not in header]
    if hilang:
        raise ValueError(f'Kolom hilang di {SHEET_INPUT}: {hilang}')
    akhir = {}
    for jenis, (kol, *_ ) in JENIS.items():
        isi = raw.get(jenis) or [[]]
        kepala = [str(h).strip() for h in isi[0]]
        if kol in kepala:
            i = kepala.index(kol)
            nomor = [angka(r[i]) for r in isi[1:] if len(r) > i]
            akhir[jenis] = int(max([v for v in nomor if v == v], default=0))

    for no, r in enumerate(values[1:], start=2):
        d = dict(zip(header, list(r) + [''] * (len(header) - len(r))))
        jenis = str(d['Jenis_Chart']).strip()
        if not jenis and _kosong(d['n_Diperiksa']) and all(_kosong(d[k]) for k in NILAI):
            continue
        x, err = _periksa(jenis, d['n_Diperiksa'], [d[k] for k in NILAI])
        if not err and jenis not in akhir:
            err = f'Sheet {jenis} tidak ditemukan'
        if jenis in akhir:
            akhir[jenis] += 1         # baris error tetap memakai nomor, supaya ID baris lain tidak bergeser
        if err:
            catatan.append({'baris': no, 'sheet': jenis, 'ids': [], 'error': err})
            continue
        nomor = akhir[jenis]
        kepala = [str(h).strip() for h in raw[jenis][0]]
        baru = {JENIS[jenis][0]: nomor, 'Dipakai_Hitung_Batas': 'Tidak', 'Alasan_Dikeluarkan': 'Data produksi baru'}
        id_ = f'{JENIS[jenis][1]}{nomor}'
        ids = [id_]
        if jenis in ('Lebar_XbarR', 'Tread_XbarS'):
            baru.update({f'X{i + 1}': v for i, v in enumerate(x)})
        elif jenis == 'RFV_IMR':
            baru['RFV_N'] = x[0]
        elif jenis == 'Cacat_p':
            baru.update(Ban_Diperiksa=x[0], Ban_Cacat=x[1])
        elif jenis == 'Cacat_u':
            baru.update(Ban_Dicek=x[0], Jumlah_Cacat=x[1])
        elif jenis == 'Diameter_Histogram':
            baru['Diameter_mm'] = x[0]
        elif jenis == 'Mooney_BoxPlot':
            pemasok = [k for k in kepala if k.startswith('Supplier_')][:2]
            baru.update(zip(pemasok, x))
            ids = [f"{id_} {k.replace('_MU', '').replace('_', ' ')}" for k in pemasok]
        raw[jenis].append([baru.get(k, '') for k in kepala])
        catatan.append({'baris': no, 'sheet': jenis, 'ids': ids, 'error': None})
    return raw, catatan


def teks_status(catatan, status_batch, jumlah_baris):
    """Isi kolom Status_Sistem untuk baris 2 sampai jumlah_baris."""
    st = {(r.Sheet, r.ID): r.Status for r in status_batch.itertuples()}
    hasil = [''] * max(0, jumlah_baris - 1)
    for c in catatan:
        if c['error']:
            hasil[c['baris'] - 2] = 'Error: ' + c['error']
        else:
            hasil[c['baris'] - 2] = ' · '.join(f"{i}: {st.get((c['sheet'], i), '?')}" for i in c['ids'])
    return hasil
