"""Uji akurasi: label sistem pada data uji vs Kunci_Uji."""
from datetime import datetime

import numpy as np
import pandas as pd

from .otak import SHEET_KUNCI, WIB, ke_tabel
from .sheets import baca_dari_sheets, tulis_sheet

# ==== Fungsi TESTING: bandingkan label AI pada data uji dengan kunci jawaban ====
# Otak AI ini berbasis aturan SPC, bukan model yang "dilatih". Yang diukur: seberapa sering aturan
# (batas 3σ + zona kuning 2σ + spek) berhasil menangkap masalah di data uji, dan seberapa sering
# ia salah alarm pada batch yang sebenarnya normal.
def evaluasi(sh, tulis=True):
    ada = {w.title for w in sh.worksheets()}
    if SHEET_KUNCI not in ada or 'Uji_Status_Batch' not in ada:
        return None
    raw = baca_dari_sheets(sh, ['Uji_Status_Batch', SHEET_KUNCI])
    st, kj = ke_tabel(raw['Uji_Status_Batch']), ke_tabel(raw[SHEET_KUNCI])
    if kj.empty or st.empty:
        return None
    st['ID'], kj['ID'] = st['ID'].astype(str).str.strip(), kj['ID'].astype(str).str.strip()
    kj['Sheet'] = kj['Sheet'].astype(str).str.strip().str.replace('^Uji_', '', regex=True)
    m = kj.drop_duplicates(['Sheet', 'ID'], keep='last').merge(
        st[['Sheet', 'ID', 'Status', 'Parameter_Merah', 'Parameter_Kuning', 'Alasan_Utama']], on=['Sheet', 'ID'], how='left')
    m['Label_AI'] = m['Status'].fillna('Belum dinilai')
    ok = m['Kondisi_Asli'].isin(['Normal', 'Bermasalah']) & m['Label_AI'].isin(['Hijau', 'Kuning', 'Merah'])
    y, p = m['Kondisi_Asli'] == 'Bermasalah', m['Label_AI'] != 'Hijau'
    m['Hasil'] = np.select([~ok, y & p, ~y & p, ~y & ~p, y & ~p],
                           ['Dikecualikan', 'TP (masalah tertangkap)', 'FP (alarm palsu)', 'TN (normal, aman)', 'FN (masalah lolos)'], default='')
    m['Label_Tepat'] = np.where(~ok, '-', np.where(m['Label_AI'] == m['Seharusnya'], 'Ya', 'Tidak'))
    d = m[ok]
    TP, FP = int((y & p & ok).sum()), int((~y & p & ok).sum())
    TN, FN = int((~y & ~p & ok).sum()), int((y & ~p & ok).sum())
    r = lambda a, b: round(100 * a / b, 1) if b else None
    waktu = datetime.now(WIB).strftime('%Y-%m-%d %H:%M:%S WIB')
    met = pd.DataFrame([
        ('Batch uji dinilai', len(d), 'Batch normal + bermasalah yang punya kunci jawaban dan sudah dilabeli AI'),
        ('Akurasi deteksi (%)', r(TP + TN, len(d)), 'Kondisi ditebak benar: bermasalah → Kuning/Merah, normal → Hijau'),
        ('Sensitivitas / detection rate (%)', r(TP, TP + FN), 'Dari batch bermasalah, berapa persen tertangkap'),
        ('Spesifisitas (%)', r(TN, TN + FP), 'Dari batch normal, berapa persen benar diberi Hijau'),
        ('False alarm rate (%)', r(FP, FP + TN), 'Batch normal yang salah ditandai. Teori per titik: ±4,6% masuk zona Kuning, ±0,27% Merah'),
        ('Presisi (%)', r(TP, TP + FP), 'Dari semua peringatan AI, berapa persen memang masalah sungguhan'),
        ('Label 3 warna tepat (%)', r(int((d['Label_AI'] == d['Seharusnya']).sum()), len(d)), 'Label AI persis sama dengan kolom Seharusnya'),
        ('TP', TP, 'Bermasalah dan tertangkap'), ('FN', FN, 'Bermasalah tapi lolos sebagai Hijau'),
        ('FP', FP, 'Normal tapi ditandai Kuning/Merah'), ('TN', TN, 'Normal dan diberi Hijau'),
        ('Dikecualikan', int((~ok).sum()), 'Titik pemulihan RFV setelah anomali (MR-nya wajar besar) atau belum dinilai'),
        ('Waktu evaluasi', waktu, ''),
    ], columns=['Metrik', 'Nilai', 'Arti'])
    baris = []
    for nama_sk, g in d.groupby('Skenario'):
        baris.append({'Skenario': nama_sk, 'Kondisi_Asli': g['Kondisi_Asli'].iloc[0], 'Seharusnya': g['Seharusnya'].iloc[0],
                      'Jumlah': len(g), 'Persen_Ditandai': r(int((g['Label_AI'] != 'Hijau').sum()), len(g)),
                      'Merah_%': r(int((g['Label_AI'] == 'Merah').sum()), len(g)),
                      'Kuning_%': r(int((g['Label_AI'] == 'Kuning').sum()), len(g)),
                      'Hijau_%': r(int((g['Label_AI'] == 'Hijau').sum()), len(g))})
    sken = pd.DataFrame(baris, columns=['Skenario', 'Kondisi_Asli', 'Seharusnya', 'Jumlah', 'Persen_Ditandai', 'Merah_%', 'Kuning_%', 'Hijau_%'])
    sken['Arti'] = np.where(sken['Kondisi_Asli'] == 'Normal', 'Persen_Ditandai = alarm palsu', 'Persen_Ditandai = berhasil dideteksi')
    sken = sken.sort_values(['Kondisi_Asli', 'Persen_Ditandai'], ascending=[False, True])
    det = m[['Sheet', 'ID', 'Skenario', 'Kondisi_Asli', 'Seharusnya', 'Label_AI', 'Label_Tepat', 'Hasil', 'Alasan_Utama']].fillna('')
    if tulis:
        for nama, tabel in [('Evaluasi_Akurasi', met), ('Evaluasi_Skenario', sken), ('Evaluasi_Detail', det)]:
            tulis_sheet(sh, nama, tabel)
    return met, sken, det
