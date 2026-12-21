# Aciscounting v3.6.1 — Fix Origin Admin Railway

## Penyebab
Pesan **Origin permintaan tidak valid** pada v3.6.0 muncul sebelum pengecekan email/password. Guard sebelumnya mengharuskan Origin browser sama persis dengan host/protokol hasil request internal/reverse proxy. Railway dapat memberikan nilai berbeda untuk host dan TLS; permintaan yang sah dari HTTPS bisa ditolak.

## Perbaikan
- Origin HTTPS resmi **https://app.aciscounting.id** diizinkan melalui konfigurasi sisi server, tanpa mengandalkan Host/X-Forwarded-* dari permintaan. Domain Railway service yang dikonfigurasi melalui RAILWAY_PUBLIC_DOMAIN juga diizinkan secara persis, tanpa wildcard.
- Origin asing, null, protokol/port tidak sesuai, URL dengan userinfo, dan host tiruan tetap ditolak. Bila Origin tidak tersedia, cek Referer, atau periksa token CSRF form sesi apabila keduanya tidak tersedia. Origin yang secara eksplisit salah tidak bisa dilewati dengan token.
- Semua POST admin yang mengubah data (termasuk logout, suspend, reset, downgrade) memiliki token CSRF. Token pada billing/aktivasi tetap wajib.
- Sesi admin lama tidak berlaku setelah update; penggantian email/password admin dalam Railway juga membatalkan sesi admin lama. Password tidak ditambahkan ke source atau cookie; cookie menyimpan penanda HMAC menggunakan secret server.
- Tidak ada perubahan struktur database, kuota FREE, harga PRO, alur verifikasi bank, atau kalkulasi masa berlaku.

## Langkah update Railway
1. **Ganti ADMIN_PASSWORD dengan password baru yang kuat dan unik** jika password sebelumnya telah terlihat pada tangkapan layar. Jangan mengirim password baru melalui chat. ADMIN_EMAIL tetap gunakan email admin yang Anda tetapkan; bila ADMIN_PASSWORD dan ADMIN_PASSWORD_HASH keduanya ada, password biasa tetap diutamakan.
2. Backup database. Extract ZIP dan update repository/service Railway yang sama. Pertahankan DATABASE_URL, SECRET_KEY, konfigurasi notifikasi, dan COOKIE_SECURE=true. Redeploy.
3. Buka browser baru/tab incognito, buka URL **https://app.aciscounting.id/platform-admin/login**, masuk sebagai admin. Untuk domain ini, **tidak perlu menambahkan variabel baru**. Jika memang menggunakan alias HTTPS lain milik Anda, tambahkan Railway Variable `ADMIN_ALLOWED_ORIGINS` dengan nilai origin lengkap seperti `https://admin.example.com` (beberapa origin dipisahkan koma, tanpa wildcard; gunakan domain yang Anda miliki), lalu redeploy.
4. Buka perusahaan yang ingin diaktifkan; cek tanggal PRO sebelum klik. Jika tidak ada invoice aktif, pilih Aktifkan 1 bulan/1 tahun. Jika ada invoice aktif, gunakan verifikasi invoice; jangan menambah masa dua kali. Periksa notifikasi berhasil serta kolom PRO sampai.
5. Jika masih ditolak, kirim tangkapan layar error dan **alamat URL/path** (jangan sertakan password, cookie, atau token); ambil status HTTP/log Railway tanpa nilai secret. Pastikan versi 3.6.1 sudah benar-benar terdeploy.

## Uji
- Regresi origin browser HTTPS dengan Host internal dan X-Forwarded-Proto HTTP: diterima, termasuk domain publik Railway yang eksplisit.
- Domain asing, host/forwarded-host palsu, suffix palsu, port/protokol keliru, Origin null, Referer asing dan asal cross-site: ditolak.
- CSRF fallback dan rotasi kredensial, sesi admin/pelanggan terpisah, perhitungan aktivasi paket bulanan/tahunan.
- HTTP integration test (SQLite, TestClient dan cookie signed) tersedia dengan simulasi reverse proxy. Jalankan dengan requirements.txt dan httpx==0.28.1 pada staging.

Rujukan desain: OWASP CSRF Prevention Cheat Sheet, bagian Identifying the Target Origin (konfigurasi origin publik sisi server di belakang proxy).

Hasil lokal: 70 unit test Python, pemeriksaan sintaks Python/JavaScript, 5 rangkaian tes JavaScript, dan render template berhasil. Tes HTTP dengan dependency lengkap belum dijalankan karena SQLAlchemy, itsdangerous, Jinja2 dan Argon2 tidak terpasang bersama pada interpreter di lingkungan ini. Belum diuji langsung pada Railway production.
