# aciscounting.id v2.2 — Revisi 22 November 2026

## Perubahan

1. Paket FREE dapat memposting faktur pembelian dan penjualan tipe Barang, termasuk jurnal persediaan/HPP dan mutasi stok pada satu gudang. Kuota FREE yang telah berlaku tetap diterapkan (barang/jasa 20; faktur 20/bulan per jenis).
2. Penerimaan Penjualan dan Pembayaran Pembelian menampilkan faktur kredit yang masih outstanding. Pilih pelanggan/pemasok, lalu faktur; nominal otomatis terisi sebesar sisa faktur. Pengguna boleh menurunkan nominal untuk pembayaran sebagian. Backend memvalidasi kecocokan pihak, akun pengendali, tanggal, dan mencegah pembayaran melebihi sisa faktur.
3. Kas/Bank Masuk dan Kas/Bank Keluar mendukung banyak akun lawan. Setiap baris akun lawan memiliki nominal; total harus sama dengan jumlah Kas/Bank. Posting menghasilkan jurnal berimbang. Akun Kas/Bank, Piutang, Hutang tidak boleh dipakai sebagai akun lawan di form ini; gunakan transaksi khusus.

## Kompatibilitas dan batasan

- Data transaksi lama tetap disimpan. Struktur database tidak berubah.
- Pembayaran lama yang **belum ditautkan ke faktur tertentu** tidak dapat diatribusikan secara pasti pada satu faktur. Outstanding per faktur di fitur baru menghitung pembayaran yang telah ditautkan eksplisit, serta retur terkait. Periksa/migrasikan data lama sebelum menggunakan fitur ini untuk tagihan produksi.
- Retur dan transfer gudang tetap PRO. Pembatasan kuota FREE lain tidak berubah.
- Tidak ada mekanisme alokasi satu pembayaran ke beberapa faktur; satu penerimaan/pembayaran ditautkan ke satu faktur.
- Belum diuji pada database Railway PostgreSQL produksi. Lakukan backup, staging, dan rekonsiliasi piutang/hutang serta persediaan sebelum deploy produksi.

## Deploy

1. Backup database PostgreSQL Railway.
2. Upload **isi folder acis_v21** dalam ZIP ke root GitHub repository (bukan folder pembungkusnya).
3. Deploy pada staging terlebih dahulu.
4. Uji pembelian barang FREE → penjualan barang FREE → penerimaan sebagian → pelunasan; dan transaksi Kas/Bank dengan 2 akun lawan.
