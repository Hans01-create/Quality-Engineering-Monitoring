import sys
from pathlib import Path

import pytest

sys.path[:0] = [str(Path(__file__).parent), str(Path(__file__).parent.parent)]
import main
from palsu import Spreadsheet
from qe import input_data as inp
from qe import notifikasi
from qe.otak import angka

H = ['Jenis_Batas', 'Kelompok', 'Parameter', 'Satuan', 'Batas_Bawah', 'CL_Target', 'Batas_Atas', 'Kuning_Bawah', 'Kuning_Atas', 'Aksi_Merah', 'Aksi_Kuning']
S = lambda p, bb, cl, ba, kb='', ka='', j='Tetap', k='Kendali proses': [j, k, p, 'x', bb, cl, ba, kb, ka, 'Stop-line', 'Cek cepat']
STANDAR = [H, S('Lebar ban', 199, 202, 205, k='Standar produk'), S('X̄ lebar ban', 201.2289, 201.9742, 202.7195, 201.4773, 202.471),
           S('R lebar ban', 0, 1.2917, 2.7306, '', 2.2509), S('RFV', '', '', 80, k='Standar produk'), S('I (RFV)', 49.13, 61.29, 73.46, 53.18, 69.4),
           S('MR (RFV)', 0, 4.57, 14.94, '', 11.49), S('p (proporsi ban cacat)', 0, .016432, '', j='Per-n'), S('u (cacat per ban)', 0, .057447, '', j='Per-n'),
           S('Cp', 1, '', '', 1.33), S('Cpk', 1, '', '', 1.33), S('Cpm', 1, '', '', 1.33)]
KEPALA = ['Tanggal', 'Jenis_Chart', 'Status_Sistem', 'n_Diperiksa'] + inp.NILAI


def baris(jenis, *nilai, n=''):
    return ['', jenis, '', n] + list(nilai) + [''] * (12 - len(nilai))


def buku(*input_):
    return Spreadsheet({
        'Standar_AI': STANDAR, 'Konstanta': [['n', 'd2'], [2, 1.128], [5, 2.326]],
        'Lebar_XbarR': [['Subgroup', 'X1', 'X2', 'X3', 'X4', 'X5', 'Dipakai_Hitung_Batas']] +
                       [[i, 201.4, 202.5, 202.2, 202.7, 201.5, 'Ya'] for i in range(1, 6)],
        'RFV_IMR': [['Observasi', 'RFV_N', 'Dipakai_Hitung_Batas'], [1, 60, 'Ya'], [2, 62, 'Ya']],
        'Cacat_p': [['Periode', 'Ban_Diperiksa', 'Ban_Cacat'], [1, 100, 1]],
        'Cacat_u': [['Periode', 'Ban_Dicek', 'Jumlah_Cacat'], [1, 40, 1]],
        'Input_Data': [KEPALA] + list(input_)})


def tabel(sh, n):
    d = sh.ws[n].data
    return [dict(zip(d[0], r)) for r in d[1:]]


def status(sh): return [r[2] for r in sh.ws['Input_Data'].data[1:]]


@pytest.fixture
def terkirim(monkeypatch):
    log = []
    monkeypatch.setattr(notifikasi, '_kirim', lambda t, m, d, files=None: log.append((m, d.get('text', ''))))
    return log


def test_angka_indonesia():
    assert angka('201,4') == 201.4 and angka('1.234,5') == 1234.5


def test_data_disortir_dan_diberi_label():
    sh = buku(baris('Lebar_XbarR', 202, 202, 202.1, 201.9, 202), baris('RFV_IMR', '61,5'),
              baris('Lebar_XbarR', 203.5, 203.6, 203.4, 203.5, 203.6), baris('Cacat_p', 12, n=100))
    assert main.jalankan(sh)
    assert status(sh) == ['SG6: Hijau', 'Obs3: Hijau', 'SG7: Merah', 'Periode2: Merah']
    assert len(sh.ws['Lebar_XbarR'].data) == 6          # sheet historis tidak disentuh


def test_data_baru_tidak_mengubah_kapabilitas():
    cp = lambda sh: [r['Nilai'] for r in tabel(sh, 'Hasil_Label') if r['Parameter'] == 'Cp']
    a, b = buku(), buku(baris('Lebar_XbarR', 199, 205, 199, 205, 199))
    main.jalankan(a); main.jalankan(b)
    assert cp(a) == cp(b)


def test_input_salah_ditolak_dan_nomor_tidak_bergeser():
    sh = buku(baris('Lebar_XbarR', 202, 202, 202), baris('Lebar_XbarR', 2024, 202, 202, 202, 202), baris('Ngawur', 1),
              baris('Cacat_p', 5), baris('Cacat_p', 5, n=3), [], baris('Lebar_XbarR', 202, 202, 202, 202, 202))
    main.jalankan(sh)
    s = [r[2] if len(r) > 2 else '' for r in sh.ws['Input_Data'].data[1:]]
    assert 'Nilai_4 kosong' in s[0] and 'titik/koma' in s[1] and 'tidak dikenal' in s[2]
    assert 'n_Diperiksa' in s[3] and 'lebih banyak' in s[4] and s[5] == '' and s[6] == 'SG8: Hijau'
    assert '5 baris Input_Data error' in tabel(sh, 'Info_Update')[0]['Peringatan']


def test_alarm_sekali_saja(terkirim):
    sh = buku(baris('RFV_IMR', 85))
    assert main.jalankan(sh, 't', 'c')
    assert terkirim[0][0] == 'sendMessage' and 'Obs3' in terkirim[0][1]
    assert any(m == 'sendPhoto' for m, _ in terkirim)
    n = len(terkirim)
    main.jalankan(sh, 't', 'c')                          # tanpa perubahan
    sh.ws['Input_Data'].data.append(baris('RFV_IMR', 84))
    main.jalankan(sh, 't', 'c')                          # hanya titik baru yang dikirim
    teks = [t for m, t in terkirim[n:] if m == 'sendMessage']
    assert len(teks) == 1 and 'Obs4' in teks[0] and 'Obs3' not in teks[0]


def test_alarm_gagal_dicoba_lagi(monkeypatch, terkirim):
    baik = notifikasi._kirim
    def gagal(*a, **k): raise notifikasi.GagalKirim('x')
    sh = buku(baris('RFV_IMR', 85))
    monkeypatch.setattr(notifikasi, '_kirim', gagal)
    assert main.jalankan(sh, 't', 'c') is False
    monkeypatch.setattr(notifikasi, '_kirim', baik)
    assert main.jalankan(sh, 't', 'c') and terkirim


def test_tanpa_telegram_tetap_jalan():
    sh = buku(baris('RFV_IMR', 85))
    assert main.jalankan(sh) and tabel(sh, 'Riwayat_Alarm')[0]['Telegram'] == 'Telegram belum diatur'


def test_token_tidak_bocor_ke_pesan_error(monkeypatch):
    def putus(url, **k): raise notifikasi.requests.ConnectionError(url)
    monkeypatch.setattr(notifikasi.requests, 'post', putus)
    with pytest.raises(notifikasi.GagalKirim) as e:
        notifikasi._kirim('RAHASIA123', 'sendMessage', {})
    assert 'RAHASIA123' not in str(e.value) and e.value.__suppress_context__
