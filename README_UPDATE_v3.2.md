# Aciscounting v3.2.0 — PRO Bulanan, Tahunan & Notifikasi Email

Melanjutkan v3.1, semua fitur pembukuan tetap tersedia sesuai hak akses dan paket. PRO Bulanan **Rp49.000/bulan**, PRO Tahunan **Rp388.000/tahun**, per perusahaan. Kedua paket memiliki fitur PRO yang sama. Tahunan menghemat Rp200.000 (sekitar 34%) dibanding 12 pembelian bulanan.

## Pelanggan
- Pengaturan → Upgrade ke PRO: pilih Bulanan/Tahunan, isi nama perusahaan/PT, PIC, nomor WhatsApp, lalu terbitkan invoice. Email memakai alamat akun Owner. Harga, jenis paket, dan rekening disimpan di server.
- Invoice PDF mencantumkan paket, periode, harga, rekening BCA 7015-888-938 a.n. Aneka Cipta Informasi Solusind (atau pengaturan rekening baru), serta target aktivasi 1×24 jam setelah bukti masuk dan pembayaran berhasil diverifikasi. Jika layanan email diaktifkan, invoice juga dikirim lewat email.
- Transfer bank dan unggah bukti. Status langsung menjadi Menunggu verifikasi. Jika gagal mengirim email, bukti tetap tersimpan. Satu invoice terbuka per perusahaan; ganti paket dengan membatalkan invoice yang belum dibayar/diunggah. Jangan membatalkan invoice yang sudah ditransfer.
- Masa aktif dihitung dari tanggal persetujuan atau sehari setelah masa aktif sebelumnya berakhir jika masih aktif. Bulanan menggunakan bulan kalender, bukan 30 hari tetap. Contoh mulai 20 Desember 2026, aktif sampai 19 Januari 2027 (inklusif); jika tanggal 31 tidak ada di bulan berikutnya, akhir masa berlaku mengambil hari terakhir bulan tersebut. Tahunan mengikuti aturan tahun kalender yang sama. Sisa hari aktif tidak hangus; pembelian paket lain memperpanjang PRO yang sama.
- Tidak ada auto-debit atau aktivasi sebelum admin memverifikasi mutasi bank. Pengguna dapat membuat invoice baru untuk memperpanjang.

## Admin
- Masuk ke https://app.aciscounting.id/platform-admin/login seperti biasa. Pilih Billing & Subscription → Buka Monitoring Pembayaran.
- Filter status dan paket Bulanan/Tahunan. Detail invoice menampilkan jenis paket, nominal, kontak dan bukti. Cocokkan bukti dengan mutasi bank sebenarnya (jangan hanya mempercayai screenshot). Masukkan referensi transaksi bank unik, centang konfirmasi, lalu klik "Verifikasi & Aktifkan PRO 1 bulan" atau "1 tahun" sesuai invoice. Durasi berasal dari invoice di database; klik ganda tidak menambah masa aktif dua kali.
- Untuk aktivasi khusus tanpa invoice (offline/legacy), halaman daftar perusahaan juga menyediakan tombol Aktifkan 1 bulan dan Aktifkan 1 tahun. Jika ada invoice terbuka, diarahkan ke verifikasi invoice; hindari mengulang pemberian akses manual tanpa invoice karena setiap tindakan tersebut menambah waktu.
- Email tujuan default info@acisindonesia.com, dapat diperbarui di bagian pengaturan rekening dan email di dashboard Billing. Alamat ini bukan perubahan kredensial login admin.
- Badge permintaan dan yang lewat 24 jam diperbarui setiap 30 detik saat halaman admin terbuka. Email dapat menjadi pengingat saat dashboard tidak dibuka.

## Cara mengaktifkan email di Railway
Integrasi Resend HTTPS sudah disiapkan. SMTP biasa tetap didukung untuk deployment yang mengizinkannya, tetapi Railway membatasi outbound SMTP pada paket Free/Trial/Hobby. HTTPS tidak memerlukan server SMTP sendiri.

1. Buat akun di https://resend.com/.
2. Di https://resend.com/domains, tambahkan domain pengirim yang Anda kelola, misalnya aciscounting.id. Tambahkan record DNS yang diberikan Resend di pengelola DNS domain, lalu tunggu status Verified. Jangan hapus/ganti MX email yang sudah ada; ikuti record dan nama subdomain yang diberikan Resend.
3. Pada API Keys, buat key dengan izin Sending access, dibatasi ke domain pengirim tersebut. Simpan key secara privat. Jangan taruh di GitHub atau bagikan melalui chat.
4. Di Railway → project Aciscounting → service web (FastAPI) → Variables, atur dua variabel:
   - BILLING_RESEND_API_KEY: key Resend asli (re_...)
   - BILLING_FROM_EMAIL: billing@aciscounting.id (contoh; harus menggunakan domain pengirim yang sudah verified)
5. Redeploy service web. Buka platform admin → Billing & Subscription. Banner menampilkan Resend HTTPS dan email penerima. Klik Kirim email tes, lalu cek Inbox dan Spam email info@acisindonesia.com. Status “diterima penyedia” berarti API menerima permintaan, bukan jaminan email sudah masuk inbox.
6. Uji invoice simulasi dan upload bukti uji di staging. Setiap unggahan bukti yang berhasil disimpan, termasuk unggah ulang atas permintaan admin, memicu pengiriman email ke penerima yang dikonfigurasi. Email mencantumkan nomor invoice, perusahaan, paket, nominal, dan tautan review admin. Bukti pembayaran tidak dilampirkan ke email admin; admin login untuk mengaksesnya.
7. Sistem juga mengirim invoice PDF dan hasil review ke email Owner. Permintaan pengiriman dicatat di database. Jika pengiriman gagal/tidak dikonfigurasi, buka detail invoice untuk mencoba kirim ulang notifikasi terbaru yang sesuai status. Tidak ada scheduler retry otomatis atau push notification perangkat pada versi ini. Pengiriman gagal tidak menghapus pembayaran atau membatalkan aktivasi. Resend menggunakan idempotency key per notifikasi untuk membantu mencegah pengiriman ulang duplikat, dalam jendela deduplikasi penyedia.

Dokumentasi resmi: https://docs.railway.com/guides/outbound-networking dan https://resend.com/docs/send-with-python serta https://resend.com/docs/dashboard/domains/introduction.

## Deploy & migrasi
Backup PostgreSQL sebelum deploy. Ekstrak ZIP, salin isi ke root repo GitHub yang digunakan Railway, commit, push, dan deploy. Pertahankan DATABASE_URL, SECRET_KEY, COOKIE_SECURE, kredensial admin, dan konfigurasi lainnya. Jangan mengganti database atau membuat database kosong. Startup menambahkan kolom billing_cycle pada billing_invoices dengan default annual (untuk SQLite dan PostgreSQL). Invoice v3.1 semuanya tahunan, sehingga data harga, status, bukti, dan tanggal aktif lama tidak diubah. Tidak perlu rebuild APK WebView untuk perubahan web ini; uji alur transfer dan unggahan di perangkat setelah deployment.

## Uji
Uji unit kalender, nominal, PDF, dan permintaan Resend dengan respons tiruan; render template customer/admin untuk semua status dan kedua paket. Pengiriman email sungguhan belum diuji karena API key dan domain verified belum tersedia. Uji integrasi HTTP/database dan browser nyata perlu dijalankan di staging dengan dependensi lengkap; paket ini menyertakan test integrasi monthly/annual, deduplikasi persetujuan, pengiriman notifikasi, dan akses admin.

```sh
pip install -r requirements.txt httpx==0.28.1
python -m unittest discover -s tests -v
PYTHONPATH=. python tests/render_billing_fixtures.py
node tests/test_number_format.cjs
node tests/test_number_formdata.cjs
node tests/test_workspace_routes.cjs
node tests/test_price_intelligence_js.cjs
```
