# Panduan Pengujian AksaraNetra Engine

Panduan singkat untuk menguji engine AksaraNetra (`v0.3.0`) dan memverifikasi hasil pembacaannya di komputer lokal.

## 1. Persiapan

Pastikan Node.js dan Chromium untuk Playwright sudah terpasang:

```bash
cd engine
npm install
npx playwright install chromium
```

## 2. Menjalankan Test Otomatis

```bash
# Semua test
npm test

# Test cepat
npm run test:fast
```

## 3. Uji Engine & Output Reader

Untuk menjalankan engine secara langsung dan menghasilkan file pratinjau `engine/output/reader.html`:

```bash
npm run test:engine
```

Setelah selesai, kamu bisa membuka `engine/output/reader.html` di browser atau menguji alur lengkapnya langsung melalui aplikasi Next.js di `http://localhost:3000` (pastikan backend PHP dan worker `audit:work` sedang berjalan).
