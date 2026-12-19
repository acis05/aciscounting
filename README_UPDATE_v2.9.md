# aciscounting.id v2.9.0 — Neraca, Buku Hutang/Piutang, Multi-tab

Pembaruan dari v2.8.0. Format angka Indonesia, auto posting (tanpa draft/posting manual), pengubahan tanggal historis, hak akses per modul, dan harga PRO Rp388.000/tahun tetap berlaku.

## 1. Laporan Neraca
- Laba/rugi seluruh tahun kalender sebelum tahun tanggal akhir laporan dijumlahkan ke baris akun sistem Laba Ditahan (3100). Jika akun sistem ini sudah diubah kode/nama, identitas sistemnya tetap digunakan.
- Baris laba/rugi tahun berjalan (1 Januari hingga tanggal laporan) berada di bagian ekuitas, sebelum Jumlah EKUITAS.
- Jumlah ekuitas dan jumlah liabilitas + ekuitas menggunakan nilai yang sama dengan rincian Neraca, termasuk laba/rugi.
- Contoh: saldo Laba Ditahan Rp32.000.000 dan sisa laba tahun terdahulu Rp1.450.000 menjadi Rp33.450.000. Jika laba tahun berjalan nol dan tidak ada akun ekuitas lain, jumlah ekuitas Rp33.450.000.
- Ini adalah **rekalkulasi/penyajian otomatis pada Neraca**, bukan jurnal penutupan baru. Tidak perlu mengubah data historis. Buku Besar dan COA tetap menunjukkan jurnal aktual. Jika perusahaan menggunakan jurnal tutup buku manual, tanggal penutupan sebaiknya berada dalam tahun yang ditutup; saldo akun nominal yang telah ditutup pada tahun tersebut tidak dihitung dua kali. Pengaturan tahun buku non-kalender belum ditambahkan.
- Perhitungan yang sama digunakan untuk ekspor Neraca.

## 2. Buku Hutang dan Buku Piutang
Di menu Laporan > Buku Hutang/Piutang, pilih periode. Ringkasan saldo akhir dikelompokkan menurut nama dan kode pemasok/pelanggan, mencakup seluruh COA bertipe hutang/piutang.
- Klik nama untuk membuka rincian: saldo awal, tanggal, dokumen, akun, debit, kredit, dan saldo berjalan. Cari menurut nama/kode.
- Total atas laporan menunjukkan saldo awal, debit, kredit, saldo akhir seluruh pihak. Nilai ditampilkan dengan pemisah ribuan Indonesia. Saldo negatif (misalnya pembayaran lebih) tetap tampil, bukan disembunyikan atau dijadikan nol.
- Saldo awal mencakup jurnal sebelum tanggal awal periode. Transaksi setelah tanggal akhir tidak masuk.
- Relasi JournalParty diutamakan; dokumen historis yang sah dapat menggunakan relasi pihak dokumen sebagai fallback. Jurnal yang tidak bisa dikaitkan dengan pihak valid ditampilkan sebagai “Tanpa pemasok/pelanggan” agar nilai tetap dapat direkonsiliasi dengan Buku Besar.
- Hanya pihak yang memiliki saldo atau mutasi relevan pada periode ditampilkan. Rincian kelompok dan jumlah keseluruhan juga masuk ekspor Excel/PDF (tetap khusus PRO).

## 3. Multi-tab
- Buka modul dari sidebar seperti biasa. Modul lain terbuka pada tab horizontal yang terpisah. Klik tab untuk kembali ke transaksi sebelumnya.
- **+ Tab baru** membuka instance baru dari modul aktif (mis. dua faktur pembelian sekaligus).
- Titik menandai form transaksi yang telah berubah; nomor dokumen, jika diisi, ikut tampil di label tab.
- Tombol × menutup tab; ada konfirmasi bila form transaksi belum disimpan. Maksimum 12 tab per jendela aplikasi.
- Isian form transaksi, baris dinamis, dan posisi halaman tetap berada dalam DOM masing-masing tab selama aplikasi terbuka. Tidak ada draft tersimpan di database maupun data sensitif yang ditulis ke penyimpanan browser. Refresh, menutup aplikasi, atau sesi browser yang berakhir dapat menghilangkan isian; simpan transaksi sebelum keluar. Peringatan sebelum meninggalkan halaman mengikuti dukungan browser.
- Simpan tetap memanggil endpoint transaksi yang sama dan langsung mencatat jurnal/stok. Validasi server yang gagal ditampilkan di form tanpa membuang isian. Saat penyimpanan, input pada form itu sementara dikunci. Jika koneksi terputus, cek daftar transaksi sebelum mencoba menyimpan lagi.
- Tab menggunakan frame satu origin dengan navigasi terbatas pada menu aplikasi; link cetak/ekspor tetap normal. Tampilan tab dapat digeser horizontal pada layar kecil. Form master/pengaturan menggunakan alur simpan normal; indikator perubahan berfokus pada form transaksi.
- Source APK WebView terpisah tidak diubah: web yang sudah dideploy pada app.aciscounting.id akan menampilkan fitur ini juga. Uji Android/WebView secara nyata setelah deploy.
- Tab yang sudah dibuka tidak otomatis memuat ulang saat tab lain menyimpan perubahan. Untuk memilih data master/daftar transaksi paling baru, buka tab baru setelah menyimpan. Aplikasi memuat halaman konten awal sekali lagi dalam frame; transaksi tidak dicatat ulang.

## Deploy ke Railway
1. Backup PostgreSQL terlebih dahulu, dan bila mungkin uji dengan salinan database pada staging.
2. Ekstrak ZIP; salin isi ZIP ke root repository yang sebelumnya digunakan untuk v2.8, commit, dan push.
3. Pertahankan DATABASE_URL, SECRET_KEY, COOKIE_SECURE, dan konfigurasi service/domain Railway yang sudah ada. Tidak ada perubahan skema database baru pada v2.9. Migrasi COA sistem yang sudah ada memastikan akun Laba Ditahan bertipe ekuitas.
4. Redeploy dan login. Periksa Informasi Paket & Versi (2.9.0), uji Neraca pada dua tahun laporan, buku per pihak, dan dua transaksi terbuka dengan isian berbeda sebelum penggunaan produksi.

## Pengujian
Lulus di lingkungan penyusunan: 25 unit test Python (termasuk 7 pengujian baru mengenai Neraca, buku per pihak dan ekspor), 19 kasus formatter JS, tes event/FormData simulasi, allowlist rute multi-tab, compile Python, pemeriksaan sintaks JS, serta render template input dan laporan per pihak dengan Jinja2.
Tes integrasi FastAPI+database belum bisa dijalankan di lingkungan penyusunan karena dependensi server tidak lengkap. Smoke test browser nyata juga belum dijalankan karena executable Chromium tidak tersedia. Jalankan pengujian tersebut pada mesin development/staging sebelum produksi:

```sh
pip install -r requirements.txt
python -m unittest discover -s tests -v
node tests/test_number_format.cjs
node tests/test_number_formdata.cjs
node tests/test_workspace_routes.cjs
PYTHONPATH=. python tests/render_number_fixtures.py /tmp/acis-fixtures
PYTHONPATH=. python tests/render_report_fixture.py
# Setelah menginstal playwright dan Chromium:
CHROMIUM_PATH=/path/to/chromium node tests/smoke_numeric_browser.cjs /tmp/acis-fixtures
CHROMIUM_PATH=/path/to/chromium node tests/smoke_workspace_browser.cjs /tmp/acis-fixtures
```
