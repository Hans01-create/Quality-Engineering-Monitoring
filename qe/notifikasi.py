"""Alarm Telegram: satu pesan ringkas + gambar control chart.
Log GitHub Actions di repo public bisa dibaca siapa saja, jadi token dan isi data tidak pernah dicetak."""
import io

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import requests

from .otak import teks

WARNA = {'Hijau': '#2f9e63', 'Kuning': '#e6a23c', 'Merah': '#d93a3a'}
MAKS_RINCI, MAKS_GRAFIK = 8, 3


class GagalKirim(Exception):
    pass


def _kirim(token, metode, data, files=None):
    try:
        r = requests.post(f'https://api.telegram.org/bot{token}/{metode}', data=data, files=files, timeout=30)
    except requests.RequestException as e:
        raise GagalKirim(f'Telegram tidak terjangkau ({type(e).__name__})') from None
    if not r.ok:
        raise GagalKirim(f'Telegram menolak (HTTP {r.status_code}). Cek TELEGRAM_TOKEN, TELEGRAM_CHAT_ID, dan apakah bot sudah disapa.')


def susun_pesan(alarm):
    b = [f'🔴 ALARM MUTU: {len(alarm)} batch Merah']
    for a in alarm[:MAKS_RINCI]:
        b += ['', f"{a['ID']} ({a['Sheet']})", f"Masalah: {a['Alasan_Utama']}", f"Tindakan: {a['Aksi_Utama']}"]
    if len(alarm) > MAKS_RINCI:
        b += ['', f'+{len(alarm) - MAKS_RINCI} batch lain, lihat dashboard.']
    return '\n'.join(b)[:4000]


def gambar_chart(hasil, parameter, sorot, maks=30):
    """PNG control chart: maks titik terakhir, titik yang memicu alarm dilingkari."""
    d = hasil[hasil['Parameter'] == parameter].tail(maks).reset_index(drop=True)
    fig, ax = plt.subplots(figsize=(9, 4.2), dpi=130)
    for kol, gaya, warna, nama in [('Batas_Atas', '--', '#d93a3a', 'Batas atas'), ('Batas_Bawah', '--', '#d93a3a', 'Batas bawah'),
                                   ('Kuning_Atas', ':', '#e6a23c', 'Zona kuning'), ('Kuning_Bawah', ':', '#e6a23c', None)]:
        if d[kol].notna().any():
            ax.step(d.index, d[kol].astype(float), gaya, where='mid', color=warna, lw=1.2, label=nama)
    ax.plot(d.index, d['Nilai'].astype(float), color='#7b847f', lw=1.2, zorder=2)
    ax.scatter(d.index, d['Nilai'].astype(float), c=[WARNA.get(x, '#999') for x in d['Label']], s=34, zorder=3)
    s = d[d['ID'].isin(sorot)]
    ax.scatter(s.index, s['Nilai'].astype(float), s=190, facecolors='none', edgecolors='#d93a3a', lw=2, zorder=4)
    for i, r in s.iterrows():
        ax.annotate(f"{r['ID']}: {teks(r['Nilai'])}", (i, r['Nilai']), xytext=(0, 12), textcoords='offset points',
                    ha='right' if i > len(d) * .8 else 'center', fontsize=9, color='#d93a3a', weight='bold')
    langkah = max(1, len(d) // 12)
    ax.set_xticks(d.index[::langkah], d['ID'][::langkah], rotation=45, ha='right', fontsize=8)
    ax.set_title(f'{parameter} ({d["Satuan"].iloc[0]})'); ax.margins(y=.18)
    ax.spines[['top', 'right']].set_visible(False); ax.legend(fontsize=8, frameon=False, loc='upper left', ncol=3)
    buf = io.BytesIO(); fig.tight_layout(); fig.savefig(buf, format='png'); plt.close(fig)
    return buf.getvalue()


def kirim_alarm(token, chat_id, alarm, hasil):
    _kirim(token, 'sendMessage', {'chat_id': chat_id, 'text': susun_pesan(alarm)})
    per_param = {}
    for a in alarm:
        for p in a['Parameter_Merah'].split(', '):
            per_param.setdefault((a['Sheet'], p), []).append(a['ID'])
    for (sheet, p), ids in list(per_param.items())[:MAKS_GRAFIK]:
        try:                          # grafik cuma pelengkap: kalau gagal, alarm teksnya sudah terkirim
            png = gambar_chart(hasil[hasil['Sheet'] == sheet], p, ids)
            _kirim(token, 'sendPhoto', {'chat_id': chat_id}, {'photo': ('chart.png', png, 'image/png')})
        except Exception as e:
            print(f'  Grafik tidak terkirim ({type(e).__name__}).')
