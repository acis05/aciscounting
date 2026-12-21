# aciscounting.id v3.1.0 — Billing & Subscription Management

Melanjutkan v3.0 (Smart Audit, Price Intelligence, Ke Mana Uang Saya?). Paket PRO tetap **Rp388.000/tahun/perusahaan**. Pembelian dilakukan dengan transfer bank dan verifikasi admin, bukan payment gateway. Jurnal akuntansi pelanggan tidak berubah akibat transaksi subscription platform.

## Pelanggan (Owner perusahaan)
1. Buka **Pengaturan → Upgrade ke PRO**, isi nama perusahaan/PT, nama PIC, WhatsApp. Email memakai email akun Owner. Klik **Buat invoice PRO**.
2. Invoice bernomor unik otomatis muncul, bisa diunduh PDF. Satu invoice aktif per perusahaan untuk mencegah duplikasi. Invoice menyimpan snapshot identitas, harga dan rekening, sehingga perubahan pengaturan admin tidak mengubah invoice lama.
3. Rekening awal sesuai data yang diberikan:
   - Bank BCA
   - No. 7015-888-938
   - Atas nama Aneka Cipta Informasi Solusind
   - Email bantuan/notifikasi: info@acisindonesia.com
4. Transfer sesuai invoice. Upload bukti pembayaran (JPG, PNG, WebP atau PDF; maks. 5 MB/file), isi nama pengirim dan tanggal transfer, kemudian kirim. Status menjadi **Menunggu verifikasi**. Invoice dan tampilan menampilkan “Aktivasi paket PRO maksimal 1×24 jam setelah bukti pembayaran diterima, dengan syarat pembayaran berhasil diverifikasi.”
5. Bila admin meminta perbaikan, lihat alasannya dan unggah ulang. Riwayat bukti sebelumnya tetap tercatat. Maksimum lima unggahan per invoice. Jika belum transfer/mengirim bukti, invoice dapat dibatalkan sendiri. Jika sudah upload, hubungi admin untuk pembatalan agar pembayaran tidak terabaikan.
6. Setelah disetujui, lihat masa aktif baru. Klik tautan **Muat ulang aplikasi untuk membuka fitur PRO dan melihat masa berlaku** agar navigasi multi-tab/header menyesuaikan paket terbaru. Simpan transaksi pada tab lain sebelum memuat ulang.
7. Paket aktif diperpanjang mulai sehari setelah tanggal akhir, sehingga sisa masa berlaku lama tidak hilang. Paket kedaluwarsa/FREE berlaku sejak tanggal verifikasi (12 bulan kalender, tanggal akhir inklusif). Contoh aktivasi 19 Desember 2026 berlaku sampai 18 Desember 2027. Tahun kabisat ditangani.

Pemilik bisnis yang belum menjadi Owner hanya dapat melihat informasi paket, bukan invoice, kontak atau bukti pembayaran. Langganan platform tidak dicatat sebagai penjualan atau pembelian di buku perusahaan pelanggan.

## Administrator platform
1. Login seperti biasa pada **https://app.aciscounting.id/platform-admin/login** menggunakan konfigurasi ADMIN_EMAIL / ADMIN_PASSWORD atau ADMIN_PASSWORD_HASH yang sudah ada. Email info@acisindonesia.com adalah alamat bantuan/notifikasi, **bukan perubahan login admin**.
2. Buka **Billing & Subscription → Buka Monitoring Pembayaran** atau /platform-admin/billing.
3. Lihat badge jumlah permintaan menunggu verifikasi, yang melewati 24 jam, menunggu bayar, serta nominal invoice yang disetujui bulan ini. Badge diperbarui setiap 30 detik selama dashboard admin terbuka; muat ulang daftar untuk melihat baris terbaru. Tidak ada push notification saat aplikasi tertutup.
4. Klik **Verifikasi**, lihat data pelanggan, unduh bukti, dan **cocokkan dengan mutasi rekening BCA**. Screenshot/PDF sendiri tidak membuktikan dana telah masuk; jangan menyetujui sebelum cocok.
5. Masukkan referensi mutasi bank yang unik (gunakan identitas transaksi yang sama untuk setiap pemeriksaan pembayaran yang sama), centang konfirmasi, klik **Verifikasi & Aktifkan PRO 1 Tahun**. Sistem mengunci perusahaan dan invoice selama transaksi database, mencegah klik ganda menambah masa aktif dua kali, serta menolak referensi mutasi atau file bukti identik yang sudah dipakai untuk invoice lain. Perbedaan file tidak membuktikan pembayaran berbeda; tetap cek mutasi.
6. Jika bukti kurang jelas, klik **Minta upload ulang** disertai catatan. Jika pembayaran tidak valid atau persoalan pembayaran sudah diselesaikan, admin dapat menolak dan membatalkan invoice. Tidak ada refund bank otomatis.
7. Pengaturan rekening dan email dapat diubah di bagian bawah dashboard Billing. Invoice lama tetap memakai rekening yang tercetak. Pengaturan awal menggunakan data di atas.
8. Aktivasi manual tanpa invoice tetap tersedia untuk kasus lama/offline; jika perusahaan mempunyai invoice aktif, tindakan tersebut dialihkan ke verifikasi invoice agar tidak terjadi aktivasi ganda.

## Email — sengaja belum diaktifkan
Tanpa SMTP atau API email, aplikasi tidak bisa benar-benar mengirim email dari alamat info@acisindonesia.com. Karena pengguna memilih menunda konfigurasi layanan email, versi ini menyediakan invoice PDF di aplikasi, status invoice, dan notifikasi dashboard. Email yang belum dikonfigurasi tercatat dengan status “Belum dikonfigurasi”; sistem tidak berpura-pura telah mengirim.

Integrasi SMTP TLS opsional sudah disiapkan untuk nanti: invoice PDF ke email Owner, notifikasi ke email admin saat bukti diunggah, serta hasil verifikasi ke Owner. Jangan memasukkan kredensial ke Git. Setelah memiliki penyedia SMTP yang aktif dan sender terverifikasi, isi variabel Railway:
- BILLING_SMTP_HOST, BILLING_SMTP_PORT (587 STARTTLS / 465 SSL)
- BILLING_SMTP_MODE=starttls atau ssl
- BILLING_SMTP_USER, BILLING_SMTP_PASSWORD
- BILLING_FROM_EMAIL (sender yang diizinkan penyedia)
- Alamat penerima notifikasi diatur dari dashboard Billing.

Pengiriman gagal tidak membatalkan invoice, bukti atau aktivasi yang sudah disimpan. Admin dapat mencoba kirim ulang notifikasi terkini dari detail invoice setelah konfigurasi. Tidak ada scheduler email atau push notification latar belakang pada versi ini.

## Penyimpanan dan keamanan
- Empat tabel baru: billing_settings, billing_invoices, billing_proofs, billing_emails. Dibuat oleh migrasi create_all yang sudah dipakai aplikasi; tidak menghapus/menulis ulang tabel lama.
- Bukti pembayaran disimpan sebagai BLOB di PostgreSQL, bukan filesystem Railway sementara. Bukti dapat diunduh hanya oleh Owner dari perusahaan terkait atau platform admin. File diperiksa ekstensi aktual dari signature dasar, dibatasi ukuran, dan diberikan sebagai attachment, bukan disajikan inline. Pemeriksaan ini bukan antivirus; buka bukti dengan viewer yang aman. Proteksi juga backup database karena berisi lampiran/kontak.
- Semua POST billing memakai CSRF token dan role checks; proses upload/review memakai company lock dan row lock, ref mutasi unik serta hash bukti yang sudah disetujui. Harga paket berasal dari server, bukan form.
- Maksimal tiga invoice baru per perusahaan dalam 24 jam. Invoice tidak otomatis kedaluwarsa sehingga admin tidak kehilangan permintaan pembayaran yang perlu ditinjau.
- Akun admin yang sudah ada tetap digunakan. Gunakan SECRET_KEY kuat, COOKIE_SECURE=true dan kredensial admin yang aman.

## Deploy
Backup PostgreSQL. Ekstrak ZIP, salin file ke root repo GitHub v3.0, commit, push dan redeploy Railway; pertahankan konfigurasi DB, domain, SECRET_KEY, dan akun admin yang ada. Tabel billing baru dibuat saat startup. Uji dengan database staging dan satu invoice nominal simulasi (jangan melakukan transfer sungguhan untuk uji software).
APK WebView sebelumnya memuat perubahan dari app.aciscounting.id. Source Android lama sudah memiliki file chooser dan download listener, tetapi uji unggah/unduh di perangkat nyata setelah deploy.

## Pengujian
Lulus: 44 unit test Python (7 tes billing baru), pengujian JS formatter dan FormData, allowlist workspace, dan perbandingan harga; compile Python, sintaks JS, render template asli untuk semua status billing (customer/admin), laporan dan transaksi; invoice PDF dibuat dan teksnya diverifikasi dengan pdftotext.

Tes integrasi HTTP baru di tests/test_billing_integration.py mencakup pembuatan invoice, isolasi tenant, file privat, verifikasi/revisi, klik ganda, dan penggunaan bukti duplikat. Pengujian HTTP/database dan browser nyata belum dijalankan di lingkungan ini (SQLAlchemy/Jinja2/argon2/itsdangerous tidak tersedia pada interpreter utama dan Chromium tidak tersedia). Jalankan pada development/staging:
```sh
pip install -r requirements.txt httpx==0.28.1
python -m unittest discover -s tests -v
PYTHONPATH=. python tests/render_billing_fixtures.py
node tests/test_number_format.cjs
node tests/test_number_formdata.cjs
node tests/test_workspace_routes.cjs
node tests/test_price_intelligence_js.cjs
```
