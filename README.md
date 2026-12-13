# Sistem Inventaris: Secure Containerized Application

Tugas Personal Cloud Computing: **Build → Containerize → Test → Secure → Document**

Aplikasi web Sistem Inventaris berbasis Python Flask dan SQLite yang dikemas dalam Docker container, lengkap dengan security assessment dan security hardening dasar.

**Penulis:** Ghifari Ahmad Maulana (Kelas Pagi A), STT Wastukancana

---

## Fitur

- Login dan logout (autentikasi dengan password ter-hash)
- Dashboard: jumlah jenis barang, total stok, nilai persediaan, daftar stok menipis
- Data barang: lihat, tambah, ubah, hapus
- Transaksi stok masuk dan keluar (stok tidak boleh negatif) beserta riwayatnya
- Panel admin: daftar pengguna dan audit log
- RBAC dengan dua role: **ADMIN** dan **USER**

| Fitur | ADMIN | USER |
|---|---|---|
| Lihat dashboard, barang, transaksi | Ya | Ya |
| Tambah, ubah, hapus barang | Ya | Tidak |
| Catat transaksi stok | Ya | Tidak |
| Panel admin dan audit log | Ya | Tidak (403 ACCESS DENIED) |

## Teknologi

Python 3.12, Flask 3.1.0, Gunicorn 23.0.0, SQLite, Docker, VS Code.

## Struktur Proyek

```
inventaris-secure/
├── app.py
├── requirements.txt
├── Dockerfile
├── .dockerignore
├── .gitignore
├── .env.example
├── README.md
├── screenshots/
└── templates/
```

## Cara Menjalankan

### 1. Siapkan file `.env`

Salin `.env.example` menjadi `.env`, lalu isi dengan nilai milikmu sendiri:

```
SECRET_KEY=isi-string-acak-panjang
ADMIN_PASSWORD=isi-password-admin
USER_PASSWORD=isi-password-user
```

Contoh membuat SECRET_KEY acak:

```
python -c "import secrets; print(secrets.token_hex(32))"
```

> File `.env` **tidak boleh** di-commit ke Git (sudah ada di `.gitignore` dan `.dockerignore`).

### 2. Jalankan dengan Docker

```
docker build -t inventaris-secure .
docker run -d --name inventaris -p 5000:5000 --env-file .env inventaris-secure
docker ps
```

Buka http://localhost:5000 lalu login dengan username `admin` atau `user` dan password sesuai isi `.env`.

Menghentikan dan menghapus container:

```
docker stop inventaris
docker rm inventaris
```

### 3. (Opsional) Jalankan lokal tanpa Docker (Windows PowerShell)

```
python -m venv venv
Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass
venv\Scripts\activate
pip install -r requirements.txt
Get-Content .env | ForEach-Object { $k,$v = $_ -split '=',2; Set-Item "env:$k" $v }
python app.py
```

## Security Hardening

| Kontrol | Implementasi |
|---|---|
| Authentication | Login username dan password, hash dengan Werkzeug, cookie session HttpOnly dan SameSite=Lax |
| Authorization / RBAC | Decorator `role_required("ADMIN")`; USER yang mengakses halaman admin mendapat 403 |
| Least privilege | USER hanya melihat data; proses container berjalan sebagai non-root |
| Secret management | Secret dibaca dari environment variable, tidak ada di source code maupun image |
| Container security | Image `python:3.12-slim`, `USER appuser` (uid 10001), `.dockerignore`, versi dependency dipatok |
| Proteksi tambahan | Token CSRF pada form POST, query berparameter (anti SQL injection), audit log |

## Security Audit Matrix (ringkas)

| No | Asset | Threat | Vulnerability | Risk | Security Control | Status |
|---|---|---|---|---|---|---|
| 1 | Akun pengguna | Pencurian kredensial | Tidak ada login / password lemah | High | Login + password hash | Fixed |
| 2 | Database | Akses tanpa izin | Tidak ada otorisasi | High | RBAC | Fixed |
| 3 | Source code | Kebocoran secret | Password hard-code | High | Environment variable | Fixed |
| 4 | Container | Privilege escalation | Berjalan sebagai root | Medium | Non-root user | Fixed |
| 5 | Fungsi admin | Operasi tidak sah | Access control lemah | High | Authorization (403) | Fixed |

Matriks lengkap ada di laporan.

## Pengujian Keamanan

| Test | Skenario | Hasil |
|---|---|---|
| 1 | Username dan password benar | Login berhasil |
| 2 | Password salah | Login ditolak |
| 3 | USER membuka `/admin` | 403 ACCESS DENIED |
| 4 | Cari credential di source code dan image | Tidak ditemukan |
| 5 | Cek user di container | `whoami` = `appuser` |

Perintah untuk Test 4 dan 5:

```
docker history inventaris-secure
docker exec inventaris whoami
docker exec inventaris id
```

## Screenshot

Letakkan screenshot di folder `screenshots/` dan sesuaikan nama file di bawah ini.

| Keterangan | Gambar |
|---|---|
| Halaman login | ![Login](screenshots/01-login.png) |
| Login berhasil (dashboard) | ![Dashboard](screenshots/02-dashboard.png) |
| Login gagal | ![Login gagal](screenshots/03-login-gagal.png) |
| Barang sebagai ADMIN | ![Admin](screenshots/04-barang-admin.png) |
| Barang sebagai USER | ![User](screenshots/05-barang-user.png) |
| Akses ditolak (403) | ![403](screenshots/06-403.png) |
| docker build | ![Build](screenshots/07-docker-build.png) |
| docker images dan docker ps | ![Docker](screenshots/08-docker-ps.png) |
| Container non-root | ![Non-root](screenshots/09-whoami.png) |

## Keterbatasan dan Pengembangan Selanjutnya

- Data SQLite berada di dalam container (belum memakai volume Docker).
- Belum memakai HTTPS, rate limiting, account lockout, maupun MFA.
- Belum ada vulnerability scanning pada image (misalnya Docker Scout atau Trivy).
- Belum ada fitur manajemen pengguna dan ganti password.

## Catatan

Proyek ini dibuat untuk keperluan pembelajaran (konsep dan implementasi security dasar), bukan untuk lingkungan production.
