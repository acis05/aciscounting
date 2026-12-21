# Aciscounting v3.4.0 — Emerald Navy

Update lengkap dari v3.3.0, bukan instalasi baru. Semua transaksi auto-posting, histori jurnal/stok, akun, cutoff, setting hak akses CRUD, paket FREE/PRO bulanan dan tahunan, billing transfer manual, email notifikasi, upload bukti pembayaran, dan kontak WhatsApp tetap menggunakan backend v3.3.0.

## Tampilan baru
- Sidebar navy, aksen emerald, menu aktif, sidebar desktop dapat diringkas; preferensi perangkat tersimpan lokal.
- Header perusahaan, status FREE/PRO, profil, pencarian dan mode terang/gelap.
- Pencarian global nama menu dan nomor transaksi tercatat (Ctrl+K / Cmd+K). Hasil hanya dari perusahaan aktif dan modul dengan hak View; modul khusus PRO mengikuti status paket.
- Dashboard periode bulanan, data dari jurnal: pendapatan bersih, laba bersih, saldo kas/bank, saldo piutang, tren enam bulan dan daftar transaksi terbaru. Saldo diukur sampai tanggal akhir bulan pilihan (untuk bulan berjalan sampai hari ini WIB). Perbandingan adalah terhadap bulan sebelumnya penuh; transaksi setelah tanggal akhir tidak dimasukkan pada kartu baru. Persentase tidak ditampilkan jika periode pembanding nol. Semua ringkasan/analisis lama tetap tersedia di bagian bawah.
- Shortcut transaksi mengikuti hak Create. Daftar transaksi terbaru membuka dokumen terkait, tidak membuat transaksi baru.
- Multi-tab mempertahankan form di iframe masing-masing. Tombol Kembali memilih tab yang sebelumnya aktif, bukan menutup tab. Titik oranye menandakan isian belum disimpan; tab yang menyimpan tidak dapat ditutup. Tab hanya berada di memori tab browser, bukan draft server.
- Mobile: header compact, navigasi bawah, menu drawer, tab dapat digeser, kartu baris faktur dan tombol simpan. Format qty tanpa nol berlebih dan pemisah ribuan harga/nominal dari v2.8 tetap dipakai.
- Opsi tema perusahaan Ocean/Mint/Sand/Dark tetap dapat dipilih. Preferensi terang/gelap dari header berlaku pada perangkat tersebut. Platform admin billing/kontak mendapat palet navy/emerald.

## Deploy Railway / web
1. Backup database production dan simpan source lama sebelum deploy.
2. Extract ZIP; gunakan seluruh isi project (termasuk app/static dan app/templates baru) untuk memperbarui repo Railway yang sama. **Jangan** mengganti/menghapus DATABASE_URL, SESSION_SECRET, SMTP atau variabel admin yang sudah digunakan.
3. Deploy dengan konfigurasi Railway yang sudah ada; tidak ada migrasi skema baru pada v3.4.0. Jangan menginisialisasi database baru.
4. Buka https://app.aciscounting.id/ dan cek versi 3.4.0 pada Pengaturan → Informasi Paket & Versi. Reload penuh atau login ulang bila masih melihat cache lama.
5. Uji akun perusahaan terpisah dan role terbatas; buat transaksi uji di tenant sandbox, edit, cek jurnal; buka dua tab dan ubah isian, pindah/back dan pastikan isian belum disimpan tetap ada. Uji filter periode, pencarian, laporan, billing, dan tampilan Android.

## Android
Source Android Studio 1.1.0 disediakan terpisah; APK tetap membuka alamat HTTPS production. Setelah web v3.4.0 aktif, wrapper memakai header dan navigasi mobile web, tidak menampilkan toolbar native ganda. Jika server lama atau halaman login/error, toolbar native menjadi fallback. Tombol Back sistem meminta konfirmasi sebelum keluar bila tab belum disimpan, dan menunggu bila sedang menyimpan. Tidak ada database offline.

## Pengujian
- 53 unit test Python lulus (dashboard, billing, contacts, permissions, replay, validation, equity/party ledger, analytics).
- JavaScript numeric formatter, FormData, price intelligence, workspace route dan workspace back (mock DOM) lulus.
- Render Jinja template: dashboard berisi & kosong/role terbatas, transaksi semua jenis, master, analisis bisnis, laporan piutang/hutang, billing dan registrasi/kontak.
- Python compileall, syntax JavaScript, dan parser syntax Java source Android lulus. Tes HTTP integrasi (termasuk tenant/role search) tersedia namun belum dijalankan di lingkungan ini karena SQLAlchemy/Jinja2/Argon2/itsdangerous tidak tersedia bersama pada satu interpreter. Browser Chromium tidak terpasang; uji layout visual end-to-end dan uji di HP asli masih perlu dilakukan.
- Setelah dependency tersedia, jalankan dari root project: `python -m pip install -r requirements.txt httpx==0.28.1`, `PYTHONPATH=.:tests python -m unittest discover -s tests -p "test_*.py"`, `node tests/test_workspace_back.cjs`. Untuk smoke browser gunakan Chromium dan Playwright, render fixtures dengan `PYTHONPATH=. python tests/render_number_fixtures.py ./fixtures` serta `PYTHONPATH=. python tests/render_dashboard_fixtures.py ./fixtures`, lalu `node tests/smoke_workspace_browser.cjs ./fixtures`.
