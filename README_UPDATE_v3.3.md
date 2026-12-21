# Aciscounting v3.3.0 — Kontak WhatsApp Pendaftar

Melanjutkan source code v3.2.0. Harga PRO Bulanan Rp49.000 dan PRO Tahunan Rp388.000, invoice transfer, upload bukti pembayaran, notifikasi email Resend, dan fitur pembukuan sebelumnya tetap dipertahankan.

## Pendaftaran FREE
- Form Daftar Gratis (/register) sekarang memerlukan nama, nama perusahaan, email, nomor WhatsApp, dan password. Kolom nomor WhatsApp memanfaatkan keyboard telepon pada HP. Ada petunjuk penggunaan nomor untuk komunikasi terkait akun dan layanan.
- Format 08..., 62..., dan +62... diterima, termasuk spasi dan tanda hubung. Contoh 0812 3456-7890 tersimpan menjadi +6281234567890.
- Nomor kosong atau tidak valid ditolak di server sebelum perusahaan/akun dibuat. Form menampilkan pesan dan mempertahankan nama, perusahaan, email, dan nomor yang diinput; password tidak ditampilkan kembali.
- Nomor tidak harus unik (misalnya satu PIC mengelola beberapa perusahaan). Validasi format bukan verifikasi kepemilikan/OTP atau jaminan nomor aktif.
- Pada saat menerbitkan invoice PRO, nomor WhatsApp akun terisi otomatis, tetapi dapat diubah sesuai PIC invoice. Invoice menyimpan snapshot kontaknya sendiri; mengubah nomor akun tidak mengubah invoice yang sudah diterbitkan.

## Platform Admin
Masuk ke https://app.aciscounting.id/platform-admin/login. Di halaman utama, bagian Kontak Pendaftar menampilkan jumlah pengguna dengan nomor terisi dan yang masih kosong. Nomor juga muncul pada daftar perusahaan/pengguna.

Klik Kelola Kontak Pendaftar (https://app.aciscounting.id/platform-admin/contacts):
- Nama, email, perusahaan, paket, jenis akun (Owner atau anggota tim), nomor WA dan waktu terdaftar.
- Pencarian nama, email, perusahaan, atau nomor (termasuk format lokal 08...).
- Filter kontak sudah terisi atau belum diisi.
- Chat WA membuka tautan WhatsApp, tanpa mengirim pesan otomatis.
- Edit nomor / Isi nomor untuk koreksi atau melengkapi akun lama. Validasi server, kontrol login platform admin, pengecekan origin dan token CSRF; akses tidak diberikan kepada pengguna FREE/PRO biasa. Nomor tidak dicetak pada laporan pembukuan. Daftar admin menggunakan no-store dan no-referrer.

Gunakan kontak untuk keperluan layanan pelanggan. Tidak ada pengiriman promosi otomatis, sinkronisasi WhatsApp API, atau verifikasi OTP dalam versi ini.

## Akun lama dan deployment
Kolom users.whatsapp ditambahkan otomatis saat startup dengan tipe VARCHAR(24) dan default kosong. Migrasi aditif untuk PostgreSQL/SQLite tidak mengubah nomor, password, perusahaan, jurnal, invoice billing, masa aktif atau konfigurasi email yang sudah ada. Akun sebelum v3.3 dan anggota yang ditambahkan oleh Owner PRO tidak diwajibkan memasukkan nomor untuk login; admin dapat mengisi kontak secara manual. Tidak ada backfill otomatis menggunakan data invoice karena nomor PIC invoice belum tentu sama dengan pemilik akun.

1. Backup PostgreSQL.
2. Ekstrak ZIP dan salin isi ke root repository GitHub yang dipakai Railway, commit/push dan redeploy.
3. Pertahankan DATABASE_URL, SECRET_KEY, COOKIE_SECURE, kredensial admin, BILLING_RESEND_API_KEY, BILLING_FROM_EMAIL dan environment variables sebelumnya. Jangan membuat database kosong.
4. Uji form pendaftaran di staging, lalu periksa daftar kontak platform admin.
5. APK WebView sebelumnya memuat halaman web yang baru; tidak perlu rebuild untuk update ini.

## Pengujian
Tes unit validasi/normalisasi kontak, pencarian, tautan WA, SQL migrasi SQLite aditif, dan regression suite v3.2; render template register/login, form invalid, admin kontak, billing dan analisis; cek sintaks Python serta JS.
Tes integrasi HTTP & startup migration keduanya disediakan di tests/test_contacts_integration.py. Belum dijalankan di lingkungan penyusunan karena SQLAlchemy/argon2/Jinja2/itsdangerous pada interpreter utama tidak lengkap. Jalankan di development atau staging:
```sh
pip install -r requirements.txt httpx==0.28.1
python -m unittest discover -s tests -v
PYTHONPATH=. python tests/render_contacts_fixtures.py
PYTHONPATH=. python tests/render_billing_fixtures.py
```
