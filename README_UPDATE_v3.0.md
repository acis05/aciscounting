# aciscounting.id v3.0.0 — Analisis Bisnis

Melanjutkan **v2.9.0** tanpa perubahan skema database. Semua fitur sebelumnya, harga PRO Rp388.000/tahun, auto posting, hak akses per modul, dan multi-tab tetap dipertahankan.

Ketiga analisis baru berada di **Analisis Bisnis** pada sidebar, dan tersedia sebagai pintasan di Dashboard (sesuai hak akses).

## 1. Smart Audit

Pilih tanggal awal dan akhir, lalu klik **Periksa pembukuan**. Ringkasan menunjukkan jumlah temuan, aturan tanpa temuan, dokumen tercatat, dan jumlah baris jurnal dalam periode. Klik kelompok untuk membuka detail dan (jika hak akses memungkinkan) faktur/dokumen asal.

Delapan aturan:
1. Indikasi faktur duplikat: tanggal, jenis, pihak, metode kontan, baris item/gudang, qty, harga, diskon efektif dan tarif pajak sama; tidak menggantungkan deteksi pada nomor dokumen.
2. Penjualan barang di bawah HPP historis yang dicatat pada baris faktur, setelah diskon, sebelum PPN.
3. Rincian faktur tidak valid atau HPP historis belum lengkap. Tidak menganggap biaya yang tidak diketahui sebagai nol. Jasa tidak dibandingkan dengan HPP barang.
4. Kuantitas stok akhir negatif per barang/gudang.
5. Saldo kas/bank negatif (termasuk kemungkinan overdraft).
6. Jurnal tidak seimbang, referensi akun/dokumen tidak valid, debit/kredit negatif atau kedua sisi terisi, serta dokumen tercatat tanpa jurnal yang semestinya ada. Transfer dan penyesuaian stok bernilai nol dapat sah tanpa jurnal.
7. Jurnal hutang/piutang tanpa relasi pihak yang valid; relasi JournalParty diutamakan dan dokumen lama yang sesuai dapat digunakan sebagai fallback.
8. Dokumen lama belum tercatat (misalnya draft yang berasal dari versi sebelum auto posting).

Cakupan: faktur dan jurnal transaksi dalam periode; saldo stok/kas serta keseimbangan jurnal kumulatif sampai tanggal akhir mencakup data sebelum periode. Pemeriksaan dilaksanakan read-only; tidak memperbaiki, menghapus atau membuat jurnal otomatis. Temuan adalah indikasi untuk ditinjau. Tidak memberikan opini audit atau skor resmi; jumlah pemeriksaan tanpa temuan bukan jaminan pembukuan akurat.

## 2. Acis Price Intelligence

Pilih barang/jasa, periode, dan bila perlu pemasok. Sistem mengambil faktur pembelian berstatus tercatat, bukan retur/draft/penawaran.
- Harga kotor per unit dihitung dari nilai sebelum diskon dan PPN. Harga bersih per unit memperhitungkan diskon baris dan alokasi diskon faktur sebelum PPN.
- Baris barang yang sama pada faktur yang sama, termasuk beberapa gudang, diagregasi berdasarkan qty. Rata-rata dibobot kuantitas, bukan rata-rata sederhana harga.
- Harga bersih terakhir/terendah/tertinggi per pemasok, rata-rata tertimbang, tanggal terakhir, perubahan % dibanding transaksi terakhir sebelumnya dari pemasok yang sama di dalam periode, jumlah faktur, serta riwayat transaksi dengan tautan faktur (sesuai izin).
- Harga terakhir terendah antar pemasok hanya membandingkan histori; tidak mengklaim sebagai harga penawaran terkini. Pemasok tanpa relasi valid tidak dimasukkan ke pemilihan pemasok termurah, tetapi histori dan nilai tetap ditampilkan.
- Faktur rusak yang tidak dapat dihitung dilaporkan terpisah. Untuk data lama yang tidak menyimpan alokasi diskon baris, perhitungan direkonstruksi menurut aturan posting yang sama.
- Pada form faktur pembelian, klik **Cek riwayat harga** di bawah input harga satuan setelah memilih barang dan tanggal. Sistem mengambil histori hingga tanggal faktur (maksimum 365 hari sebelumnya), mengecualikan faktur sendiri jika sedang diedit, menampilkan harga kotor terakhir, harga terendah kotor, harga bersih terakhir, hingga 5 pemasok serta selisih harga input kotor terhadap harga kotor terakhir. Tombol menuju laporan lengkap membuka tab terpisah tanpa mengubah transaksi. Tidak mengisi atau mengubah harga secara otomatis.

## 3. Ke Mana Uang Saya?

Pilih periode, default bulan pada tanggal akhir. Analisis menggunakan **jurnal aktual** dan identitas akuntansi, bukan estimasi arah pembayaran dari nomor faktur.

Rekonsiliasi:
- Saldo awal kas dan bank = debit − kredit sebelum tanggal mulai.
- Laba periode = jumlah kredit − debit akun pendapatan, kontra pendapatan, HPP dan beban.
- Kontribusi perubahan akun nonkas = kredit − debit seluruh akun neraca nonkas (piutang, persediaan, aset lainnya, kontra aset, hutang, liabilitas lain, ekuitas tercatat dan akun tak terklasifikasi).
- Perubahan kas terjelaskan = laba + seluruh kontribusi perubahan akun nonkas; perubahan kas aktual = mutasi debit kas/bank − mutasi kredit kas/bank.
- Selisih = perubahan aktual − perubahan terjelaskan. Bila jurnal tidak seimbang, selisih ditampilkan, tidak disembunyikan agar terlihat nol.
- Saldo akhir = saldo awal + perubahan kas aktual. Daftar rekening menampilkan saldo awal, mutasi debit, mutasi kredit, saldo akhir.
- Contoh: laba Rp50 juta, piutang naik Rp25 juta, persediaan naik Rp15 juta, pinjaman turun Rp5 juta, dan prive Rp2 juta, maka perubahan kas Rp3 juta jika tidak ada perubahan akun lain.

Buka rincian setiap kelompok untuk melihat kontribusi debit dan kredit per akun, dengan tautan Buku Besar jika diizinkan. COA persediaan menggunakan akun sistem 1200 serta akun persediaan barang yang dikonfigurasi pada Master Barang & Jasa. Salah klasifikasi COA dapat menggeser kelompok, tetapi akun tidak dikenal tetap dilaporkan agar rekonsiliasi dapat diperiksa. Perubahan saldo akun tidak selalu berarti arus kas langsung (misalnya penyusutan). Transfer antar rekening kas/bank meniadakan satu sama lain pada perubahan total; mutasi bruto tetap bisa memuat transfer. Jurnal saldo awal dan tutup buku pada periode ikut dihitung. Ini bukan pengganti laporan arus kas resmi.

## Paket & Hak Akses

Keputusan default versi ini: ketiga analisis web tersedia di FREE dan PRO (batas data pengguna tetap berlaku); tidak mengubah harga PRO. Analisis read-only tidak memiliki CRUD. Hak View dapat diberikan/dicabut secara independen oleh Owner di **Pengaturan → Hak Akses → Analisis Bisnis**:
- Owner: semua.
- Admin dan Accounting: tiga fitur (tetap mengikuti pembatasan legacy report bila ada).
- Purchasing: Price Intelligence saja secara default.
- Sales dan Viewer: tidak diberi akses secara default; Owner dapat mengaktifkannya.
- Panel harga pada faktur memerlukan View Price Intelligence **dan** View Faktur Pembelian. Endpoint quote juga memeriksa keduanya dan kepemilikan perusahaan. Tautan transaksi/Buku Besar hanya ditampilkan bila izin modul asal tersedia.
- Tidak perlu layanan AI maupun API eksternal. Tidak ada skema baru dan tidak ada mutasi jurnal/stock dari fitur analisis. Statistik penggunaan laporan yang sudah ada tetap bekerja.

Versi ini menampilkan analisis di web; ekspor Excel/PDF untuk tiga analisis baru belum ditambahkan. Ekspor laporan lama tetap tersedia sesuai paket.

## Deploy

1. Backup PostgreSQL, dan uji pada staging dengan salinan database.
2. Ekstrak ZIP, salin isinya ke root repository GitHub yang digunakan untuk v2.9. Commit dan push.
3. Pertahankan DATABASE_URL, SECRET_KEY, COOKIE_SECURE dan domain Railway yang sudah digunakan. Tidak perlu migrasi skema baru.
4. Redeploy, login, lihat Informasi Paket & Versi (3.0.0), dan uji tiga fitur.
5. APK WebView yang mengarah ke app.aciscounting.id dapat menampilkan fitur web ini tanpa build ulang APK. Uji perangkat Android setelah deploy.

## Pengujian

Lulus pada lingkungan penyusunan:
- 37 unit test Python, termasuk 12 pengujian baru untuk harga, audit, rekonsiliasi, dan default hak akses.
- 19 kasus formatter angka JS, simulasi event/FormData, allowlist rute multi-tab, tes perbandingan harga menggunakan BigInt, compile Python, sintaks JS.
- Render template asli Jinja2 untuk 3 laporan analisis (termasuk kondisi kosong), input transaksi, dan Buku Hutang/Piutang.

Pengujian HTTP FastAPI + SQLite/PostgreSQL dan browser nyata belum dapat dijalankan di lingkungan penyusunan karena dependensi server Jinja2/SQLAlchemy/argon2/itsdangerous tidak lengkap pada interpreter utama dan executable Chromium tidak tersedia. Jinja2 rendering berhasil menggunakan Python sistem terpisah. Tes integrasi HTTP baru disediakan untuk tenant isolation, hak akses, query harga, dan read-only. Jalankan pada staging atau development sebelum produksi:

```sh
pip install -r requirements.txt httpx==0.28.1
python -m unittest discover -s tests -v
node tests/test_number_format.cjs
node tests/test_number_formdata.cjs
node tests/test_workspace_routes.cjs
node tests/test_price_intelligence_js.cjs
PYTHONPATH=. python tests/render_number_fixtures.py /tmp/acis-fixtures
PYTHONPATH=. python tests/render_report_fixture.py
PYTHONPATH=. python tests/render_analytics_fixtures.py /tmp/acis-fixtures
# dengan Playwright dan Chromium:
CHROMIUM_PATH=/path/to/chromium node tests/smoke_numeric_browser.cjs /tmp/acis-fixtures
CHROMIUM_PATH=/path/to/chromium node tests/smoke_workspace_browser.cjs /tmp/acis-fixtures
```
