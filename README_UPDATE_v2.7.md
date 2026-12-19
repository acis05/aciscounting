# aciscounting.id v2.7.0 — Edit Faktur Historis & Tanggal Mulai Pakai Fleksibel

Basis: source v2.6.0 dengan auto posting, CRUD per modul, semua modul dan fitur paket sebelumnya, serta harga PRO Rp388.000/tahun/perusahaan. Tidak ada perubahan skema database yang disengaja.

## Koreksi faktur penjualan dan pembelian

- Faktur dapat diedit walaupun sudah terdapat mutasi stok yang lebih baru. Nomor, tanggal, harga, qty, diskon dan gudang dapat diubah sesuai validasi.
- Sistem menghapus efek lama dalam transaksi database yang sama, lalu mengulang pencatatan berdasarkan tanggal dan ID dokumen (urutan stabil untuk tanggal sama). Barang yang sama di gudang berbeda memakai HPP moving average global per barang. Saldo stok yang muncul pada tanggal berikutnya tidak boleh digunakan untuk menutup kekurangan stok tanggal sebelumnya. Saldo awal pada hari yang sama diperhitungkan terlebih dahulu.
- Dokumen yang terkait oleh barang atau retur, termasuk faktur multi-barang dan transfer, diproses ulang bila terkena dampak. Pembukuan lain tidak ikut ditulis ulang. Penyimpanan transaksi mundur, impor dan penghapusan juga memakai mekanisme ini. Pembayaran yang tetap sesuai dipertahankan, tidak dimasukkan ulang.
- Faktur yang sudah dibayar/retur tetap bisa diedit selama pihak, akun, tanggal, rincian retur dan jumlah alokasi konsisten. Jika harga/qty koreksi tidak cocok dengan retur yang ada, perbaiki retur terkait dahulu; jika nilai faktur di bawah pembayaran dan retur, koreksi dokumen terkait dahulu. Penghapusan faktur masih mengharuskan pembayaran/retur yang terkait dilepas.
- Stok tidak cukup pada tanggal historis, ketidakcocokan COA/master, periode terkunci, atau validasi lain mengakibatkan rollback seluruh operasi. Nomor dokumen yang gagal ditampilkan pada pesan perhitungan ulang. Perubahan akun stok/HPP lama yang terdeteksi tidak diterapkan diam-diam.
- Semua pencatatan ulang diaudit sebagai aktivitas recalculate. Tidak ada draft baru, jurnal ganda, atau tombol posting manual.

## Tanggal Mulai Pakai

- Pengaturan → Tanggal Mulai Pakai dapat disimpan ulang kapan saja meski sudah ada saldo awal atau transaksi.
- Tanggal ini menjadi referensi tanggal saldo awal yang baru, bukan larangan transaksi bertanggal lebih awal. Dokumen saldo awal, jurnal dan transaksi lama tidak otomatis dipindahkan atau dihapus, sehingga saldo laporan historis tidak berubah hanya karena pengaturan ini.
- Bila nilai saldo awal yang sudah tercatat tidak berubah, penyimpanan master tidak membuat ulang saldo awal. Koreksi saldo awal non-stok memakai tanggal aslinya. Saldo awal barang yang sudah memiliki mutasi tetap tidak dapat diubah langsung; gunakan penyesuaian persediaan.
- Konfirmasi dan pesan keberhasilan tetap tampil. Perubahan tercatat di Audit Trail. Penguncian periode tetap berlaku terpisah.

## Uji dan deployment

Backup database PostgreSQL dan simpan source versi lama. Deploy di staging lebih dahulu dengan database uji atau salinan data yang aman. Jangan menghapus tabel atau database saat update Railway. File ZIP berisi seluruh source, requirements.txt, Procfile dan railway.json.

Uji koreksi pembelian historis yang mengubah HPP penjualan berikutnya, edit penjualan sebelum transaksi pembelian berikutnya, pembayaran faktur yang tetap terkait, stok negatif pada tanggal historis, impor, retur, dan berpindahnya tanggal mulai pakai. Cocokkan nilai HPP, stok per gudang dan buku besar sebelum/sesudah. Untuk data lama yang memiliki transaksi tanggal sama tetapi urutan posting berbeda, periksa hasil perhitungan ulang karena urutan sekarang ditetapkan berdasarkan tanggal dan ID dokumen. Perhitungan ulang dapat memerlukan waktu pada riwayat panjang.

17 unit test validasi, hak akses dan pemilihan dokumen replay berhasil dijalankan. Sintaks Python/JS dan parse template Jinja valid. Skenario integrasi HTTP/DB ditambahkan ke tests/test_transactions.py tetapi belum dapat dijalankan di lingkungan pembuatan karena dependensi (Jinja2, SQLAlchemy, Argon2 dan itsdangerous) tidak tersedia pada interpreter aplikasi. PostgreSQL/Railway belum diuji atau di-deploy. Untuk menjalankan seluruh pengujian di staging: install requirements.txt + httpx==0.28.1, lalu `python -m unittest discover -s tests -v`.
