"""Satu putaran pemantauan. Dijalankan terjadwal oleh GitHub Actions.
Kalau data tidak berubah sejak putaran sebelumnya, tidak ada yang ditulis."""
import hashlib
import json
import os
import sys
from datetime import datetime
from pathlib import Path

import gspread
import pandas as pd

from qe import input_data as inp
from qe.evaluasi import evaluasi
from qe.notifikasi import GagalKirim, kirim_alarm
from qe.otak import DATASET, SHEET_KUNCI, WIB, ke_tabel, proses
from qe.sheets import baca_dari_sheets, baca_dataset, sambungkan, tulis_ke_sheets

SHEET_ALARM = 'Riwayat_Alarm'
KOLOM_ALARM = ['Waktu', 'Kunci', 'Sheet', 'ID', 'Parameter_Merah', 'Alasan_Utama', 'Aksi_Utama', 'Telegram']


def sidik_jari(obj):
    """Berubah kalau datanya berubah ATAU kodenya diperbarui."""
    h = hashlib.md5(json.dumps(obj, sort_keys=True, default=str).encode())
    for f in sorted(Path(__file__).parent.glob('qe/*.py')):
        h.update(f.read_bytes())
    return h.hexdigest()


def sidik_lama(sh, nama, ada):
    if nama not in ada:
        return ''
    df = ke_tabel(baca_dari_sheets(sh, [nama])[nama])
    return str(df['Sidik_Jari'].iloc[0]) if 'Sidik_Jari' in df and len(df) else ''


def proses_alarm(sh, ada, catatan, out, token, chat_id):
    """Alarm hanya untuk batch Merah dari Input_Data, dan tiap kejadian dikirim sekali."""
    baru = {(c['sheet'], i) for c in catatan for i in c['ids']}
    st = out['Status_Batch']
    merah = [r for r in st[st['Status'] == 'Merah'].to_dict('records') if (r['Sheet'], r['ID']) in baru]
    if not merah:
        return True
    if SHEET_ALARM in ada:
        ws = sh.worksheet(SHEET_ALARM)
        lama = ke_tabel(ws.get_all_values())
        sudah = set(lama['Kunci']) if 'Kunci' in lama else set()
    else:
        ws = sh.add_worksheet(title=SHEET_ALARM, rows=200, cols=len(KOLOM_ALARM))
        ws.update(values=[KOLOM_ALARM], range_name='A1'); ws.freeze(rows=1)
        sudah = set()
    for r in merah:
        r['Kunci'] = hashlib.md5(f"{r['Sheet']}|{r['ID']}|{r['Alasan_Utama']}".encode()).hexdigest()[:12]
    alarm = [r for r in merah if r['Kunci'] not in sudah]
    if not alarm:
        return True
    ket = 'Telegram belum diatur'
    if token and chat_id:
        try:
            kirim_alarm(token, chat_id, alarm, out['Hasil_Label'])
            ket = 'Terkirim'
        except GagalKirim as e:
            print(f'  Alarm gagal dikirim: {e} Dicoba lagi putaran berikutnya.')
            return False
    waktu = datetime.now(WIB).strftime('%Y-%m-%d %H:%M:%S')
    ws.append_rows([[waktu] + [r[k] for k in KOLOM_ALARM[1:-1]] + [ket] for r in alarm], value_input_option='RAW')
    print(f'  {len(alarm)} alarm baru: {ket}.')
    return True


def jalankan(sh, token='', chat_id=''):
    ada = {w.title for w in sh.worksheets()}
    lancar = True
    for nama, awalan in DATASET.items():
        raw = baca_dataset(sh, awalan)
        if raw is None:
            continue
        isi, catatan, tambahan = [], [], None
        if nama == 'Historis' and inp.SHEET_INPUT in ada:
            rentang = f'{inp.SHEET_INPUT}!{inp.RENTANG}'
            isi = sh.values_get(rentang, params={'valueRenderOption': 'UNFORMATTED_VALUE'}).get('values', [])
            i = isi[0].index(inp.KOLOM_STATUS) if isi and inp.KOLOM_STATUS in isi[0] else -1
            tambahan = [[v for j, v in enumerate(r) if j != i] for r in isi]
            while tambahan and not any(str(v).strip() for v in tambahan[-1]):
                tambahan.pop()
        elif nama == 'Uji' and SHEET_KUNCI in ada:
            tambahan = baca_dari_sheets(sh, [SHEET_KUNCI])
        sidik = sidik_jari([raw, tambahan])
        if sidik == sidik_lama(sh, awalan + 'Info_Update', ada):
            print(f'[{nama}] tidak ada perubahan.')
            continue
        if isi:
            raw, catatan = inp.gabungkan(raw, isi)
        out = proses(raw)
        info = out['Info_Update']
        salah = sum(1 for c in catatan if c['error'])
        if salah:
            info.loc[0, 'Peringatan'] = (info.loc[0, 'Peringatan'] + f' {salah} baris Input_Data error, lihat kolom Status_Sistem.').strip()
        oke = proses_alarm(sh, ada, catatan, out, token, chat_id) if catatan else True
        lancar &= oke
        info['Sidik_Jari'] = sidik if oke else ''       # kosong = diproses ulang putaran berikutnya
        tulis_ke_sheets(sh, out, awalan)
        if len(isi) > 1:
            huruf = gspread.utils.rowcol_to_a1(1, isi[0].index(inp.KOLOM_STATUS) + 1)[:-1]
            status = inp.teks_status(catatan, out['Status_Batch'], len(isi))
            sh.worksheet(inp.SHEET_INPUT).update(values=[[s] for s in status], range_name=f'{huruf}2', value_input_option='RAW')
        r = info.iloc[0]
        print(f"[{nama}] diperbarui: {r['Merah']} Merah, {r['Kuning']} Kuning, {r['Hijau']} Hijau; {len(catatan)} baris input, {salah} error.")
        if nama == 'Uji':
            ev = evaluasi(sh)
            if ev:
                m = ev[0].set_index('Metrik')['Nilai']
                print(f"  Akurasi {m['Akurasi deteksi (%)']}%, sensitivitas {m['Sensitivitas / detection rate (%)']}%, false alarm {m['False alarm rate (%)']}%.")
    return lancar


if __name__ == '__main__':
    kurang = [k for k in ('QE_GOOGLE_CREDENTIALS', 'SHEET_ID') if not os.environ.get(k)]
    if kurang:
        sys.exit(f'Secret belum diisi: {", ".join(kurang)}')
    sh = sambungkan(os.environ['QE_GOOGLE_CREDENTIALS'], os.environ['SHEET_ID'])
    ok = jalankan(sh, os.environ.get('TELEGRAM_TOKEN', '').strip(), os.environ.get('TELEGRAM_CHAT_ID', '').strip())
    sys.exit(0 if ok else 1)
