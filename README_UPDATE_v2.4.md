> Catatan historis. Alur draft/posting dan izin Posting sudah digantikan oleh pencatatan otomatis dan CRUD di v2.6; lihat README_UPDATE_v2.6.md.

# aciscounting.id v2.4 — perbaikan transaksi, pencarian dan multi-gudang

Basis: source v2.3 Monitoring Admin Railway. Konfigurasi deployment Railway, database, logo, tema dan monitoring admin sebelumnya dipertahankan.

## Perubahan

| Permintaan | Implementasi |
|---|---|
| Tanggal lebih fleksibel | Input manual DD/MM/YYYY (juga DD-MM-YYYY dan ISO YYYY-MM-DD) disertai pemilih kalender, berlaku pada input tanggal transaksi, edit, jatuh tempo, laporan dan cutoff. Server menormalisasi tanggal menjadi ISO, validasi tanggal kalender. |
| Konfirmasi cutoff | Dialog sebelum simpan; pesan berhasil setelah database commit. Pembatasan tanggal setelah posting tetap berlaku. |
| Nomor transaksi sama | Pemeriksaan nomor unik per perusahaan lintas modul pada tambah/edit/impor; nomor lama milik draft yang sedang diedit boleh dipertahankan. Konflik database mendapat pesan informatif. |
| Edit gudang draft | Gudang default terlihat kembali; gudang per baris tampil dan dapat diubah. |
| Jurnal Umum | Validasi akun/debit/kredit/pihak dan jumlah array, input serta edit draft, total debit/kredit dan selisih; posting tetap wajib seimbang. Pihak jurnal identik secara nominal dicatat berdasarkan baris. |
| Laporan Piutang/Hutang | Debit/kredit dengan pemisah ribuan dan desimal Indonesia di HTML/PDF; format numerik Excel. Semua COA bertipe receivable/payable tercakup. |
| Kas/Bank | Nominal utama read-only, otomatis dari jumlah akun lawan, termasuk saat tambah/hapus/edit baris. Backend menghitung ulang total sehingga tidak dapat ditimpa input manual. |
| Edit penerimaan/pembayaran | Pilihan pelanggan/pemasok, faktur, akun Kas/Bank dan akun Piutang/Hutang terlihat. Akun harus sama dengan akun faktur terkait; pembayaran sebagian tetap didukung. |
| COA | Kolom tipe akun dan petunjuk 12 tipe di master COA, termasuk kode yang diterima template Excel. |
| Pencarian | Filter teks pada tabel yang tampil (master, transaksi, laporan, audit) dan pencarian pilihan akun, barang, pihak, gudang serta faktur. Pencarian bukan pencarian server-global. |
| Multi-gudang | Satu nomor faktur, beberapa barang/gudang, termasuk barang sama di gudang berbeda. Gudang default dapat dipakai per baris. Posting, retur, HPP, stok dan cetakan penjualan menggunakan gudang per baris. |
| Impor Excel | Faktur pembelian/penjualan di PRO: template, nomor faktur berulang untuk beberapa baris, validasi referensi master, transaksi tunai/kredit, PPN/diskon, pengelompokan draft dan transaksi impor atomik. Maks 1.000 baris dan 2 MB. |

## Cara menggunakan multi-gudang dan impor

1. Daftarkan gudang di Master Data > Gudang. Paket FREE tetap satu gudang; PRO tetap maksimal tiga gudang.
2. Buat faktur seperti biasa. Pilih gudang default atau gudang masing-masing baris. Gudang wajib bagi Barang Persediaan; tidak wajib bagi Jasa.
3. Simpan satu Draft, periksa semua baris dan Posting. Nomor faktur tetap unik.
4. Pengguna PRO dapat mengunduh template XLSX dari modul Faktur Penjualan/Pembelian. Baca sheet Petunjuk dan hapus contoh. Untuk banyak barang dalam satu faktur, ulangi nomor dan data header yang identik; isi kode barang dan gudang per baris.
5. Impor menghasilkan Draft saja. Bila satu baris tidak valid, seluruh file dibatalkan. Periksa kembali tanggal, stok dan jurnal sebelum posting.

## Kompatibilitas dan deployment

- Gudang per baris disimpan di JSON Document.payload; dokumen lama tanpa properti tersebut masih menggunakan Document.warehouse_id. Tidak ada perubahan skema database yang bersifat destruktif dan tidak perlu membuat database baru.
- Aturan kuota FREE/PRO, unik nomor per perusahaan, cut-off/lock period dan larangan posting stok mundur tanggal untuk menjaga moving-average tetap dipertahankan.
- Untuk retur faktur multi-gudang, pilih gudang sumber sesuai barang pada faktur asal.
- Gunakan variabel environment Railway yang sama (DATABASE_URL, SECRET_KEY, COOKIE_SECURE dan pengaturan admin yang sudah ada).
- **Backup PostgreSQL terlebih dahulu, deploy ke staging, lalu jalankan uji penerimaan sebelum mengganti produksi.** Tidak ada kredensial atau file database yang dimasukkan ke ZIP.

## Pengujian

Pemeriksaan yang sudah dilakukan:
- Python compile dan sintaks JavaScript.
- 4 unit test helper tanggal, angka, tipe COA, dan fallback gudang: lulus.
- Render Jinja dengan data contoh pada 11 varian transaksi, laporan Buku Hutang/Piutang dan konfirmasi cutoff: lulus.
- Pembentukan workbook template penjualan, pembelian dan petunjuk tipe COA: diperiksa dan dapat dibuka.

Batasan: pengujian integrasi FastAPI/SQLAlchemy/SQLite belum dapat berjalan karena dependensi lengkap tidak tersedia di lingkungan penyusunan; Chromium lokal juga tidak dapat diluncurkan. PostgreSQL produksi dan error log Railway asli belum diperiksa. Karena itu hasil ini perlu uji di staging, khususnya simpan/posting jurnal, retur multi-gudang, edit pembayaran, dan impor.

Jalankan di lingkungan lokal/staging terisolasi:
```bash
python -m pip install -r requirements.txt
python -m pip install httpx==0.28.1
python -m unittest discover -s tests -v
```

Test integrasi selalu membuat database SQLite sementara sendiri (bukan database produksi).
