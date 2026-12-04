# Panduan Pengujian Manual dengan NVDA

Panduan ini membantu kamu memverifikasi hasil audit AksaraNetra secara langsung menggunakan pembaca layar **NVDA** di Windows.

## Persiapan

1. Pasang [NVDA](https://www.nvaccess.org/download/) jika belum ada.
2. Jalankan aplikasi Next.js (`http://localhost:3000`), PHP Backend (`http://127.0.0.1:8787`), dan `php artisan audit:work`, atau jalankan `npm run test:engine` di folder `engine/` untuk membuka `engine/output/reader.html`.

## Daftar Periksa NVDA

Saat menguji halaman hasil di `http://localhost:3000` atau `engine/output/reader.html`:

- **Navigasi Landmark**: Tekan `D` di NVDA untuk berpindah antar landmark (`main`, `navigation`, `banner`). Pastikan area utama langsung terbaca.
- **Struktur Heading**: Tekan `H` untuk melompat antar heading. Pastikan urutan heading (`h1` -> `h2` -> `h3`) logis dan tidak melompat tanpa alasan.
- **Tautan & Tombol**: Tekan `K` (tautan) atau `B` (tombol). Pastikan setiap elemen punya label yang jelas—hindari teks generik seperti *"klik di sini"*.
- **Form & Input**: Tekan `F` untuk berpindah antar input. Pastikan label form terbaca sebelum kotak input, dan pesan error langsung diumumkan saat validasi gagal.
- **Gambar**: Tekan `G` untuk mengecek gambar. Pastikan gambar informatif punya `alt` yang menjelaskan isi gambar, dan gambar dekoratif diabaikan (`alt=""`).
- **Pintasan keyboard**: Pastikan seluruh modal, tab, dan tombol aksi bisa dibuka serta ditutup hanya dengan `Tab`, `Enter`, `Space`, dan `Esc`.
