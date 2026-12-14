---
title: "Navigasi & Implementasi Data Riil Kab/Kota Dalam Angka 2026 + Audit PDF Tim Data"
date: 2026-12-14
status: Completed (Lokal — Belum Push)
---

# Navigasi & Implementasi Data Riil Kab/Kota Dalam Angka 2026

## 1. Konteks & Tujuan (Objective)
Memperjelas seluruh struktur data riil dari `assets/xlsx/Data Kabupaten _ Kota Dalam Angka 2026.xlsx` (4 sheet) menggunakan converter streaming Python ke format CSV & JSON di `data-mentah/converted_2026/`, lalu memetakan (*navigasi*) setiap peubah data ke komponen UI dan file dataset yang tepat di Portal Data Indonesia berdasarkan temuan audit resmi tim data pada `assets/pdf/Koreksi Data Portal.pdf` (21 slide).

### Hasil Konversi XLSX (`scripts/convert_xlsx_to_csv_json.py`)
Seluruh 4 sheet berhasil diekstrak ke `data-mentah/converted_2026/` secara streaming (total ~62 detik, tanpa membebani token AI):
1. `keterangan.csv` / `keterangan.json` (168 baris) — metadata sumber tabel BPS tiap indikator.
2. `design_variabel_web.csv` / `design_variabel_web.json` (66 baris) — rancangan penempatan variabel di halaman web.
3. `data_kabkota_2026.csv` / `data_kabkota_2026.json` + `schema_data_2026.json` (**514 Kab/Kota × 129 kolom**, lengkap dengan kode huruf kolom Excel `A..DY`).
4. `podes_ekonomi_kabkota_agg.csv` / `podes_ekonomi_kabkota_agg.json` + `schema_podes_ekonomi.json` (**84.276 desa** diagregasi per Kab/Kota, mencakup seluruh kolom fasilitas ekonomi PODES).
5. `audit_report.json` — laporan audit anomali otomatis & spot-check sampel PDF.

---

## 2. Peta Navigasi Data → File & UI Portal (Berdasarkan 21 Slide PDF Tim Data)

### A. Data yang **ADA** di XLSX 2026 (Siap Diimplementasikan)
| Slide PDF | Tab / Modul UI | Peubah & Sumber Kolom XLSX | Target Dataset & File UI | Status & Catatan Koreksi |
| :--- | :--- | :--- | :--- | :--- |
| **1** | Ekonomi — KPI Cards | `CU` (PDRB/Kapita), `CV` (Pertumbuhan), `DE` (% Miskin), `DC` (Garis Kemiskinan) | `data/json/data.json`, `assets/js/data/Data.js`, `Profil.js` | **Wajib normalisasi skala `CU`** (campur ribuan vs jutaan, mis. Luwu `63.45` vs Bandung `47558`). Alternatif paling aman: validasi/hitung silang `DF / F`. |
| **2** | Ekonomi — Kuadran Kemiskinan (P1) | `DE` (% Miskin), `DY` (Indeks Kedalaman Kemiskinan P1) | `data/json/kemiskinan-data.json`, `assets/js/data/kemiskinan-data.js` | Jakarta Timur: `3.9%` (bukan `9.5%`) & P1 `0.37` (bukan `1.88`). |
| **3** | Ekonomi — Chart PDRB Lapangan Usaha | `DH..DX` (17 sektor lapangan usaha A–U Harga Berlaku 2025) | `data/json/pdrb-sektor-data.json`, `assets/js/data/pdrb-sektor-data.js`, `Profil.js` | **Revisi UI**: Ubah judul dari *"Perkembangan PDRB"* menjadi **"PDRB"** (karena hanya tahun 2025, bukan perbandingan 2024 vs 2025). Tampilkan **seluruh sektor** (jangan dipotong 10 sektor). |
| **4 & 5** | Ekonomi — Treemap Infrastruktur | Sheet `podes_ekonomi` (agregasi SUM per `(R101, R102)`): Restoran (`BQ`), Minimarket (`BN`), Industri/Jasa (`AJ+AM+AP+AS+AV+AY+BB`), Hotel (`BW`, tanpa jml kamar), Penginapan (`BZ`), Koperasi (`P..S`), Pasar (`BE+BH+BK`), Bank (`L..N`) | `data/json/ekosistem-usaha-data.json`, `assets/js/data/ekosistem-usaha-data.js`, `Profil.js` | Spot-check Jakarta Timur: `BQ = 691` restoran (cocok 100% dengan PDF; mockup lama `278`). Hapus/sembunyikan tooltip jumlah kamar hotel jika data kamar tidak tersedia di PODES. |
| **7, 8, 9** | Penduduk & SDM | `BR..BS` (Laki-laki & Wanita), `CK..CQ` (Angkatan Kerja, Bekerja, Pengangguran, dll), `CR..CT` (IPM Total, L, P) | `data/json/data.json`, `Data.js`, `pasar-kerja-data.json` & `.js`, `Profil.js` | Wajib filter/flag **3 outlier `Angkatan Kerja > Penduduk`** (Aceh Singkil, Pidie Jaya, OKI). |
| **15** | Profil Wilayah — Topografi | `K..O` (Dataran, Lembah, Lereng, Puncak, Total Desa) | `data/json/data.json`, `Data.js`, `Profil.js` | **Bug Pergeseran Kolom di 31 baris (mayoritas Sulsel, mis. Luwu)**: `Lereng` bergeser ke `Puncak` dan `Puncak` bergeser ke `Total Desa`. Wajib deteksi & koreksi otomatis saat ETL. |
| **19** | Profil Pemerintahan | `V..Y` (Kecamatan, Desa/Kel, RW, RT), `Z..AI` (Kursi DPRD Pemilu 2024), `AJ..BP` (APBD Pendapatan 21 kol & Belanja 12 kol) | `data/json/data.json`, `Data.js`, `Profil.js` | Ganti data estimasi APBD & DPRD kosong (contoh Kab. Bandung: 31 Kec, 55 kursi DPRD, Pendapatan Rp6,90 T, PAD Rp1,82 T, Transfer Rp4,60 T). **Wajib cek skala satuan APBD** (ada daerah seperti Bengkulu Selatan dalam ribuan Rp). |
| **20 & 21** | Deck Investasi | `CR` (IPM), `CK` (Angkatan Kerja), `DE` (% Kemiskinan), `CW` (UMK) | `Data.js`, `pasar-kerja-data.js`, `Profil.js` | Sinkronkan seluruh kartu & tabel Deck Investasi ke *Single Source of Truth* dari `DATA` 2026 (contoh Kab. Bandung: IPM `75.58`, AK `1.930.432`, Kemiskinan `6.04%`). |

### B. Data di PDF Tim Data yang **TIDAK ADA** di XLSX 2026 (Perlu Sumber Terpisah / Keputusan Produk)
| Slide PDF | Modul UI | Temuan Tim Data | Rencana Tindak Lanjut |
| :--- | :--- | :--- | :--- |
| **6** | Ekonomi — Industri Besar & Sedang (KBLI 2-digit) | Tidak ada di BPS Kab/Kota Dalam Angka maupun PODES; angka mockup saat ini meleset ekstrem (Rp6,56 T vs BPS Rp19,8 M). | **Opsi**: Sembunyikan sementara widget/tab IBS, atau minta dataset KBLI 2-digit resmi dari tim data sebelum ditampilkan. |
| **10 & 16** | Penduduk & SDM — Dimensi IPM (UHH, RLS, HLS & Gap) | Portal masih pakai data 2024/2025; data terbaru BPS rilis 5 Nov 2026 tersedia di 3 URL tabel BPS (`sosial-data.js`). | Ambil/impor tabel BPS terbaru (UHH, RLS, HLS) ke pipeline `build_sosial_data.py` pada fase terpisah. |
| **11–14** | Data Pertanian (Pangan, Perkebunan, Hortikultura, Peternakan) | Sudah sesuai dengan `Data_Pertanian_Master_Combined (2023)`, berbeda dengan Kab/Kota Dalam Angka 2024. | **Quick Win UI (Slide 13)**: Seragamkan satuan Hortikultura menjadi **1 satuan saja** (`Ha` dan `Kuintal/Ton`) agar tidak campur `m2`, `Pohon`, `KG`. |
| **17 & 18** | Sosial — Sarana Pendidikan & Negeri/Swasta | Nama satuan pendidikan (MI, MA, SMK, PKBM, SPM, TPA, Ponpes, SPS, Kursus) & jumlah swasta (`18` vs `46`) berbeda antara data dan mockup. | Audit skrip `scripts/build_sosial_data.py` & sumber mentahnya di `data-mentah/` untuk memperbaiki mapping jenjang & status Swasta/Negeri. |

---

## 3. Daftar File yang Terdampak (Affected Files)
- `[ Sudah Dibuat ]` `scripts/convert_xlsx_to_csv_json.py` — Converter streaming XLSX → CSV/JSON + audit otomatis (sudah diperbarui kunci agregasi PODES menggunakan kode BPS `(R101, R102)` agar 514 Kab/Kota tidak tergabung).
- `[ Output Sementara ]` `data-mentah/converted_2026/*` — Hasil konversi bersih (diabaikan oleh `.vercelignore`).
- `[ Akan Dibuat ]` `scripts/build_real_data_2026.py` — Pipeline ETL utama dari `data-mentah/converted_2026/` ke seluruh dataset produksi portal (`data.json`, `Data.js`, `kemiskinan-data`, `pdrb-sektor-data`, `ekosistem-usaha-data`, `pasar-kerja-data`).
- `[ Akan Dimodifikasi ]` `data/json/data.json` & `assets/js/data/Data.js`
- `[ Akan Dimodifikasi ]` `data/json/kemiskinan-data.json` & `assets/js/data/kemiskinan-data.js`
- `[ Akan Dimodifikasi ]` `data/json/pdrb-sektor-data.json` & `assets/js/data/pdrb-sektor-data.js`
- `[ Akan Dimodifikasi ]` `data/json/ekosistem-usaha-data.json` & `assets/js/data/ekosistem-usaha-data.js`
- `[ Akan Dimodifikasi ]` `data/json/pasar-kerja-data.json` & `assets/js/data/pasar-kerja-data.js`
- `[ Akan Dimodifikasi ]` `assets/js/core/Profil.js` & `assets/js/core/Map.js` — Penyesuaian judul PDRB (17 sektor, 2025), tampilan APBD riil, penanganan `null`, penyeragaman satuan Hortikultura, dan status widget IBS.
- `[ Rekomendasi ]` `.vercelignore` — Tambahkan `assets/xlsx/` dan `assets/pdf/` agar file mentah ~57 MB tidak ikut ter-deploy ke Vercel.

---

## 4. Langkah Eksekusi (Actionable Steps)
- [x] **Tahap 1 — Eksplorasi & Konversi XLSX + Audit PDF Tim Data**:
  - Jalankan converter streaming untuk 4 sheet XLSX dan petakan seluruh 21 slide `Koreksi Data Portal.pdf`.
- [x] **Tahap 2 — Re-run Converter PODES dengan Kunci Kode BPS `(R101, R102)`**:
  - Selesai: agregasi `podes_ekonomi` menghasilkan tepat **514 Kab/Kota** dari 84.276 desa.
- [x] **Tahap 3 — Aturan Sanitasi Data Kotor (Diterapkan di ETL)**:
  1. **Desil 2 (`######`)**: 5 daerah dipulihkan via `CY - CZ` (terverifikasi 509/509 baris).
  2. **3 Outlier Angkatan Kerja > Penduduk** (Aceh Singkil, Pidie Jaya, OKI): di-set `null` agar grafik/peringkat tidak timpang.
  3. **30 Baris Topografi Tergeser** (Sulsel/Luwu): auto-geser balik terverifikasi (`Dataran 133, Lembah 0, Lereng 91, Puncak 3, Total 227`).
  4. **Skala Satuan Campuran**: 93 daerah `PDRB/kapita` & 59 daerah `APBD` dinormalisasi otomatis ×1.000.
  5. **Widget Industri Besar & Sedang (Slide 6) & modul di luar XLSX**: dibiarkan tetap menggunakan dataset eksisting.
- [x] **Tahap 4 — Bangun & Jalankan Pipeline ETL Terpadu (`scripts/build_real_data_2026.py`)**:
  - Selesai: 5 pasang dataset produksi (JSON + JS) diperbarui dengan `0` wilayah unmatched, setelah backup ke `data-mentah/backup_2026-12-14/`.
- [x] **Tahap 5 — Pembaruan UI & Verifikasi Spot-Check PDF**:
  - `Profil.js` & `profil.html` diperbarui (APBD riil, PDRB 17 sektor 2025 horizontal bar chart, Treemap PODES 8 kategori).
  - Verifikasi `node --check` exit 0 dan spot-check 5 daerah sampel PDF lolos 100%. Belum di-push ke remote sesuai permintaan user.

---

## 5. Batasan, Risiko & Catatan Tambahan (Constraints & Edge Cases)
1. **5 Sel `Desil 2` di XLSX Juga Literal `'######'`**: Bukan sekadar salah export CSV — di XML Excel pun tersimpan sebagai string `'######'`. Pemulihan wajib menggunakan identitas matematis `Desil 2 = Total (CY) - Desil 1 (CZ)` (terverifikasi 509/509 baris tepat sama).
2. **Nama Wilayah Kembar di PODES**: Mengelompokkan `podes_ekonomi` berdasarkan `(NAMA_PROV, NAMA_KAB)` hanya menghasilkan 489 baris karena 25 pasangan Kabupaten & Kota memiliki nama sama. Wajib mengelompokkan dengan kode BPS `(R101, R102)` (`01–69` = Kabupaten, `71–79` = Kota).
3. **Data Kotor di Sumber XLSX Asli**:
   - 3 outlier ekstrem pada `Angkatan Kerja` (`Aceh Singkil` 2,71 jt vs 140 rb penduduk; `Pidie Jaya` 733 rb vs 170 rb; `OKI` 153,7 jt vs 825 rb).
   - 31 baris `Topografi` bergeser kolom (termasuk Kab. Luwu di Slide 15 PDF).
   - Skala satuan campur pada `PDRB per Kapita` (ribuan vs jutaan) dan `APBD` (ribuan vs Rupiah penuh, mis. Bengkulu Selatan `880 jt` vs seharusnya `880 M`).
4. **Deployment Bloat**: `assets/xlsx/` (53 MB) dan `assets/pdf/` (3.6 MB) belum masuk `.vercelignore` — berisiko memperlambat atau menggagalkan deploy Vercel jika tidak ditambahkan ke `.vercelignore`.
