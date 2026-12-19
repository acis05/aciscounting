> Catatan historis: pembatasan edit mutasi stok terbaru dan tanggal mulai pakai digantikan pada v2.7; lihat README_UPDATE_v2.7.md.

# aciscounting.id v2.6.0 — Pencatatan Otomatis & Harga PRO

Basis: source v2.5.0. Seluruh fitur v2.4/v2.5, modul aktif, tampilan, informasi masa berlaku paket, dan konfigurasi Railway dipertahankan kecuali perubahan berikut.

## Alur transaksi baru

- Isi transaksi dan tekan **Simpan Transaksi**. Sistem langsung memvalidasi, membentuk jurnal untuk transaksi yang berdampak pada akun, memperbarui mutasi stok/utang/piutang yang terkait, dan menyimpan data sebagai **Tercatat**. Transfer gudang internal hanya mengubah distribusi stok (tanpa jurnal jika tidak ada perubahan nilai akun). Penyesuaian tanpa perubahan nilai juga tidak memerlukan jurnal nominal.
- Berlaku pada semua modul transaksi aktif: faktur penjualan/pembelian, retur, penerimaan/pembayaran, kas/bank, jurnal umum, transfer dan penyesuaian stok. Fitur serta kuota FREE/PRO tetap berlaku.
- Impor Excel transaksi yang didukung juga langsung tercatat. Baris transaksi diurutkan berdasarkan tanggal; jika satu dokumen gagal, semua perubahan dalam file tersebut dibatalkan.
- Tidak ada tombol Simpan Draft, Posting, atau Buka Ulang. Edit langsung memperbarui jurnal dan mutasi terkait; Hapus membalikkan dampak transaksi dan menghapus data. Semua perubahan dilakukan dalam satu transaksi database. Validasi seperti tanggal mulai pakai, periode terkunci, jumlah debit/kredit, nomor unik, stok, alokasi pembayaran, dan ketergantungan faktur/retur tetap berlaku. Untuk menjaga moving average, transaksi stok hanya dapat dibalik jika tidak ada mutasi stok yang lebih baru. Faktur yang sudah dibayar atau diretur harus dilepas dari transaksi terkait sebelum diubah/dihapus.
- Dokumen lama yang sudah tercatat tidak dibuat ulang. Dokumen lama berstatus draft tidak otomatis dibukukan pada deploy, agar saldo historis tidak berubah tanpa pemeriksaan. Statusnya tampil sebagai **Data lama · belum tercatat**; periksa lalu Edit dan Simpan Perubahan untuk mencatatnya, atau hapus jika tidak diperlukan. Tidak ada draft baru yang tersimpan. Kolom status lama tetap dipakai di database untuk kompatibilitas skema.
- Jalur POST lama untuk posting/reopen hanya mengembalikan HTTP 410 dengan pesan agar pengguna memuat ulang; tidak mengubah data.

## Hak akses

Hanya Lihat (Read/View), Tambah (Create), Edit (Update), Hapus (Delete) per modul. Izin lama untuk Posting tidak lagi dipakai. Izin yang tersimpan untuk CRUD tetap berlaku. **Owner harus memeriksa kembali hak Tambah, Edit, dan Hapus untuk semua role**, sebab sekarang izin tersebut langsung mencatat atau membalikkan dampak pembukuan. Izin lihat saja tidak dapat mengubah transaksi.

## Harga PRO

**Rp388.000/tahun/perusahaan** pada Pengaturan → Upgrade ke PRO, Informasi Paket & Versi, tautan pesan WhatsApp dan panel admin. Harga dipusatkan pada `PRO_PRICE_IDR` di `app/permissions.py`. Masa berlaku PRO yang sudah aktif tidak diperpendek dan tidak diubah otomatis. Aktivasi/perpanjangan tetap manual di panel admin; tidak ada payment gateway baru.

## Upgrade Railway

1. Backup PostgreSQL dan simpan versi source sebelumnya.
2. Uji source ini di staging dengan salinan database yang aman dan jalankan skenario di bawah. Tidak ada penghapusan tabel atau migrasi skema yang disengaja pada v2.6.
3. Upload semua isi ZIP ke root repository aplikasi dan deploy ulang di Railway; pertahankan pengaturan DATABASE_URL, SECRET_KEY, dan variabel lainnya.
4. Cek Informasi Paket & Versi (v2.6.0), harga PRO, hak akses dan saldo laporan; periksa dokumen lama yang belum tercatat. Jangan langsung memasukkan ulang transaksi lama yang sudah tercatat.

## Pengujian

- Pemeriksaan sintaks Python/JavaScript, parse template Jinja, unit test validasi dan hak akses.
- `tests/test_transactions.py` dan `tests/test_access_integration.py` mencakup pencatatan otomatis, duplikat, rollback edit/impor, stok multi-gudang, pembayaran, hak CRUD, serta endpoint lama. Jalankan `pip install -r requirements.txt`, `pip install httpx==0.28.1`, lalu `python -m unittest discover -s tests -v` pada environment pengujian. Integrasi HTTP/DB belum dapat dijalankan di lingkungan pembuatan ZIP karena dependensi aplikasi tidak tersedia. PostgreSQL/Railway belum diuji atau di-deploy.
- Uji transaksi baru, edit jurnal tidak seimbang, edit pembayaran lunas, edit/hapus transaksi stok dan faktur terkait, impor dengan satu dokumen gagal, penolakan cutoff/periode terkunci, serta role Viewer. Cocokkan jurnal, laporan piutang/hutang, stok dan valuasi sebelum dan sesudah edit/hapus.
