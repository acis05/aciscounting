# aciscounting.id v2.8.0 — Format Qty & Nominal

Basis: full source v2.7.0 (edit faktur historis, cutoff fleksibel, auto posting). Tidak ada perubahan skema database yang disengaja; harga PRO tetap Rp388.000/tahun.

## Qty

- Bulat ditampilkan tanpa desimal atau nol tambahan: 9.0000 → 9, 1000.0000 → 1000.
- Pecahan tetap didukung hingga 4 tempat desimal, misalnya 9,5 atau 0,0001. Masukan qty boleh menggunakan koma atau titik sebagai desimal; tampilan Indonesia menggunakan koma. Nilai adjustment negatif tetap didukung.
- Berlaku di input dan edit faktur, retur, transfer, penyesuaian stok, saldo awal barang, ringkasan faktur, daftar master, laporan stok/valuasi, serta cetak kuantitas. Nilai pecahan yang tidak nol tetap tampil.
- Qty saldo awal memakai presisi empat desimal yang sama dengan transaksi (sebelumnya parsing saldo awal membulatkan ke dua desimal).

## Harga/nominal

- Pemisah ribuan titik otomatis selama mengetik, contoh 1250000 → 1.250.000. Gunakan koma untuk desimal, misalnya 1.250.000,50; nominal dapat mempunyai dua digit desimal. Untuk paste seluruh kolom, format kanonik yang tidak ambigu seperti 1250000.50 juga diterima. 1.000 berarti seribu, bukan satu rupiah.
- Berlaku pada harga satuan, diskon per baris dan faktur, nominal kas/bank, penerimaan/pembayaran, debit/kredit jurnal umum, nilai penyesuaian, harga pokok dan saldo awal, termasuk baris baru dan edit. Jumlah kas/bank yang dihitung otomatis tetap read-only.
- JS mengubah tampilan ke format desimal kanonik pada FormData (tanpa pemisah ribuan). Uang dan qty yang dikirim tidak melewati konversi floating point; urutan baris berulang dipertahankan. Preview total invoice, jurnal, dan kas/bank memakai integer berskala untuk menghindari kesalahan floating point. Server tetap memvalidasi/menghitung jurnal menggunakan Decimal; impor Excel tetap memakai format sebelumnya.
- Browser modern yang mendukung FormDataEvent diperlukan untuk tampilan input berformat lokal; jika tidak tersedia, input numerik HTML standar dipertahankan. Cache file JS/CSS diperbarui ke versi 28. Tidak perlu mengubah data yang sudah tersimpan.

## Pengujian & deploy
- 18 unit test Python (validasi, hak akses, replay) lulus. 19 kasus formatter JS lulus; wiring event dan FormData diuji dengan mock DOM, termasuk angka sangat panjang, tanda negatif, desimal, input invalid, paste, readonly dan urutan baris.
- 14 template halaman transaksi/master dirender menggunakan Jinja. Ringkasan 9 × AC Toshiba dan data pembayaran terformat kanonik diverifikasi.
- Syntax Python/JS berhasil. Skenario browser Playwright disediakan di tests/smoke_numeric_browser.cjs; belum dijalankan sampai selesai karena executable Chromium pada environment pembuatan tidak tersedia. Integrasi HTTP/SQLAlchemy juga belum dapat dijalankan karena dependensi backend belum tersedia. Tidak ada deployment Railway dalam update ini.
- Backup PostgreSQL terlebih dahulu. Upload isi ZIP ke root repo GitHub dan redeploy ke Railway, pertahankan variabel environment. Uji angka dan transaksi pada staging sebelum menggunakan database produksi.
- Uji mandiri: python -m unittest discover -s tests -v (install requirements.txt + httpx==0.28.1); node tests/test_number_format.cjs; node tests/test_number_formdata.cjs. Untuk smoke browser: PYTHONPATH=. python tests/render_number_fixtures.py ./tmp-numeric-fixtures, lalu node tests/smoke_numeric_browser.cjs ./tmp-numeric-fixtures (Playwright, Chromium; atur CHROMIUM_PATH bila berbeda).
