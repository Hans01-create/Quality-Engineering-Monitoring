"""Otak SPC: baca aturan Standar_AI, beri label Hijau/Kuning/Merah, rangkum.
Fungsi murni tanpa koneksi internet, jadi bisa dites sendiri."""
# ==== Alat bantu: baca angka, ubah tabel, format teks ====
import re, json, time, hashlib, unicodedata
from datetime import datetime, timezone, timedelta
import numpy as np
import pandas as pd

WIB = timezone(timedelta(hours=7))
SHEET_DATA = ['Standar_AI', 'Konstanta', 'Lebar_XbarR', 'Tread_XbarS', 'RFV_IMR',
              'Cacat_p', 'Cacat_u', 'Diameter_Histogram', 'Mooney_BoxPlot', 'Gauge_Lebar']
SHEET_OUTPUT = ['Hasil_Label', 'Status_Batch', 'Ringkasan', 'Info_Update']
SHEET_ATURAN = ['Standar_AI', 'Konstanta']                 # dipakai bersama oleh semua dataset
DATASET = {'Historis': '', 'Uji': 'Uji_'}                  # awalan nama sheet tiap dataset
SHEET_KUNCI = 'Kunci_Uji'                                  # kunci jawaban data uji (tidak dibaca otak AI)
LEVEL = {'Hijau': 0, 'Kuning': 1, 'Merah': 2}

def angka(x):
    """Ubah isi sel jadi float. Bisa baca 201.4, '201,4', '1.234,5'. Kosong -> NaN."""
    if x is None:
        return np.nan
    if isinstance(x, (bool, np.bool_)):
        return np.nan
    if isinstance(x, (int, float, np.integer, np.floating)):
        return float(x)
    s = str(x).strip().replace(' ', '').replace('%', '')
    if s in ('', '-', '—', 'nan', 'None'):
        return np.nan
    if ',' in s and '.' in s:
        s = s.replace('.', '').replace(',', '.')
    else:
        s = s.replace(',', '.')
    try:
        return float(s)
    except ValueError:
        return np.nan

def kunci(teks):
    """Nama parameter -> kunci sederhana. 'X̄ lebar ban' -> 'xlebarban'."""
    t = unicodedata.normalize('NFKD', str(teks))
    t = ''.join(c for c in t if not unicodedata.combining(c))
    return re.sub(r'[^a-z0-9]', '', t.lower())

def ke_tabel(values):
    """List of rows (baris 1 = header) -> DataFrame. Baris kosong dibuang."""
    if not values:
        return pd.DataFrame()
    header = [str(h).strip() for h in values[0]]
    rows = []
    for r in values[1:]:
        r = list(r) + [''] * (len(header) - len(r))
        if any(str(c).strip() not in ('', 'nan', 'None') for c in r):
            rows.append(r[:len(header)])
    return pd.DataFrame(rows, columns=header)

def teks(v, d=4):
    """Angka -> teks gaya Indonesia: 202.86 -> '202,86'."""
    if v is None or (isinstance(v, float) and np.isnan(v)):
        return '-'
    s = f'{v:.{d}f}'.rstrip('0').rstrip('.')
    return s.replace('.', ',')

def kolom_x(df):
    return [c for c in df.columns if re.fullmatch(r'X\d+', str(c).strip())]

def dipakai(df):
    """Baris untuk hitung kapabilitas. Kalau kolom Dipakai_Hitung_Batas ada: hanya yang 'Ya'.
    Kalau kolomnya tidak ada (misal data uji mentah): semua baris."""
    if 'Dipakai_Hitung_Batas' not in df.columns:
        return df
    return df[df['Dipakai_Hitung_Batas'].astype(str).str.strip().str.lower() == 'ya']

def nilai_sel(v):
    if v is None: return ''
    if isinstance(v, (np.integer,)): return int(v)
    if isinstance(v, (float, np.floating)): return '' if np.isnan(v) else float(v)
    return v


# ==== Otak bagian 1: baca aturan dari sheet Standar_AI dan beri label ====
def baca_standar(df):
    std = {}
    for _, r in df.iterrows():
        nama = str(r.get('Parameter', '')).strip()
        if not nama:
            continue
        s = {k: angka(r.get(k)) for k in ['Batas_Bawah', 'CL_Target', 'Batas_Atas', 'Kuning_Bawah', 'Kuning_Atas']}
        s.update(nama=nama,
                 kelompok=str(r.get('Kelompok', '')).strip(),
                 satuan=str(r.get('Satuan', '')).strip(),
                 jenis=str(r.get('Jenis_Batas', 'Tetap')).strip().lower(),
                 aksi_merah=str(r.get('Aksi_Merah', '')).strip(),
                 aksi_kuning=str(r.get('Aksi_Kuning', '')).strip())
        std[kunci(nama)] = s
    return std

def baca_konstanta(df):
    k = {}
    for _, r in df.iterrows():
        n = angka(r.get('n'))
        if not np.isnan(n):
            k[int(n)] = {c: angka(r.get(c)) for c in df.columns if c != 'n'}
    return k

def batas_efektif(s, n=None):
    """Batas yang dipakai. Untuk p dan u (Jenis_Batas = Per-n), batas dihitung dari n periode itu."""
    bb, ba, kb, ka = s['Batas_Bawah'], s['Batas_Atas'], s['Kuning_Bawah'], s['Kuning_Atas']
    if s['jenis'].startswith('per') and n and n > 0:
        cl = s['CL_Target']
        sig = np.sqrt(cl * (1 - cl) / n) if kunci(s['nama']).startswith('p') else np.sqrt(cl / n)
        bb, ba = max(0.0, cl - 3 * sig), cl + 3 * sig
        kb = cl - 2 * sig if cl - 3 * sig > 0 else np.nan
        ka = cl + 2 * sig
    return bb, ba, kb, ka

def beri_label(v, s, n=None):
    """Inti keputusan: Merah kalau lewat batas, Kuning kalau di zona kuning, selain itu Hijau."""
    bb, ba, kb, ka = batas_efektif(s, n)
    ada = lambda x: x is not None and not np.isnan(x)
    k = kunci(s['nama'])
    inklusif = k in ('snr', 'dr')          # SNR <= 2 dan DR <= 4 sudah Merah
    if v is None or np.isnan(v):
        return 'Tidak ada data', 'Nilai kosong', (bb, ba, kb, ka)
    if ada(bb) and (v <= bb if inklusif else v < bb):
        if k == 'stebaltread':             # variasi turun drastis: curigai data/gauge, bukan proses
            return 'Kuning', f'{teks(v)} < LCL {teks(bb)}: variasi turun drastis, verifikasi data/gauge', (bb, ba, kb, ka)
        return 'Merah', f'{teks(v)} {"≤" if inklusif else "<"} batas bawah {teks(bb)}', (bb, ba, kb, ka)
    if ada(ba) and v > ba:
        return 'Merah', f'{teks(v)} > batas atas {teks(ba)}', (bb, ba, kb, ka)
    if ada(kb) and v < kb:
        return 'Kuning', f'{teks(v)} < batas kuning {teks(kb)} (mendekati batas bawah)', (bb, ba, kb, ka)
    if ada(ka) and v > ka:
        return 'Kuning', f'{teks(v)} > batas kuning {teks(ka)} (mendekati batas atas)', (bb, ba, kb, ka)
    return 'Hijau', 'Dalam batas', (bb, ba, kb, ka)

def aksi_untuk(label, s):
    if label == 'Merah':
        return s['aksi_merah']
    if label == 'Kuning':
        return s['aksi_kuning'] if s['aksi_kuning'] not in ('', '-', 'nan') else s['aksi_merah']
    return 'Lanjut, tidak perlu tindakan'


# ==== Otak bagian 2: cek semua data terhadap standar ====
class Pencatat:
    def __init__(self, std):
        self.std, self.baris, self.hilang = std, [], set()

    def cek(self, sheet, id_, param, v, n=None, catatan=''):
        s = self.std.get(kunci(param))
        if s is None:
            self.hilang.add(param)
            return
        label, alasan, (bb, ba, kb, ka) = beri_label(v, s, n)
        self.baris.append({
            'Sheet': sheet, 'ID': id_, 'Kelompok': s['kelompok'], 'Parameter': s['nama'],
            'Nilai': None if v is None or np.isnan(v) else round(float(v), 6), 'Satuan': s['satuan'],
            'Batas_Bawah': bb, 'Batas_Atas': ba, 'Kuning_Bawah': kb, 'Kuning_Atas': ka,
            'Label': label, 'Alasan': (catatan + ' ' + alasan).strip(), 'Aksi': aksi_untuk(label, s)})

    def cek_tiap_ban(self, sheet, id_, param, nilai):
        """Standar produk dicek per ban. Yang dicatat: ban terburuk di subgroup itu."""
        s = self.std.get(kunci(param))
        if s is None or len(nilai) == 0:
            if s is None: self.hilang.add(param)
            return
        tengah = s['CL_Target']
        if np.isnan(tengah):
            pilihan = [x for x in (s['Batas_Bawah'], s['Batas_Atas']) if not np.isnan(x)]
            tengah = np.mean(pilihan) if len(pilihan) == 2 else np.mean(nilai)
        terburuk = max(nilai, key=lambda x: (LEVEL.get(beri_label(x, s)[0], -1), abs(x - tengah)))
        lv = beri_label(terburuk, s)[0]
        jml = sum(beri_label(x, s)[0] == 'Merah' for x in nilai)
        cat = f'{jml} dari {len(nilai)} ban di luar spek; ban terburuk:' if lv == 'Merah' else f'Semua {len(nilai)} ban dalam spek; ban terjauh dari target:'
        self.cek(sheet, id_, param, terburuk, catatan=cat)

def proses(raw):
    """raw = {nama_sheet: list baris}. Hasil = 4 tabel output."""
    df = {n: ke_tabel(raw.get(n, [])) for n in SHEET_DATA}
    std = baca_standar(df['Standar_AI'])
    K = baca_konstanta(df['Konstanta'])
    c = Pencatat(std)

    # 1) Lebar ban: X̄-R + standar per ban
    d = df['Lebar_XbarR']; xs = kolom_x(d)
    for _, r in d.iterrows():
        x = np.array([angka(r[k]) for k in xs]); x = x[~np.isnan(x)]
        if len(x) < 2: continue
        sg = f"SG{int(angka(r['Subgroup']))}"
        c.cek_tiap_ban('Lebar_XbarR', sg, 'Lebar ban', x)
        c.cek('Lebar_XbarR', sg, 'X̄ lebar ban', x.mean())
        c.cek('Lebar_XbarR', sg, 'R lebar ban', x.max() - x.min())

    # 2) Tebal tread: X̄-S + standar per ban
    d = df['Tread_XbarS']; xs = kolom_x(d)
    for _, r in d.iterrows():
        x = np.array([angka(r[k]) for k in xs]); x = x[~np.isnan(x)]
        if len(x) < 2: continue
        sg = f"SG{int(angka(r['Subgroup']))}"
        c.cek_tiap_ban('Tread_XbarS', sg, 'Tebal tread', x)
        c.cek('Tread_XbarS', sg, 'X̄ tebal tread', x.mean())
        c.cek('Tread_XbarS', sg, 'S tebal tread', x.std(ddof=1))

    # 3) RFV: I-MR + standar maks
    d = df['RFV_IMR']; sebelum = None
    for _, r in d.iterrows():
        v = angka(r['RFV_N'])
        if np.isnan(v): continue
        ob = f"Obs{int(angka(r['Observasi']))}"
        c.cek('RFV_IMR', ob, 'RFV', v)
        c.cek('RFV_IMR', ob, 'I (RFV)', v)
        if sebelum is not None:
            c.cek('RFV_IMR', ob, 'MR (RFV)', abs(v - sebelum))
        sebelum = v

    # 4) p chart dan 5) u chart (batas tiap periode tergantung n)
    for _, r in df['Cacat_p'].iterrows():
        n, k = angka(r['Ban_Diperiksa']), angka(r['Ban_Cacat'])
        if n > 0: c.cek('Cacat_p', f"Periode{int(angka(r['Periode']))}", 'p (proporsi ban cacat)', k / n, n=n, catatan=f'{int(k)} cacat dari {int(n)} ban;')
    for _, r in df['Cacat_u'].iterrows():
        n, k = angka(r['Ban_Dicek']), angka(r['Jumlah_Cacat'])
        if n > 0: c.cek('Cacat_u', f"Periode{int(angka(r['Periode']))}", 'u (cacat per ban)', k / n, n=n, catatan=f'{int(k)} cacat pada {int(n)} ban;')

    # 6) Diameter tiap ban, 7) Mooney tiap lot per supplier
    for _, r in df['Diameter_Histogram'].iterrows():
        v = angka(r['Diameter_mm'])
        if not np.isnan(v): c.cek('Diameter_Histogram', f"Ban{int(angka(r['No_Ban']))}", 'Diameter luar', v)
    d = df['Mooney_BoxPlot']
    for kol in [k for k in d.columns if k.startswith('Supplier_')]:
        nama = kol.replace('_MU', '').replace('_', ' ')
        for _, r in d.iterrows():
            v = angka(r[kol])
            if not np.isnan(v): c.cek('Mooney_BoxPlot', f"Lot{int(angka(r['Lot']))} {nama}", 'Mooney viscosity bahan baku', v)

    # 8) Kapabilitas lebar ban (data historis: hanya baris 'Ya'; data uji: semua baris)
    d = dipakai(df['Lebar_XbarR']); xs = kolom_x(d)
    X = np.array([[angka(v) for v in row] for row in d[xs].values])
    sp = std.get(kunci('Lebar ban'))
    if len(X) >= 2 and sp:
        n = X.shape[1]; d2 = K[n]['d2']
        xbb = X.mean(); rbar = (X.max(axis=1) - X.min(axis=1)).mean(); sig = rbar / d2
        lsl, usl, tgt = sp['Batas_Bawah'], sp['Batas_Atas'], sp['CL_Target']
        cp = (usl - lsl) / (6 * sig)
        cpk = min(usl - xbb, xbb - lsl) / (3 * sig)
        cpm = cp / np.sqrt(1 + ((xbb - tgt) / sig) ** 2)
        info = f'{len(X)} subgroup final, X̿ {teks(xbb)}, σ̂ = R̄/d2 = {teks(sig)};'
        for nm, v in [('Cp', cp), ('Cpk', cpk), ('Cpm', cpm)]:
            c.cek('Studi kapabilitas', 'Lebar ban', nm, v, catatan=info)

    # 9) Studi alat ukur (gauge) lebar ban
    # Kalau ada kolom 'Studi', tiap studi gauge dinilai sendiri-sendiri
    d = df['Gauge_Lebar']
    kelompok_studi = d.groupby('Studi', sort=False) if 'Studi' in d.columns else [('', d)]
    for studi, dg in kelompok_studi:
        G = np.array([[angka(r['Ukur_1_mm']), angka(r['Ukur_2_mm'])] for _, r in dg.iterrows()])
        G = G[~np.isnan(G).any(axis=1)] if len(G) else G
        if len(G) < 2 or not sp: continue
        sig_g = np.abs(G[:, 0] - G[:, 1]).mean() / K[2]['d2']
        var_tot = np.var(G.ravel(), ddof=1)
        rho_p = min(0.999999, max(0.0, (var_tot - sig_g ** 2) / var_tot))
        pt = 6 * sig_g / (sp['Batas_Atas'] - sp['Batas_Bawah'])
        snr = np.sqrt(2 * rho_p / (1 - rho_p))
        dr = (1 + rho_p) / (1 - rho_p)
        info = f'{len(G)} part × 2 ukur, σ_gauge {teks(sig_g)}, ρP {teks(rho_p)};'
        id_ = f'Studi {studi}' if str(studi).strip() else 'Gauge lebar'
        for nm, v in [('P/T ratio', pt), ('SNR', snr), ('DR', dr)]:
            c.cek('Studi gauge', id_, nm, v, catatan=info)

    return rangkum(c, std)


# ==== Otak bagian 3: status tiap batch, ringkasan, dan narasi ====
def rangkum(c, std):
    waktu = datetime.now(WIB).strftime('%Y-%m-%d %H:%M:%S WIB')
    hasil = pd.DataFrame(c.baris)
    hasil.insert(0, 'Waktu_Cek', waktu)
    hasil['_lv'] = hasil['Label'].map(LEVEL).fillna(-1)

    # Status per batch (per subgroup/observasi/periode/ban/lot): ambil label terburuk
    status = []
    for (sheet, id_), g in hasil.groupby(['Sheet', 'ID'], sort=False):
        top = g.sort_values('_lv', ascending=False).iloc[0]
        status.append({'Waktu_Cek': waktu, 'Sheet': sheet, 'ID': id_, 'Status': top['Label'],
                       'Parameter_Merah': ', '.join(g.loc[g['Label'] == 'Merah', 'Parameter']),
                       'Parameter_Kuning': ', '.join(g.loc[g['Label'] == 'Kuning', 'Parameter']),
                       'Aksi_Utama': top['Aksi'], 'Alasan_Utama': f"{top['Parameter']}: {top['Alasan']}"})
    status = pd.DataFrame(status)

    # Ringkasan per parameter (urut sesuai Standar_AI)
    ring = []
    for s in std.values():
        g = hasil[hasil['Parameter'] == s['nama']]
        if g.empty: continue
        h, k, m = (g['Label'] == 'Hijau').sum(), (g['Label'] == 'Kuning').sum(), (g['Label'] == 'Merah').sum()
        terburuk = 'Merah' if m else 'Kuning' if k else 'Hijau'
        ring.append({'Kelompok': s['kelompok'], 'Parameter': s['nama'], 'Jumlah_Dicek': len(g),
                     'Hijau': int(h), 'Kuning': int(k), 'Merah': int(m),
                     'Persen_Merah': round(100 * m / len(g), 1), 'Status': terburuk,
                     'ID_Merah': ', '.join(g.loc[g['Label'] == 'Merah', 'ID'].head(15)),
                     'ID_Kuning': ', '.join(g.loc[g['Label'] == 'Kuning', 'ID'].head(15)),
                     'Aksi_Utama': aksi_untuk(terburuk, s)})
    ring = pd.DataFrame(ring)

    # Narasi singkat untuk dashboard
    tot = len(hasil); H, Kn, M = [(hasil['Label'] == x).sum() for x in ('Hijau', 'Kuning', 'Merah')]
    merah = ring[ring['Merah'] > 0].sort_values('Merah', ascending=False)
    prio = '; '.join(f"{r.Parameter} ({r.Merah}x: {r.ID_Merah.split(', ')[0]}{'…' if r.Merah > 1 else ''}) → {r.Aksi_Utama}" for r in merah.head(4).itertuples())
    prod = ring[ring['Kelompok'] == 'Standar produk']
    prod_txt = ', '.join(f"{r.Parameter} {r.Merah}/{r.Jumlah_Dicek}" for r in prod.itertuples() if r.Merah) or 'semua dalam spek'
    narasi = (f"{tot} pengecekan: {M} Merah, {Kn} Kuning, {H} Hijau. "
              f"Pelanggaran standar produk: {prod_txt}. "
              + (f"Prioritas: {prio}." if prio else "Tidak ada parameter Merah."))
    info = pd.DataFrame([{'Waktu_Update': waktu, 'Total_Cek': tot, 'Hijau': int(H), 'Kuning': int(Kn), 'Merah': int(M),
                          'Batch_Merah': int((status['Status'] == 'Merah').sum()),
                          'Batch_Kuning': int((status['Status'] == 'Kuning').sum()),
                          'Batch_Hijau': int((status['Status'] == 'Hijau').sum()),
                          'Narasi': narasi,
                          'Peringatan': ('Parameter tidak ada di Standar_AI: ' + ', '.join(sorted(c.hilang))) if c.hilang else ''}])
    return {'Hasil_Label': hasil.drop(columns='_lv'), 'Status_Batch': status, 'Ringkasan': ring, 'Info_Update': info}
