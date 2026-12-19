> Catatan historis. Alur draft/posting dan izin Posting sudah digantikan oleh pencatatan otomatis dan CRUD di v2.6; lihat README_UPDATE_v2.6.md.

# aciscounting.id v2.5 — Informasi Paket & Hak Akses per Modul

Basis: seluruh source v2.4 (bugfix, multi-gudang, impor Excel, serta monitoring admin dari v2.3). Tidak ada penggantian desain, file database, kredensial, atau konfigurasi Railway.

## Informasi Paket & Versi

Buka **Pengaturan → Informasi Paket & Versi**, atau klik label FREE/PRO di header. Halaman menampilkan nama perusahaan, versi aplikasi (v2.5.0), paket efektif FREE/PRO, status paket, tanggal berakhir PRO, dan sisa hari. PRO berlaku hingga akhir tanggal yang tersimpan (WIB); sisa hari kalender termasuk hari ini. FREE tidak memiliki kedaluwarsa. PRO yang telah berakhir tampil sebagai FREE dengan tanggal kedaluwarsa sebelumnya. Fitur PRO tetap mengikuti pemeriksaan server.

Informasi paket dapat dilihat setiap pengguna yang login; pengguna yang tidak memiliki akses Dashboard diarahkan ke informasi paket setelah login. Aktivasi/perpanjangan tetap melalui panel administrator platform sebelumnya.

## Hak Akses

Di **Pengaturan → Hak Akses**, Owner memilih role (Admin, Akuntansi, Penjualan, Pembelian, Viewer) lalu mengatur izin setiap modul secara terpisah. Ada 39 modul unik, dengan aksi sesuai kemampuan masing-masing:

- Lihat (Read/View): akses halaman dan daftar.
- Tambah (Create): buat data baru/draft, termasuk impor Excel dan preset COA.
- Edit (Update): ubah data/draft.
- Hapus (Delete): hapus data/draft selama aturan bisnis mengizinkan.
- Posting: khusus transaksi, untuk membukukan draft. Membuka kembali atau menghapus transaksi terposting juga memerlukan Posting, karena aksi tersebut membatalkan jurnal/stok.

Jika Lihat tidak dicentang, tindakan lainnya tidak bisa digunakan. Laporan, Dashboard, Audit Trail dan informasi bersifat baca saja. Pengaturan Tema, Cutoff dan Desain Cetakan memiliki Lihat/Edit; pengaturan pengguna dan hak akses tetap khusus Owner untuk mencegah perubahan role atau pemberian hak kepada diri sendiri. Role tetap berlaku untuk semua anggota dengan role yang sama dalam satu perusahaan.

Izin dievaluasi di backend pada endpoint terkait, tidak hanya dengan menyembunyikan menu atau tombol. Menu yang tidak diizinkan tidak ditampilkan, detail draft/master pada role baca-saja dinonaktifkan untuk edit, dan daftar Semua Transaksi difilter menurut izin modul. Endpoint historis bank_in/bank_out memakai izin Kas/Bank Masuk/Keluar yang sama, sesuai menu yang menggabungkannya.

Dashboard, laporan dan audit adalah modul tersendiri yang dapat berisi ringkasan data keuangan lintas transaksi; atur hak Lihat modul-modul tersebut bila data ringkasan harus dibatasi. Referensi nama/kode barang, gudang, akun dan pihak yang diperlukan dalam transaksi tetap tersedia untuk pengguna yang mendapat izin input/edit; tidak berarti pengguna tersebut dapat membuka halaman CRUD master terkait.

## Kompatibilitas

- Tidak diperlukan perubahan skema database. Tabel role_rules yang ada menyimpan izin baru dengan kunci modul unik.
- Pengaturan lama grup masters, documents, reports, print, audit, access, settings tetap dijadikan fallback sampai Owner menyimpan matriks baru untuk role tersebut. Satu aturan baru mengalahkan aturan grup lama. Izin default untuk CRUD transaksi/master tidak diubah (kecuali tindakan yang memerlukan Posting dan pengelolaan role hanya Owner). Checkbox menampilkan izin **efektif**, bukan hanya aturan yang pernah tersimpan.
- Setelah pengaturan satu role disimpan, aturan per modul berlaku untuk role tersebut. Aturan lama tidak dihapus. Paket FREE/PRO dan kuota lama tetap terpisah dari role; role yang diberi izin tidak membatalkan batas paket, cutoff atau lock period.
- Saldo awal historis di Semua Transaksi hanya terlihat oleh Owner dan dibetulkan melalui Master Data, bukan endpoint dokumen umum.
- Sebelum deploy, backup PostgreSQL; jalankan uji staging memakai salinan database. Periksa ulang izin efektif kelima role sebelum digunakan di produksi.

## Pengujian

Telah dilakukan:
- 9 unit test kebijakan hak akses dan masa paket, serta 4 unit test v2.4: seluruhnya lulus.
- Pemeriksaan statis guard pada 31 endpoint, tiga aksi khusus Owner, dan pembatalan posting.
- Compile Python, pemeriksaan sintaks JavaScript dan template Jinja.
- Render contoh 11 modul transaksi untuk Owner dan Viewer, matriks hak akses, master baca-saja, pengaturan, Semua Transaksi dan tiga status paket (FREE/PRO aktif/PRO kedaluwarsa).

Belum terverifikasi: tes HTTP FastAPI/SQLAlchemy/SQLite tidak dapat dijalankan di lingkungan penyusunan karena paket Jinja2 untuk interpreter aktif, SQLAlchemy dan Argon2 tidak tersedia. Tidak dilakukan deploy atau pengujian browser/database PostgreSQL produksi.

Tes integrasi hak akses baru disertakan dalam tests/test_access_integration.py. Jalankan pada lingkungan terisolasi (tes membuat database SQLite sementara):

    python -m pip install -r requirements.txt
    python -m pip install httpx==0.28.1
    python -m unittest discover -s tests -v
