# AksaraNetra Engine (`v0.3.0`)

Engine audit aksesibilitas berbasis Node.js, Playwright, dan Chromium. Engine ini dipanggil oleh worker PHP (`php artisan audit:work`) untuk membuka halaman target, menjalankan aturan WCAG 2.1 AA, mengambil screenshot, dan mengembalikan data temuan terstruktur.

## Cara Kerja Singkat

1. Membuka URL target di Chromium headless dengan Playwright.
2. Menjalankan pemeriksaan otomatis menggunakan `@axe-core/playwright` dan `accessibility-checker-engine`.
3. Mengekstrak struktur pembacaan (menggunakan `@mozilla/readability`) serta memeriksa dokumen PDF jika ditemukan.
4. Menyimpan hasil JSON dan artefak gambar untuk dibaca oleh backend.

## Instalasi & Pengujian

```bash
cd engine
npm install
npx playwright install chromium

# Jalankan seluruh unit & integration test
npm test

# Jalankan test cepat (tanpa integration test penuh)
npm run test:fast

# Uji engine terhadap target contoh dan hasilkan output/reader.html
npm run test:engine

# Uji pembaca layar / reader output
npm run test:reader
```
