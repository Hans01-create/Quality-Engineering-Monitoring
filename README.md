# Quality Engineering Monitoring

Pemantauan mutu ban otomatis berbasis Statistical Process Control (SPC). Data diketik di satu sheet Google Sheets, sistem menilainya terjadwal, dashboard ikut ter-update, dan alarm dikirim ke Telegram.

```
Input_Data (Google Sheets)
   -> GitHub Actions, terjadwal tiap 15 menit
   -> validasi input, sortir ke chart masing-masing, cek 19 aturan Standar_AI
   -> label Hijau / Kuning / Merah ditulis balik ke Sheets
   -> dashboard live + alarm Telegram dengan gambar control chart
```

## Yang dipantau
X̄-R, X̄-S, I-MR, p chart, u chart, spesifikasi produk, kapabilitas proses (Cp, Cpk, Cpm), dan studi alat ukur (P/T, SNR, DR).

- **Merah:** melewati batas kendali 3σ atau spesifikasi
- **Kuning:** di antara 2σ dan 3σ
- **Hijau:** aman

Data baru dinilai dengan batas dari data historis (Phase II) dan tidak ikut mengubah batas tersebut.

## Hasil pengujian
Diuji pada 238 batch simulasi yang punya kunci jawaban:

| Metrik | Nilai |
|---|---|
| Akurasi deteksi | 95,4% |
| Sensitivitas | 90,9% |
| False alarm | 2,9% |

Sistem ini **berbasis aturan SPC**, bukan model machine learning, dan data ujinya simulasi, bukan data pabrik.

## Struktur
| File | Isi |
|---|---|
| `main.py` | Alur satu putaran pemantauan |
| `qe/otak.py` | Aturan SPC dan pelabelan |
| `qe/input_data.py` | Validasi dan penyortiran `Input_Data` |
| `qe/sheets.py` | Baca dan tulis Google Sheets |
| `qe/evaluasi.py` | Uji akurasi terhadap kunci jawaban |
| `qe/notifikasi.py` | Alarm Telegram |
| `tests/` | Tes otomatis |

## Secrets
Settings → Secrets and variables → Actions:

| Nama | Wajib | Isi |
|---|---|---|
| `QE_GOOGLE_CREDENTIALS` | Ya | Isi file JSON service account |
| `SHEET_ID` | Ya | ID spreadsheet |
| `TELEGRAM_TOKEN` | Tidak | Token bot dari @BotFather |
| `TELEGRAM_CHAT_ID` | Tidak | ID chat penerima alarm |

Service account hanya punya akses ke satu file Sheets, tanpa role di project Google Cloud.

## Batasan
- Jadwal GitHub Actions bisa terlambat beberapa menit, jadi ini bukan real-time.
- GitHub mematikan jadwal otomatis di repo public yang 60 hari tidak ada aktivitas. Aktifkan lagi dari tab Actions.
