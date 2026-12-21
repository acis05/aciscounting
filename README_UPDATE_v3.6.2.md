# Aciscounting.id v3.6.2 — Fix Login / Aktivasi Admin Origin null

## Penyebab dan perubahan

v3.6.1 mengizinkan domain HTTPS resmi, tetapi halaman login admin dan middleware
mengirim kebijakan `Referrer-Policy: no-referrer`. Untuk pengiriman form HTML
POST, browser dapat mengubah header Origin menjadi `null` karena kebijakan itu
sendiri. Validasi v3.6.1 menolaknya sebelum memeriksa email/password.
Lihat MDN: https://developer.mozilla.org/en-US/docs/Web/HTTP/Reference/Headers/Referrer-Policy#effect_on_the_origin_header

v3.6.2 menggunakan `strict-origin` untuk seluruh respons admin, menghindari
pengiriman path/query sebagai referrer. Permintaan dengan Origin null atau tidak
dikirim tetap harus memiliki token keamanan CSRF yang cocok dengan sesi admin
yang ditandatangani server. Metadata cross-site/same-site yang bertentangan
pada permintaan tanpa origin eksplisit yang tepercaya tetap ditolak. Domain
eksplisit di luar allowlist, Origin rusak, token kosong/salah, dan sesi admin
tidak sah tetap ditolak. Seluruh 11 route POST admin (termasuk login, aktivasi
bulanan dan tahunan, downgrade, konfirmasi/verifikasi, kontak, reset, suspend,
pengaturan, email dan logout) memakai satu penjaga origin + CSRF.

Halaman login/error menampilkan versi v3.6.2 untuk memastikan deployment terbaru.
Galat Origin memberikan asal yang dinormalisasi dan tipe permintaan tanpa
path, query, cookie, token, email, atau password. Galat token memiliki petunjuk
yang berbeda dari galat kredensial.

Tidak ada perubahan schema database, harga subscription, batas FREE/PRO,
fitur akuntansi, format invoice, atau APK WebView.

## Deploy ke Railway

1. Backup database. Ekstrak ZIP ini ke repository/project yang sama, commit
   dan push perubahan. Tunggu deployment Railway sukses.
2. Pertahankan `DATABASE_URL`, `SECRET_KEY` (rahasia acak yang stabil), 
   `COOKIE_SECURE=true`, `ADMIN_EMAIL`, password admin **yang baru** dan
   konfigurasi billing/email yang sudah ada. Jangan reset database atau
   mengganti password lagi hanya karena galat Origin.
3. Buka tab incognito/private atau browser baru langsung ke:
   https://app.aciscounting.id/platform-admin/login
   Pastikan tampilan brand menyebut **v3.6.2**. Gunakan akun admin di Railway,
   bukan akun perusahaan. Cookie harus diizinkan.
4. Coba aktivasi paket 1 bulan atau 1 tahun sesuai kebutuhan. Periksa status
   PRO dan tanggal berakhir setelah berhasil. Jangan ulangi aktivasi yang telah
   sukses, karena tindakan baru yang dikonfirmasi menambah durasi.
5. Untuk app.aciscounting.id **tidak perlu menambah variable baru**. Jika
   memakai custom domain HTTPS lain yang Anda miliki, daftarkan origin tepat
   (tanpa path) pada `ADMIN_ALLOWED_ORIGINS` dengan koma sebagai pemisah.
   Jangan gunakan wildcard atau menonaktifkan validasi.
6. Jika masih gagal, catat versi yang tampil, URL dari address bar, pesan
   lengkap termasuk diagnostik Asal dan tipe permintaan. Bila galat berubah
   menjadi form/token, muat ulang login dan pastikan cookie aktif serta
   SECRET_KEY sama di setiap instance. Jangan bagikan password, cookie, atau
   token. Bila v3.6.1 masih terlihat, deployment belum menggunakan versi ini.

## Verifikasi lokal

- 73 unit test Python lulus (termasuk regresi Origin null, keamanan token,
  origin asing, rotasi admin, middleware dan seluruh 11 route POST).
- 5 rangkaian tes JavaScript lulus; semua fixture render HTML lulus.
- Compile Python berhasil.
- Tes HTTP integrasi dengan SQLite sudah diadaptasi untuk mendapatkan token
  login dan menguji Origin null pada login/aktivasi bulanan/tahunan. Belum
  dijalankan di lingkungan ini karena dependensi SQLAlchemy, Argon2 dan
  itsdangerous tidak terpasang. Chromium lokal tidak tersedia. Deployment
  Railway, browser aktual dan database produksi belum diuji.
- Setelah menginstal requirements dan httpx, jalankan:
  `PYTHONPATH=.:tests python -m unittest test_admin_activation_integration test_billing_integration test_contacts_integration`
