# Aciscounting v3.5.0 — Penyesuaian kapasitas FREE

Update dari v3.4.0 (Emerald Navy). Tidak ada perubahan skema database, harga langganan, hak akses, proses jurnal otomatis, atau pembatasan PRO.

| Kapasitas | FREE terbaru | PRO (tetap) |
|---|---:|---:|
| Barang & Jasa | 10 | 2.000 |
| Pelanggan | 10 | Tanpa batas kuota |
| Pemasok | 10 | Tanpa batas kuota |
| Gudang | 1 | 3 |
| Faktur penjualan & pembelian per bulan | 10 penjualan + 10 pembelian (masing-masing) | 1.000 gabungan |
| Kas/Bank masuk & keluar per bulan | 60 gabungan | Tanpa kuota FREE |
| Jurnal Umum per bulan | 30 | Tanpa kuota FREE |
| Total transaksi operasional per bulan | 100 gabungan | Tanpa kuota total |

- Limit total 100 mencakup faktur, penerimaan penjualan, pembayaran pembelian, kas/bank, jurnal umum, dan transaksi operasional lain. Sistem menghitung per dokumen, bukan per baris barang atau jurnal. Saldo awal master tidak menghabiskan kuota transaksi.
- Kuota berdasarkan **bulan pada tanggal transaksi**, bukan waktu tombol simpan ditekan. Kuota masing-masing modul dan kuota total berlaku bersamaan. Dokumen legacy draft juga terhitung sesuai perilaku batas sebelumnya. Jika dokumen dihapus sesuai mekanisme aplikasi, slot kembali tersedia.
- Semua kuota ditegakkan di backend, dalam lock per perusahaan yang sudah ada, pada simpan dokumen baru dan pindah tanggal ke bulan lain. Penambahan data master dicek sebelum simpan. Edit dokumen dalam bulan yang sama tidak menghabiskan slot baru. Tidak ada penghapusan data otomatis ketika paket PRO habis atau ketika data lama melebihi batas baru.
- Batas lain (termasuk 1 pengguna FREE, akses fitur PRO, impor/ekspor, retur, multi-gudang) tidak diubah. PRO tetap Rp49.000/bulan atau Rp388.000/tahun.
- Informasi kapasitas muncul di Pengaturan → Informasi Paket & Versi dan Upgrade ke PRO. HTML landing page versi 3.5 disediakan terpisah agar marketing tidak menampilkan kuota lama.
- APK WebView v1.1.0 mengikuti backend; cukup deploy web terbaru, tidak perlu compile ulang APK untuk perubahan kuota.

## Deploy
Backup database, lalu update repo Railway yang sama dengan seluruh isi ZIP. Pertahankan database dan variabel environment yang sudah digunakan. Cek versi 3.5.0 setelah deploy.

## Pengujian
Unit test policy menguji kuota master, faktur masing-masing, kas/bank gabungan, jurnal, batas 99/100, jenis transaksi lainnya, pengecualian saldo awal, dan kuota PRO. Tes integrasi HTTP terisolasi tersedia di `tests/test_quota_integration.py`, termasuk pemisahan tenant/bulan dan edit. Setelah instalasi dependency, jalankan `PYTHONPATH=.:tests python -m unittest discover -s tests -p "test_*.py"`.

Hasil pengujian lokal: 59 unit test Python, tes JavaScript, render fixture Jinja, dan pemeriksaan sintaks lulus. Tes HTTP terintegrasi belum dijalankan karena SQLAlchemy, Argon2 dan dependency runtime lain belum tersedia lengkap di lingkungan ini. Lakukan smoke test pada tenant uji setelah deploy.
