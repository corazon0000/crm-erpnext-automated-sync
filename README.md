# TwentyCRM to ERPNext: Automated Sales Order Pipeline 🚀

Proyek ini adalah solusi **Sales Force Automation (SFA)** yang mengintegrasikan ekosistem CRM dengan sistem ERP. Dikembangkan untuk mengeliminasi input manual dalam pencatatan transaksi. Proyek ini merupakan bagian dari tugas magang dalam modul **3.3.3 Integrasi Pipeline Data TwentyCRM ke ERPNext**.

## 🏗️ Arsitektur Sistem
Sistem bekerja dengan alur sebagai berikut:
1. **TwentyCRM**: Interface sales untuk mengelola *Deal*.
2. **n8n (Middleware)**: Menangkap Webhook dan menyimpan data mentah ke **MinIO**.
3. **DuckLake (DuckDB)**: Mengolah data mentah dari MinIO, melakukan pembersihan, dan validasi.
4. **ERPNext**: Tujuan akhir di mana *Sales Order* dibuat secara otomatis melalui REST API.

## 📁 Struktur Repositori
- `minio_ducklake.py`: Skrip untuk menarik data dari MinIO dan meregistrasinya ke dalam katalog metadata DuckLake.
- `sync_erpnext.py`: Skrip utama untuk sinkronisasi data ke ERPNext (Membuat *Customer* dan *Sales Order*).
- `Dokumentasi_TwentyCRM_1.pdf`: Laporan teknis lengkap mengenai arsitektur dan konfigurasi sistem.
- `sync_history.duckdb`: Database lokal untuk melacak record mana saja yang sudah berhasil disinkronisasi (mencegah duplikasi).

## 📺 Video Demonstrasi
Anda dapat melihat simulasi otomatisasi sistem ini pada video berikut:
👉 [**Lihat Video Demo Integrasi**](https://drive.google.com/file/d/1k28BF7e-6KSqhbj33LhakCvfpobq3VVU/view?usp=drive_link)

## 🛠️ Tech Stack
- **Database/Engine**: PostgreSQL, DuckDB, MinIO.
- **Languages**: Python (Pandas, Requests, DuckDB-Python).
- **Automation**: n8n.
- **Platform**: TwentyCRM & ERPNext.

## 🚀 Cara Menjalankan
1. Pastikan kredensial MinIO dan ERPNext sudah diatur di file `.py`.
2. Jalankan `python minio_ducklake.py` untuk memperbarui data dari Data Lake.
3. Jalankan `python sync_erpnext.py` untuk mengirimkan transaksi yang tervalidasi ke ERPNext.
