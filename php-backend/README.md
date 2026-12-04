# AksaraNetra PHP Backend

Backend API dan worker antrean untuk AksaraNetra, dibangun dengan Laravel 11 (PHP 8.3). Layanan ini menangani pembuatan job audit, pemrosesan antrean oleh worker Playwright, penyimpanan artefak, serta penyajian badge skor aksesibilitas.

## Fitur Utama

- **Mode Audit**: Mendukung `mode=single` (1 halaman) dan `mode=multi` (hingga beberapa halaman dalam satu domain).
- **Penyimpanan Job**:
  - **Lokal**: SQLite (`BACKEND_DATA_DIR/jobs.sqlite`).
  - **HA / Cloud**: PostgreSQL 16 dengan mekanisme lease (`HA_MODE=1`) agar beberapa worker tidak mengambil job yang sama.
- **Penyimpanan Artefak**:
  - **Lokal**: Folder di `BACKEND_DATA_DIR/artifacts`.
  - **Cloud**: Google Cloud Storage (`ARTIFACT_STORE=gcs`).
- **Badge Skor Publik**: Endpoint `GET /badges/{domain}.svg` (`AuditBadgeController`) dengan normalisasi prefix `www.` serta header CORS/CORP terbuka (`Access-Control-Allow-Origin: *`, `Cross-Origin-Resource-Policy: cross-origin`) agar bisa disematkan di footer situs mana pun.

## Menjalankan Secara Lokal

### 1. Konfigurasi

```bash
cd php-backend
composer install
cp .env.example .env
```

Variabel penting di `php-backend/.env`:
- `PORT=8787`, `HOST=127.0.0.1`
- `FRONTEND_ORIGINS=http://localhost:3000`
- `BACKEND_SECRET` (minimal 32 karakter untuk HMAC token)
- `BACKEND_DATA_DIR=./data`
- `AUDIT_TIMEOUT_MS=240000` (4 menit, otomatis diterapkan minimal 240 detik untuk multi-halaman)
- `RESULT_RETENTION_MS=604800000` (7 hari)
- `AUDIT_RATE_LIMIT=10` (maksimal request per IP per jam)

### 2. Jalankan API & Worker

```bash
# Terminal 1: API Server
php artisan serve --host=127.0.0.1 --port=8787

# Terminal 2: Worker antrean audit
php artisan audit:work
```

Untuk membersihkan job dan artefak yang sudah kedaluwarsa secara manual:

```bash
php artisan audit:cleanup
```

## Pengujian

```bash
# Jalankan seluruh suite PHPUnit
php vendor/bin/phpunit

# Uji alur integrasi frontend -> backend (saat server aktif)
node scripts/test-frontend-flow.mjs
```
