# Laporan Uji Event Counts Playground (Windows, Tanpa Docker)

> **Tanggal uji:** 7 Desember 2026
> **Branch uji:** `temp/event-counts-playground`
> **Lingkungan:** Windows 11 · PostgreSQL 17.6 native (port 5432) · Python 3.13 · uvicorn · backend FastAPI di port 8000
> **Tujuan:** memastikan playground realtime jumlah event kamera bisa dijalankan dan dipakai di mesin Windows tanpa Docker, lalu memperbaiki bug yang menghalangi pemakaian normalnya.

---

## 1. Ringkasan

| Aspek | Hasil |
| :--- | :--- |
| Playground jalan dari lokasi asli repo | ✅ (bukan salinan di folder temp) |
| Halaman UI (`http://127.0.0.1:8088`) | ✅ HTTP 200 |
| Login ke playground | ✅ `viewer` berhasil |
| Katalog kamera & zona | ✅ 6 kamera, 5 zona |
| Stream SSE dari backend | ✅ tersambung, snapshot berulang |
| `POST /api/detections` (tulis ke DB) | ✅ **201** setelah perbaikan |
| `smoke.py` (3 skenario) | ✅ **3/3 PASS** |
| Bug ditemukan | **1 bug nyata** — `ProactorEventLoop` → 503 |
| Perubahan kode | **+15 / −2 baris**, 1 file (`playground.py`) |
| Data uji yang tertinggal | 0 (sudah dibersihkan, `detections` kembali 16 baris) |

**Kesimpulan:** playground bisa dipakai penuh di Windows. Tanpa perbaikan di §3, tombol "tambah deteksi" **tidak akan pernah berhasil** walaupun UI terlihat normal.

---

## 2. Cara menjalankan

### 2.1 Prasyarat

Backend harus jalan lebih dulu di port 8000 **dengan `--reload`** (lihat [`setup-lokal-windows.md`](./setup-lokal-windows.md) §3), karena SSE juga terkena masalah `ProactorEventLoop`.

```powershell
# dari folder backend/
uv run --locked --no-sync uvicorn app.main:app --host 127.0.0.1 --port 8000 `
  --reload --no-access-log --log-level info --ws none
```

File `.env` di **root proyek** juga wajib ada (gitignored, berisi turunan `backend/.env` plus variabel `PLAYGROUND_*`).

### 2.2 Jalankan playground

```powershell
# dari root proyek
uv run --env-file .env --script tools/event-counts-playground/playground.py
```

Lalu buka **http://127.0.0.1:8088**.

### 2.3 Kalau port 8088 sudah dipakai

Gejalanya:

```
ERROR: [Errno 10048] error while attempting to bind on address ('127.0.0.1', 8088)
```

Artinya ada proses lain (biasanya playground dari sesi sebelumnya) yang masih memegang port. Bebaskan dulu:

```powershell
Get-NetTCPConnection -LocalPort 8088 -State Listen |
  ForEach-Object { Stop-Process -Id $_.OwningProcess -Force }
```

Ini bukan bug kode dan bukan masalah `.env`.

---

## 3. Bug yang ditemukan dan diperbaiki

### 3.1 Gejala

UI playground terbuka normal, stream SSE jalan, tabel 6 kamera tampil. Tapi setiap kali menekan **"Picu deteksi uji"**:

```
HTTP 503
{"detail":"Penyimpanan gagal. Cek koneksi, izin tulis, dan kecocokan DB dengan API."}
```

### 3.2 Kenapa menyesatkan

`playground.py` menangkap semua `psycopg.Error` lalu mengubahnya menjadi 503 generik. Pesan "cek koneksi, izin tulis, dan kecocokan DB" mengarahkan ke tiga hal yang **semuanya sudah benar** (DB hidup, `ahm_user` punya izin tulis, nama DB cocok). Penyebab aslinya tidak muncul di log, jadi orang akan menghabiskan waktu memeriksa kredensial.

### 3.3 Akar masalah

Blok `__main__` lama memanggil `uvicorn.run(app, ...)` dengan `loop="auto"`. Di Windows, `loop="auto"` menghasilkan `ProactorEventLoop`:

```python
# uvicorn/loops/asyncio.py
def asyncio_loop_factory(use_subprocess: bool = False):
    if sys.platform == "win32" and not use_subprocess:
        return asyncio.ProactorEventLoop
    return asyncio.SelectorEventLoop
```

`psycopg.AsyncConnection` menolak event loop itu:

```
psycopg.InterfaceError: Psycopg cannot use the 'ProactorEventLoop' to run in async mode.
```

Ini bug yang **sama** dengan yang membuat SSE backend gagal 503, hanya saja muncul di proses playground.

### 3.4 Percobaan yang tidak berhasil

| Pendekatan | Hasil | Alasan |
| :--- | :--- | :--- |
| `asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())` | ❌ tidak menolong | uvicorn memanggil `asyncio.run(..., loop_factory=...)` eksplisit, sehingga policy global diabaikan |
| `uvicorn.run(..., loop="asyncio")` | ❌ tetap Proactor | `"asyncio"` di Windows juga memetakan ke `ProactorEventLoop` |
| Menjalankan dengan `--reload` | ✅ berhasil (workaround) | uvicorn jalan sebagai subprocess → `use_subprocess=True` → `SelectorEventLoop` |
| Memberi `SelectorEventLoop` langsung | ✅ berhasil (perbaikan dipilih) | tidak butuh flag tambahan, perilaku sama dengan `--reload` |

### 3.5 Perbaikan

Kuncinya ada di `uvicorn/server.py`: `Server.run()` ternyata hanya membungkus `serve()`.

```python
def run(self, sockets=None) -> None:
    return asyncio_run(self.serve(sockets=sockets), loop_factory=self.config.get_loop_factory())
```

Jadi `serve()` bisa dipanggil langsung dengan `SelectorEventLoop`, tanpa file tambahan dan tanpa flag `--reload`:

```python
if __name__ == "__main__":
    import asyncio
    import sys

    # Windows: uvicorn.run() memakai ProactorEventLoop, sedangkan psycopg async
    # menolaknya, sehingga POST /api/detections selalu 503 "Penyimpanan gagal".
    # Server.run() hanya membungkus serve() dengan asyncio.run(loop_factory=...),
    # jadi di Windows kita panggil langsung dengan SelectorEventLoop.
    server = uvicorn.Server(uvicorn.Config(
        app, host="127.0.0.1", port=int(os.getenv("PLAYGROUND_PORT", "8088")),
        proxy_headers=False, access_log=False, ws="none",
    ))
    if sys.platform == "win32":
        asyncio.run(server.serve(), loop_factory=asyncio.SelectorEventLoop)
    else:
        server.run()
```

Dampak: **+15 / −2 baris**, hanya di blok `__main__`. Linux/macOS tetap lewat `server.run()` seperti semula, jadi tidak ada regresi.

Commit: `7aaa5d4` di branch `temp/event-counts-playground`.

---

## 4. Hasil uji setelah perbaikan

### 4.1 Endpoint playground

```text
target   : {"api":"http://127.0.0.1:8000","database":"127.0.0.1:5432/ahm_dashboard"}
index    : HTTP 200
login    : OK
katalog  : 6 kamera, 5 zona
POST /api/detections → HTTP 201 {"camera_id":1,"zone_id":2}
```

### 4.2 Uji otomatis `smoke.py`

```powershell
cd tools\event-counts-playground
..\..\backend\.venv\Scripts\python.exe smoke.py
```

```text
PASS: initial snapshots, cross-origin rejection, committed detection increments counts
PASS: zone B changes the unfiltered stream but not zone A
PASS: reconnect snapshot includes a detection committed while disconnected
```

Ketiga skenario lolos, sama seperti sebelum perbaikan — artinya patch tidak merusak apa pun.

### 4.3 Bukti visual di UI

Diambil dari `http://127.0.0.1:8088` setelah login:

| Elemen | Nilai teramati |
| :--- | :--- |
| Status koneksi | `Tersambung · Semua zona` |
| Snapshot | `Snapshot #5 · Semua zona · 6 kamera` |
| Tabel event | CAM-01: 6 · CAM-02: 9 · CAM-03: 1 · CAM-04: 2 · CAM-05: 0 · CAM-06: 2 |

Snapshot bertambah (`#5`) menandakan SSE benar-benar menerima push berulang, bukan sekadar satu kali fetch.

### 4.4 Kebersihan data

`smoke.py` dan tombol playground menulis ke tabel `detections` sungguhan dengan `description = 'Event Counts Playground'`. Setelah semua uji:

```sql
SELECT count(*) FILTER (WHERE description = 'Event Counts Playground') AS playground,
       count(*) AS total
FROM detections;
-- playground = 0, total = 16
```

Tidak ada data uji yang tertinggal.

---

## 5. Catatan penting: playground memakai DB yang sama dengan backend dev

Docstring `smoke.py` menyebut *"isolated, seeded local dev database"*, tetapi di setup Windows native ini **hanya ada satu database**: `ahm_dashboard`. Playground dan backend menunjuk ke DB yang sama.

Konsekuensinya:

- Setiap klik "Picu deteksi uji" di playground **mengubah angka okupansi** yang tampil di dashboard frontend.
- `smoke.py` juga menulis data sungguhan, bukan data sandbox.
- Data uji harus dibersihkan manual (§4.4).

Kalau ingin eksplorasi tanpa mengotori data dev, perlu database kedua (mis. `ahm_playground`) plus backend kedua di port lain. Belum dibuat karena di luar lingkup uji ini.

---

## 6. Keterbatasan

1. **Belum ada isolasi DB.** Lihat §5.
2. **Uji hanya di Windows.** Perilaku Linux/macOS tidak diubah, tetapi juga tidak diuji ulang di mesin ini.
3. **`playground.py` menelan pesan error asli.** Semua `psycopg.Error` menjadi 503 generik. Untuk debugging, pertimbangkan menambahkan log `exc_info=True` di handler-nya — tapi hati-hati jangan sampai kredensial ikut tercetak.
4. **`smoke.py` butuh `PLAYGROUND_TEST_PASSWORD`** dari `.env` root; tanpa itu skrip tidak bisa jalan.
5. **Tidak ada proteksi terhadap playground yang tertinggal jalan.** Kalau sesi sebelumnya tidak dimatikan, port 8088 bentrok (§2.3).

---

## 7. Berkas terkait

| Berkas | Isi |
| :--- | :--- |
| `tools/event-counts-playground/playground.py` | server playground + perbaikan `SelectorEventLoop` |
| `tools/event-counts-playground/smoke.py` | 3 skenario uji SSE + insert |
| `tools/event-counts-playground/index.html`, `ui.js` | UI playground |
| [`laporan-uji-api.md`](./laporan-uji-api.md) | uji 18 endpoint backend + integrasi frontend |
| [`setup-lokal-windows.md`](./setup-lokal-windows.md) | setup tanpa Docker, termasuk cara menjalankan playground |
