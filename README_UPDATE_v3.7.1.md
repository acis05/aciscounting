# aciscounting.id v3.7.1 — Rincian Stok FREE & 10 Gudang PRO

Basis: **v3.7.0**, cabang FREE dan PRO saja, bukan Ultimate. Harga, billing, login pelanggan, login admin, aktivasi bulanan/tahunan dan UI Emerald Navy dipertahankan.

## Paket

| Fitur | FREE | PRO |
|---|---:|---:|
| Harga | Gratis | Rp49.000/bulan atau Rp388.000/tahun |
| Barang/Jasa | 10 | 2.000 |
| Pelanggan / pemasok | 10 masing-masing | Tidak dibatasi kuota |
| Pengguna (termasuk Owner) / gudang | 1 / 1 | 3 / 10 |
| Faktur per bulan | 10 jual + 10 beli | **2.000 gabungan** |
| Kas/Bank per bulan | 60 gabungan | Tanpa kuota bulanan |
| Jurnal umum per bulan | 30 | Tanpa kuota bulanan |
| Total transaksi operasional/bulan | 100 | Tanpa kuota total |
| Smart Bank Reconciliation | Tidak | Ya |
| Rincian Mutasi Stok | Ya | Ya |
| Rincian Valuasi Persediaan | Tidak | Ya |

Kuota faktur berdasarkan bulan pada tanggal transaksi dan jumlah dokumen, bukan baris item. Batas sama berlaku pada tambah, impor, dan edit pindah bulan. Saldo awal bukan transaksi operasional.

## Smart Bank Reconciliation
1. Kas & Bank → Smart Bank Reconciliation (PRO).
2. Pilih akun bertipe **Bank**. Unduh template Excel, isi rekening koran (maks. 1.000 baris / 2 MB). Kolom: Tanggal, Keterangan, Referensi, Masuk, Keluar. Angka Excel positif, isi salah satu sisi saja. Impor satu rekening per file dan jangan mengulang tanggal yang sudah diimpor.
3. Saran menggunakan nominal bersih yang sama, arah masuk/keluar yang sama dan tanggal maksimal berselisih 3 hari. Jika ada beberapa kandidat, pilih transaksi yang benar; jika tidak ada, periksa pembukuan. Satu mutasi bank dipasangkan dengan satu dokumen buku bank pada rekening yang sama.
4. Konfirmasi pencocokan, pantau transaksi yang belum cocok dan selisih mutasi bersih dalam periode. Saldo awal tidak termasuk dalam mutasi yang dibandingkan. Pencocokan **tidak membuat jurnal, tidak mengubah saldo dan tidak otomatis mengambil data dari bank**.
5. Batalkan pencocokan jika keliru. Jika dokumen bank diedit/dihapus sehingga tanda tangan mutasinya tidak sama, status menjadi perlu cek ulang. Hapus batch jika salah impor; batch beserta pencocokan dihapus, bukan jurnal.
6. Owner/Admin/Akuntansi dapat diberi hak akses lihat, tambah (impor), edit (cocok/batal), hapus (hapus batch) melalui Hak Akses. Seluruh endpoint memeriksa paket, perusahaan dan izin. Tidak mendukung satu-ke-banyak, banyak-ke-satu, atau integrasi API bank.

## Laporan
- Laporan → Rincian Mutasi Stok (FREE dan PRO): periode, filter barang dan gudang, saldo awal, setiap nomor/tanggal dokumen, kuantitas masuk/keluar dan saldo berjalan, saldo akhir.
- Laporan → Rincian Valuasi Persediaan (PRO): periode, filter barang, seluruh gudang secara konsolidasi, kuantitas serta nilai awal/masuk/keluar/saldo berdasarkan stock ledger (average costing yang sudah ada). Gudang ditampilkan sebagai asal mutasi, bukan kelompok valuasi. Transfer antar gudang tercatat pada kedua sisi, saldo bersih tetap.
- Klik kelompok barang untuk rincian. Ekspor Excel dan PDF mengikuti filter laporan dan khusus PRO. FREE dapat membuka laporan mutasi stok ringkas maupun rinci dalam aplikasi.

## Railway
- Cadangkan database PostgreSQL sebelum deploy; gunakan repo/service dan DATABASE_URL lama agar data tetap tersambung. Ekstrak ZIP ke root repo dan commit/push.
- Jangan hapus variabel lama: DATABASE_URL, SECRET_KEY, ADMIN_EMAIL, ADMIN_PASSWORD, COOKIE_SECURE, dan variabel billing/SMTP jika digunakan. Tidak ada variabel baru untuk fitur ini.
- Tabel bank_statement_batches dan bank_statement_rows ditambahkan otomatis saat startup. Tidak ada penghapusan tabel / migrasi data pelanggan.
- Jika sebelumnya sempat deploy Ultimate dan sudah ada akun Ultimate/Invoice Ultimate, **jangan langsung rollback production**. Cabang ini menggunakan enum paket free/pro dan tidak mengonversi data Ultimate otomatis. Periksa data langganan, backup, dan migrasikan sesuai keputusan bisnis sebelum rollback.
- Uji login pengguna dan admin /platform-admin/login, /health, upgrade PRO, kuota, serta ketiga menu baru di staging. APK WebView lama yang membuka app.aciscounting.id dapat menampilkan UI web baru tanpa build ulang (tidak ada perubahan native APK).

## Pengujian
`python -m unittest discover -s tests -p 'test_*.py'` (requirements.txt dan httpx). Pengujian HTTP lokal memakai SQLite terisolasi, bukan database produksi Railway.
