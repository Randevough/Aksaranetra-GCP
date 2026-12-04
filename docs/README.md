# Dokumentasi AksaraNetra

AksaraNetra adalah alat audit dan perbaikan aksesibilitas web untuk portal publik di Indonesia. Aplikasi ini membantu pengelola situs mengecek kendala aksesibilitas (seperti kontras warna, label form, struktur heading, dan dukungan pembaca layar) serta menyiapkan halaman pernyataan aksesibilitas beserta badge skornya.

## Regulasi & Standar Acuan

- **UU No. 8 Tahun 2016** tentang Penyandang Disabilitas (hak akses informasi dan layanan publik).
- **PP No. 42 Tahun 2020** tentang Aksesibilitas terhadap Permukiman, Pelayanan Publik, dan Pelindungan dari Bencana bagi Penyandang Disabilitas.
- **PermenPANRB No. 11 Tahun 2024** tentang Penyelenggaraan Sistem Pemerintahan Berbasis Elektronik (SPBE) yang ramah disabilitas.
- **SNI ISO/IEC 40500** (WCAG 2.1 Level AA) sebagai standar teknis pengujian otomatis.

> Pemeriksaan otomatis mencakup sekitar 30–57% kriteria WCAG 2.1 AA. Untuk hasil yang utuh, tetap lakukan uji manual menggunakan keyboard dan pembaca layar (seperti NVDA).

## Arsitektur Singkat

1. **Frontend (`src/`)**: Aplikasi Next.js 16 (React 19 + TypeScript) di port `3000`.
   - Halaman `/periksa` untuk memasukkan URL target (mode 1 halaman atau multi-halaman) serta mencoba contoh situs per sektor (`Pemda`, `Kementerian`, `Kampus`, `RS`, `BUMN`).
   - Halaman hasil menampilkan ringkasan skor, daftar temuan, pratinjau perbaikan, serta modal **Publikasi & Badge** untuk membuat pernyataan aksesibilitas (HTML + JSON-LD / Markdown) dan menyematkan badge SVG.
2. **Backend (`php-backend/`)**: API Laravel 11 + PHP 8.3 di port `8787` yang menerima antrean audit, menyimpan hasil (SQLite lokal atau PostgreSQL HA), mengelola artefak (lokal atau GCS), dan menyajikan endpoint publik `GET /badges/{domain}.svg`.
3. **Engine (`engine/`)**: Runner Playwright + Chromium (`v0.3.0`) yang menjalankan pemeriksaan aksesibilitas (`axe-core` & `accessibility-checker-engine`), mengambil screenshot, dan menghasilkan laporan terstruktur untuk worker PHP.

## Struktur Folder

```text
.
├── src/                  # Frontend Next.js (halaman /periksa, hasil, komponen UI)
├── php-backend/          # Backend API Laravel + worker audit:work
├── engine/               # Engine audit Playwright + Chromium (v0.3.0)
├── infra/                # Konfigurasi Terraform (GCP) & monitoring
├── public/               # Aset statis publik
├── tests/                # Contract test frontend & test deployment Python
└── docs/                 # Dokumentasi proyek
```

## Menjalankan Secara Lokal

### 1. Siapkan Environment

Salin file contoh environment di root dan `php-backend/`:

```bash
cp .env.example .env.local
cp php-backend/.env.example php-backend/.env
```

Pastikan di `.env.local` mengarah ke backend lokal:

```env
NEXT_PUBLIC_AUDIT_API_URL=http://localhost:8787
NEXT_PUBLIC_BACKEND_URL=http://localhost:8787
```

Di `php-backend/.env`, nilai penting yang perlu diperhatikan:
- `PORT=8787` dan `HOST=127.0.0.1`
- `FRONTEND_ORIGINS=http://localhost:3000`
- `BACKEND_SECRET` minimal 32 karakter
- `AUDIT_TIMEOUT_MS=240000` (disarankan 4 menit untuk audit multi-halaman)

### 2. Install Dependency

```bash
# Root (Next.js)
npm install

# Engine (Playwright + Chromium)
npm run engine:install

# PHP Backend
cd php-backend && composer install
```

### 3. Jalankan 3 Proses Utama

Buka 3 terminal terpisah:

```bash
# Terminal 1: Frontend Next.js (http://localhost:3000)
npm run dev

# Terminal 2: PHP Backend API (http://127.0.0.1:8787)
cd php-backend && php artisan serve --host=127.0.0.1 --port=8787

# Terminal 3: Worker antrean audit
cd php-backend && php artisan audit:work
```

Atau jalankan semuanya lewat Docker Compose:

```bash
docker compose up --build
```

## Verifikasi & Pengujian

```bash
# Type-check & lint frontend
npx tsc --noEmit
npm run lint

# Contract test frontend
npm run test:frontend

# Unit & integration test engine
cd engine && npm test

# Test PHP backend
cd php-backend && php vendor/bin/phpunit
```
