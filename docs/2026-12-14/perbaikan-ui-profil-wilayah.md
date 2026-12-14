---
title: "Perbaikan UI Tab Profil Wilayah (Gap Peta Bandara & Penghapusan Label Internal Widget)"
date: 2026-12-14
status: Completed (Lokal — Belum Push)
---

# Perbaikan UI Tab Profil Wilayah (Gap Peta Bandara & Penghapusan Label Internal Widget)

## 1. Konteks & Tujuan (Objective)
Memperbaiki 2 masalah tampilan (*visual polish*) pada halaman profil wilayah (`profil.html`) berdasarkan pengecekan visual langsung oleh user:
1. **Menghilangkan gap kosong di bawah peta Persebaran Bandara di Indonesia**: Kolom kiri (peta `#bandaraMap`) saat ini jauh lebih pendek dibanding kolom kanan (panel detail bandara), meninggalkan ruang kosong putih ~200px di bawah teks petunjuk peta.
2. **Menghilangkan label internal `WIDGET 8 & 15 · INFRASTRUKTUR & PERMUKIMAN`**: Label penomoran mockup internal masih tampil di kartu *Indikator Akses Layanan Dasar Permukiman* pada Tab Profil Wilayah (serta mengecek 3 label `WIDGET 5.0 / 6.0 / 7.0` serupa di tab lain agar konsisten).

---

## 2. Ruang Lingkup & Arsitektur (Scope & Architecture)

### A. Akar Masalah & Solusi Gap Peta Persebaran Bandara
- **Akar Masalah (Terverifikasi)**:
  - `.feature-split-layout` (`assets/css/styles.css:3998`) menggunakan `display: grid; grid-template-columns: 1fr 340px; align-items: start;`.
  - `.feature-map-canvas` (`assets/css/styles.css:4088`) memiliki tinggi statis `height: 480px`.
  - Panel detail bandara di kolom kanan (`#bandaraDetailContent`, `profil.html:1400–1458`) berisi header, 6 kotak spesifikasi, mini map `130px`, tombol Google Maps, dan deskripsi dengan total tinggi ~680–720px.
  - Perbedaan tinggi ~200px antara kolom kiri dan kanan menimbulkan ruang kosong besar di bawah peta.
- **Solusi Teknis**:
  - Tambahkan class modifier khusus `.bandara-split-layout` pada wrapper Persebaran Bandara (agar tidak mengganggu `.feature-split-layout` yang juga dipakai oleh Heatmap Bencana di `profil.html:2230`).
  - Atur `.bandara-split-layout { align-items: stretch; }` dan jadikan kolom kiri `display: flex; flex-direction: column;`.
  - Atur `.bandara-split-layout .feature-map-canvas { flex: 1; height: auto; min-height: 540px; }` di desktop, dan kembalikan `height: 420px; flex: none;` pada `@media (max-width: 992px)`.
  - Pastikan `bandaraMap.invalidateSize()` dipanggil di `assets/js/core/Profil.js` setelah panel detail bandara terbuka/berubah tinggi (menggunakan `requestAnimationFrame` / `setTimeout`), sehingga tile Leaflet selalu mengisi penuh kanvas peta tanpa area kosong/abu-abu.

### B. Penghapusan Label Internal `WIDGET ...`
- **Target Wajib (Profil Wilayah)**:
  - Hapus `<div class="fase1-badge-tag">WIDGET 8 &amp; 15 · INFRASTRUKTUR &amp; PERMUKIMAN</div>` pada `profil.html:1313` (dan rapikan `margin-top` pada `h2.card-title` di bawahnya).
- **Opsi Konsistensi (Perlu Konfirmasi User)**:
  - Ditemukan 3 badge internal serupa di tab lain pada `profil.html`:
    - `profil.html:1643` (Tab Penduduk & SDM): `WIDGET 5.0 · ANALISIS MULTI-DIMENSI`
    - `profil.html:1662` (Tab Penduduk & SDM): `WIDGET 7.0 · KOMPARASI KESEHATAN`
    - `profil.html:2163` (Tab Sosial): `WIDGET 6.0 · GAP PENDIDIKAN GENERASIONAL`
  - Direkomendasikan sekalian dihapus agar seluruh halaman `profil.html` bebas dari label internal mockup.

---

## 3. Daftar File yang Terdampak (Affected Files)
- `[ Modifikasi ]` `profil.html` — Tambah class `bandara-split-layout` & `bandara-map-col` pada bagian Persebaran Bandara (`L1367–1369`); hapus badge `WIDGET 8 & 15 · INFRASTRUKTUR & PERMUKIMAN` (`L1313`), serta opsional hapus 3 badge `WIDGET 5.0 / 6.0 / 7.0` (`L1643, L1662, L2163`).
- `[ Modifikasi ]` `assets/css/styles.css` — Tambah aturan flex-stretch untuk `.bandara-split-layout`, `.bandara-map-col`, dan `.bandara-split-layout .feature-map-canvas` (desktop & responsive mobile `<= 992px`).
- `[ Modifikasi ]` `assets/js/core/Profil.js` — Pastikan `invalidateSize()` dipanggil pada instance peta Leaflet bandara setiap kali panel detail bandara ditampilkan/diperbarui agar kanvas peta menyesuaikan tinggi baru.

---

## 4. Langkah Eksekusi (Actionable Steps)
- [x] **Tahap 1 — Konfirmasi Cakupan Badge**: Disetujui penghapusan seluruh 4 label internal `WIDGET` di `profil.html`.
- [x] **Tahap 2 — Update Markup & CSS Layout Peta Bandara**: `.bandara-split-layout`, `.bandara-map-col`, dan `.bandara-map-stage` diterapkan pada `profil.html` & `assets/css/styles.css`.
- [x] **Tahap 3 — Sinkronisasi Leaflet `invalidateSize()`**: Ditambahkan pemanggilan `bMap.invalidateSize()` di `assets/js/core/Profil.js` saat detail bandara terbuka.
- [x] **Tahap 4 — Hapus Label Internal `WIDGET`**: Seluruh 4 elemen `.fase1-badge-tag` (`WIDGET 8 & 15`, `WIDGET 5.0`, `WIDGET 7.0`, `WIDGET 6.0`) dihapus dari `profil.html`.
- [x] **Tahap 5 — Verifikasi**: Cek sintaks JS (`node --check`) & pastikan 0 sisa `.fase1-badge-tag` di `profil.html`.

---

## 5. Batasan, Risiko & Catatan Tambahan (Constraints & Edge Cases)
1. **Jangan Ubah `.feature-split-layout` Global**: Class ini dipakai bersama oleh widget *Heatmap Bencana* (`profil.html:2230`). Menggunakan modifier class `.bandara-split-layout` mencegah regresi layout di Tab Sosial/PODES.
2. **Leaflet Tile Gray-Box Risk**: Mengubah tinggi kontainer Leaflet secara dinamis (lewat `align-items: stretch` saat panel kanan memanjang) tanpa memanggil `map.invalidateSize()` akan membuat bagian bawah peta tampil abu-abu sampai user menggeser peta. Wajib panggil `invalidateSize()` setelah DOM detail bandara di-render.
3. **Posisi Legend Peta (`.feature-map-legend`)**: Pastikan posisi absolute legend tetap berada di pojok kiri bawah area peta (`#bandaraMap`), bukan melayang di atas teks petunjuk `"Klik pada titik bandara..."` di bawah peta.
