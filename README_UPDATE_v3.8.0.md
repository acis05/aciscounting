# aciscounting.id v3.8.0 — Easy Start

Berbasis v3.7.1. Tujuannya meningkatkan aktivasi pengguna baru tanpa mengubah alur kerja pelanggan lama.

## Yang berubah

- **Hanya owner yang mendaftarkan akun baru sejak v3.8.0** memiliki status onboarding pending. Login pengguna lama (FREE/PRO), akun tambahan, perusahaan yang sudah memiliki tanggal mulai atau transaksi, serta akun yang sudah PRO tidak diarahkan ke panduan otomatis. Pengguna baru dapat melewati panduan. Setelah pilihan dibuat, panduan tidak dipaksakan lagi. Panduan tetap bisa dibuka dari menu profil. Akun FREE lama yang benar-benar belum mempunyai transaksi/tanggal mulai mendapat undangan kecil di dashboard, bukan pop-up/redirect.
- Mode Simpel atau Lengkap tersimpan per pengguna. Mode Simpel merapikan menu, bukan mengubah paket atau hak akses. Kembalikan ke Mode Lengkap dari sidebar / profil → Mode tampilan. Pengguna lama tetap Mode Lengkap, kecuali memilih sendiri. Beralih mode/panduan membuka halaman utama; simpan tab transaksi yang sedang dikerjakan terlebih dahulu.
- Form transaksi cepat untuk pendapatan tunai atau pembayaran beban operasional, dan faktur penjualan satu baris. Faktur dapat menggunakan pelanggan/barang/jasa yang sudah tersedia, atau membuat pelanggan/jasa baru berdasarkan data yang benar-benar diberikan. Barang persediaan baru dan transaksi yang lebih kompleks tetap memakai formulir lengkap. PPN tersedia 0, 11, 12% mengikuti pilihan pada formulir sebelumnya. Pilih sesuai kebutuhan bisnis.
- Form cepat memakai validasi tenant, COA, periode terkunci, kuota, jurnal otomatis, perhitungan ulang stok dan AVERAGE yang sama. Pembuatan pelanggan/jasa dan faktur berada dalam satu transaksi database; kegagalan faktur membatalkan master baru. Nomor otomatis menggunakan nonce formulir untuk mengurangi risiko pengiriman ganda; nomor kustom juga diperiksa unik.
- Setelah simpan, pengguna melihat konfirmasi nyata dan akses ke daftar, laporan (sesuai hak akses), serta cetak invoice. Tanggal mulai pakai tetap tersedia untuk pengisian saldo awal; tidak diubah otomatis.
- Demo contoh baca-saja: ringkasan, faktur, surat jalan, stok, laba rugi/neraca dan jurnal. Demo memakai contoh tetap tanpa memasukkan data ke database pembukuan, mengonsumsi kuota, atau berpura-pura sebagai faktur sah. Cetak contoh diberi label simulasi.
- Panel admin: ringkasan aktivasi 30 hari untuk pendaftar sejak versi ini, detail halaman terlihat, mulai mengisi formulir, transaksi berhasil, laporan, demo, kategori kendala (bukan pesan yang menyebut data transaksi), perangkat dan kunjungan kembali di hari berbeda dalam 7 hari pertama. Pembagi metrik kembali adalah pendaftar yang sudah melewati 7 hari observasi. Tahap ini dapat dijalankan tidak berurutan; kunjungan langsung ke formulir tidak perlu membuka dashboard. Riwayat pengaturan lama tetap ditampilkan terpisah sebagai checklist opsional. Browser tanpa JavaScript mungkin tidak mengirim event tampilan. Event tampilan/form hanya menyimpan pengenal modul yang telah diizinkan, kategori perangkat dan timestamp, tidak menyalin isi field, nominal ataupun password. Data lama sebelum v3.8.0 tidak dapat dipulihkan menjadi event baru.
- Harga dan kuota tidak berubah (FREE dan PRO saja). Rincian Mutasi Stok FREE/PRO, Rincian Valuasi Persediaan PRO, Smart Bank Reconciliation PRO, 2.000 faktur gabungan/bulan PRO, maks. 3 pengguna & 10 gudang PRO.

## Deploy Railway (upgrade dari versi sebelumnya)

1. Backup database PostgreSQL Railway sebelum mengganti source.
2. Extract ZIP dan unggah isi folder root ke repository GitHub yang sama (termasuk folder app dan file railway.json/requirements.txt).
3. Redeploy service aplikasi yang sama. Jangan hapus atau buat ulang database. Variabel lingkungan yang sekarang digunakan, termasuk DATABASE_URL, SECRET_KEY, ADMIN_EMAIL, ADMIN_PASSWORD/ADMIN_PASSWORD_HASH, ADMIN_ALLOWED_ORIGINS dan konfigurasi email, dipertahankan. Tidak diperlukan variabel baru.
4. Saat proses startup, SQLAlchemy create_all membuat tabel tambahan user_experiences bila belum ada. Tidak ada backfill onboarding ke pengguna lama atau perubahan saldo/jurnal. Pastikan role database memiliki izin CREATE TABLE (seperti deployment sebelumnya).
5. Pastikan /health memberi status ok dan login owner PRO lama menuju Dashboard biasa. Daftar satu akun FREE uji baru; cek panduan, pilih lewati, logout/login ulang, periksa bahwa panduan tidak muncul lagi. Uji demo dan simpan transaksi dengan akun uji, bukan pembukuan klien. Cek Panel Admin → Detail Aktivitas.
6. APK WebView yang mengarah ke app.aciscounting.id akan memakai perubahan web setelah deploy. Tidak ada perubahan native APK.

## Pengujian

- Regression HTTP/SQLite: 117 tes lama + 9 tes Easy Start (total 126), termasuk isolasi tenant, transaksi cepat, kuota, jurnal, stok, rollback, mode, akun lama/PRO dan telemetri.
- JavaScript unit/mock-DOM: numeric, FormData, price intelligence, back/route workspace.
- Tersedia fixture HTML dan script smoke browser lokal; jalankan setelah memasang Playwright dan Chromium. Browser di lingkungan pengerjaan tidak memiliki executable Chromium yang lengkap, sehingga pengujian visual/perangkat nyata belum dilakukan. Uji di HP dan Railway staging sebelum produksi.
- Uji integrasi yang tersedia memakai SQLite terisolasi, bukan database produksi PostgreSQL. Tidak ada pengubahan server atau repository oleh proses pembuatan ZIP.

```sh
python -m unittest discover -s tests -p 'test_*.py'
for f in tests/test_*.cjs; do node "$f"; done
PYTHONPATH=.:tests python tests/render_easy_start_fixtures.py /path/to/fixtures
node tests/smoke_easy_start_browser.cjs /path/to/fixtures
```
