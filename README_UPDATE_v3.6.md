# Aciscounting v3.6.0 — Perbaikan login dan aktivasi platform admin

Melanjutkan v3.5.0 dengan perbaikan khusus administrator. Kuota FREE, PRO, harga, desain Emerald Navy, jurnal, data dan database tetap.

## Apa yang diperbaiki
- Sebelumnya pengguna perusahaan dan platform admin menggunakan satu cookie `session`; login/logout salah satu dapat menghapus sesi yang lain. Sekarang pengguna tetap memakai cookie lama, sedangkan admin mempunyai cookie HTTPS (sesuai COOKIE_SECURE), HttpOnly dan path khusus `/platform-admin`, dengan kunci signing terpisah yang diturunkan dari SECRET_KEY. Tidak ada bypass login, password default baru, atau kredensial di source.
- Kembali ke panel/admin Billing tanpa sesi akan menuju **/platform-admin/login**; jika aksi POST ditolak, halaman menjelaskan bahwa sesi berakhir dan aksi tidak diulang otomatis. API tetap menolak akses tak sah. Polling status yang tidak mengubah sesi tidak dapat menulis ulang cookie admin lama.
- Halaman login pengguna biasa dan admin berbeda. Pesan "Email atau password salah" pada source sebelumnya berasal dari login pengguna biasa, bukan endpoint aktivasi; sekarang error login dan error admin memiliki arahan yang sesuai, tanpa pesan COA.
- Aktivasi manual 1 bulan maupun 1 tahun memberikan status berhasil dan tanggal PRO terbaru. Sisa masa aktif tetap diperpanjang dari tanggal berakhir sebelumnya, bukan direset. Form panel lama yang sudah berhasil digunakan tidak menambah masa dua kali ketika terkirim ulang.
- Jika invoice pembayaran sedang aktif, admin wajib memproses verifikasi invoice tersebut seperti sebelumnya. Sistem menjelaskan ini secara eksplisit. Tidak mengubah aturan verifikasi pembayaran atau aktivasi dari invoice.

## Deploy dan masuk
1. Backup database, extract ZIP, update repo Railway yang sama dan redeploy. Tidak ada perubahan schema.
2. Pertahankan `DATABASE_URL`, `SECRET_KEY`, `ADMIN_EMAIL`, `ADMIN_PASSWORD` atau `ADMIN_PASSWORD_HASH` serta pengaturan email. `COOKIE_SECURE=true` untuk HTTPS. Jika password biasa dan hash sama-sama tersedia, password biasa tetap diprioritaskan. Jangan kirim password/secret melalui chat atau commit ke repo.
3. **Login admin ulang sekali** setelah deploy (cookie lama tidak digunakan untuk admin). Buka https://app.aciscounting.id/platform-admin/login langsung, bukan /login. Login pengguna biasa dapat tetap aktif pada tab lain.
4. Pilih perusahaan. Jika belum ada invoice aktif, klik Aktifkan 1 bulan atau 1 tahun, konfirmasi, dan periksa notifikasi beserta tanggal PRO di tabel. Jika invoice aktif, buka Billing & Subscription, cocokkan bukti dengan mutasi bank, lalu verifikasi.
5. Sebelum mengulang setelah error/koneksi terputus, muat ulang dan cek tanggal PRO supaya tidak mengaktifkan dua kali. Pengguna yang sedang di aplikasi sebaiknya muat ulang atau login ulang untuk melihat paket terbaru.

## Jika masih bermasalah
Pastikan URL yang terlihat benar-benar berawalan /platform-admin. Periksa Railway Variables pada service deployment yang melayani app.aciscounting.id (email admin dan password admin), lalu redeploy jika variabel diubah. Jangan mengganti SECRET_KEY jika tidak diperlukan; semua instance service harus memakai nilai konsisten. Jika error muncul setelah klik aktivasi, catat URL path, HTTP status dan log Railway terkait tanpa menyertakan password, cookie, token CSRF, atau data pelanggan. Bukti screenshot awal belum memperlihatkan URL/log sehingga penyebab pada server produksi belum dapat dipastikan.

## Pengujian
Unit test routing sesi admin/customer dengan middleware tiruan, cookie scope, polling, dan snapshot aktivasi; tes kalender billing; render template admin dan paket; sintaks Python/JS. Tes HTTP aktual dengan signed cookie dan SQLite terisolasi tersedia di tests/test_admin_activation_integration.py dan tests/test_billing_integration.py. Jalankan setelah dependency requirements.txt + httpx==0.28.1 tersedia. Uji konfigurasi Railway pada service staging sebelum deploy produksi.

Hasil lokal: 64 unit test Python (termasuk 5 unit test sesi menggunakan middleware tiruan), JavaScript, render fixture dan compile lulus. Tes HTTP integrasi belum bisa dijalankan karena dependency server seperti SQLAlchemy, itsdangerous, Argon2 dan Jinja2 tidak tersedia lengkap pada satu interpreter di lingkungan pembuatan source. Belum ada verifikasi langsung pada Railway production.
