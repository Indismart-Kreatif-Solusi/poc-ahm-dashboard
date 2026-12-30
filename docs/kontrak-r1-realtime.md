# Usulan revisi kontrak API: R1 Real-time

> **Status: backend sudah diimplementasikan, belum dirilis.** Teks kontrak ini sendiri masih usulan; tim frontend sudah setuju. Teks di bawah menggantikan bagian "R1. Real-time" pada https://docs-ahm.indismart.co.id/.

---

#### R1. Real-time - `GET /api/v1/stream/events` (SSE)

Supaya label "Live", "baru saja", dan Live People Count ter-update tanpa polling. Data hanya mengalir dari server ke client. Target: sampai dalam 3 detik sejak data tersimpan (belum diukur).

**Request**

- Header `Authorization: Bearer <access_token>`, role `admin` atau `viewer`. Tidak ada query parameter. Token tidak boleh ditaruh di URL.
- `EventSource` bawaan browser tidak bisa dipakai karena tidak bisa mengirim header. Baca dengan `fetch` dan `ReadableStream`.

**Response** `200 text/event-stream`. Tiap pesan diakhiri baris kosong. Baris yang diawali `:` adalah keepalive (tiap 15 detik), bukan data.

```
event: occupancy.updated
data: {"as_of":"...","current_count":1248, ...}

: keepalive

```

`data` berupa JSON satu baris **tanpa** pembungkus `{success,data}`. Semua waktu berformat RFC 3339 dan bisa memuat pecahan detik.

**Gagal sebelum `200`** (format error umum `{success:false,error}`)

| HTTP | `error.code` | Kapan | Tindakan client |
| --- | --- | --- | --- |
| 401 | `UNAUTHORIZED` / `TOKEN_EXPIRED` | Token tidak sah, kedaluwarsa, atau sesi dicabut | Refresh token lalu sambung ulang; bila ditolak, ke halaman login |
| 429 | `TOO_MANY_REQUESTS` | Lebih dari 8 stream untuk satu user | Jangan coba ulang cepat |
| 503 | `SERVICE_UNAVAILABLE` | Kapasitas server penuh (32 stream) atau layanan belum siap | Coba ulang dengan backoff |

##### Event

| Event | Kapan dikirim | Dipakai di |
| --- | --- | --- |
| `occupancy.updated` | saat tersambung, saat data berubah, dan tiap 20 detik | Dashboard, Okupansi, Peta Area, Live View |
| `detection.created` | ada deteksi baru (arus orang maupun pelanggaran) | History Deteksi |
| `violation.created` | ada pelanggaran baru | Dashboard (card Pelanggaran Safe Zone), Live View, Pelanggaran, badge sidebar |
| `camera.status_changed` | status kamera berubah | Live View, Peta Area, Log Deteksi |

Dalam satu kiriman, `occupancy.updated` datang lebih dulu, lalu event deteksi (urut `detected_at`), lalu event kamera.

##### `occupancy.updated`

Sama dengan `data` pada O1 (`period=today`, semua area), ditambah `zones[]`.

```json
{
  "as_of": "2026-11-16T16:35:02.481230+07:00",
  "current_count": 1248,
  "capacity": 1800,
  "utilization_pct": 69.3,
  "change_15m_pct": 7.4,
  "peak": { "count": 1262, "at": "2026-11-16T14:10:00+07:00" },
  "highest_zone": { "id": 1, "name": "Area Tengah", "utilization_pct": 92.0 },
  "entries": { "count": 3412, "change_pct_vs_previous": 5.2 },
  "exits": { "count": 2164 },
  "zones_over_threshold": {
    "threshold_pct": 85,
    "count": 2,
    "total_zones": 5,
    "zones": [
      { "id": 1, "name": "Area Tengah", "utilization_pct": 92.0 },
      { "id": 2, "name": "Ramp Masuk", "utilization_pct": 87.3 }
    ]
  },
  "cameras": { "online": 5, "total": 6 },
  "zones": [
    { "id": 1, "current_count": 460, "utilization_pct": 92.0, "status": "critical" },
    { "id": 2, "current_count": 131, "utilization_pct": 87.3, "status": "warning" },
    { "id": 3, "current_count": 302, "utilization_pct": 67.1, "status": "safe" },
    { "id": 4, "current_count": 307, "utilization_pct": 55.8, "status": "safe" },
    { "id": 5, "current_count": 48, "utilization_pct": 32.0, "status": "safe" }
  ]
}
```

- `peak`, `change_15m_pct`, dan `entries.change_pct_vs_previous` bisa `null`.
- Bila tidak ada zona aktif, `highest_zone` berisi `{"id":0,"name":"-","utilization_pct":0.0}` dan `zones` berisi `[]`.
- `zones[]` urut dari utilisasi tertinggi. Nama, tipe, kapasitas, dan kamera per zona tetap diambil dari O2.
- `status`: `safe` (< 85%), `warning` (85% sampai di bawah 90%), `critical` (≥ 90%).

##### `detection.created` dan `violation.created`

Isinya satu item D1. **Satu pelanggaran menghasilkan dua event** dengan isi sama: `detection.created` lalu `violation.created`.

```json
{
  "id": 48213,
  "event_code": "SZ-48213",
  "detected_at": "2026-11-16T16:35:02+07:00",
  "type": "safe_zone_violation",
  "type_label": "Pelanggaran safe zone",
  "violation_type": "restricted_zone",
  "zone": { "id": 2, "name": "Ramp Masuk", "type": "entry_access", "type_label": "Akses masuk" },
  "camera": { "id": 1, "code": "CAM-01", "name": "CAM-01 Ramp Masuk" },
  "direction": null,
  "snapshot_url": "https://cdn.ahm.local/snapshots/SZ-48213.jpg",
  "thumbnail_url": "https://cdn.ahm.local/snapshots/SZ-48213_thumb.jpg"
}
```

`snapshot_url` dan `thumbnail_url` bisa `null`. URL-nya publik dan tidak kedaluwarsa, sama seperti D1.

Item `people_flow` memakai `event_code` `CE-...` dan `direction` `IN` atau `OUT`; `violation_type`, `snapshot_url`, dan `thumbnail_url` selalu `null`.

Baris yang diumumkan:

- Baris yang `detected_at`-nya sebelum 00:00 WIB hari ini dan juga lebih dari 15 menit lalu tidak diumumkan.
- Baris yang `detected_at`-nya di depan jam server ditahan sampai jatuh tempo. Bila tidak ada client tersambung saat baris itu disimpan, atau semua stream ditutup selama menunggu, baris itu baru terlihat saat D1 diambil lagi.

##### `camera.status_changed`

```json
{ "camera_id": 5, "status": "offline", "changed_at": "2026-11-16T16:35:02.481230+07:00" }
```

`changed_at` adalah waktu server mengetahui perubahan. Kamera yang baru ditambah atau dihapus tidak menghasilkan event.

##### Stream ditutup server

Tidak ada event penutup dan tidak ada replay (`Last-Event-ID`). Penyebabnya:

- token kedaluwarsa atau sesi dicabut;
- client terlalu lambat membaca;
- server kehilangan koneksi database atau di-deploy ulang;
- deteksi masuk sangat banyak sekaligus (sekitar 1.000 baris).

Client menyambung ulang dengan backoff dan jeda acak.

##### Aturan client

1. Sambungkan stream dulu, baru ambil data REST.
2. Setiap tersambung ulang, ambil ulang D1, C1, O2, M1, V1-V3, dan O1 bila area difilter.
3. Dedupe deteksi berdasarkan `id`.
4. Tampilkan "terputus" bila lebih dari 30 detik tidak ada data maupun keepalive.
5. **Periode:** `entries`, `exits`, dan `peak` hanya dipakai card berperiode `today` atau `live`. `entries.change_pct_vs_previous` hanya untuk `today`. Field lain tidak bergantung periode.
6. **Filter area:** field ringkasan berlaku untuk "Semua area". Saat area difilter, pakai `zones[]`, dan ambil ulang O1 `?zone_id=` saat angka zona itu berubah.
7. **Data master:** bila `capacity`, `cameras.total`, atau daftar `id` di `zones[]` berubah, ambil ulang O2, M1, dan C1. Perubahan nama atau tipe zona, serta nama atau zona kamera, tidak diumumkan; client melihatnya saat halaman dibuka lagi atau stream tersambung ulang.
8. **Pelanggaran:** saat `violation.created` masuk, ambil ulang V1-V3 dan D1 yang sedang tampil: card Pelanggaran Safe Zone, halaman Pelanggaran, badge sidebar, Pelanggaran Terbaru ("19 hari ini"), dan Snapshot Pelanggaran ("12 terbaru dari 19"). Cukup sekali untuk event yang datang berbarengan.
9. **History Deteksi:** saat `detection.created` masuk dan tabel menampilkan halaman 1, urutan terbaru, dengan rentang yang mencakup hari ini, ambil ulang D1 dengan filter dan pencarian aktif, paling sering sekali per 5 detik. Di halaman lain, jangan ubah baris yang sedang dibaca.
10. **Label waktu:** "diperbarui 16:35" di Denah Parkir memakai `as_of` dari stream, bukan `updated_at` M1.

##### Polling

| Data | Setelah memakai stream |
| --- | --- |
| O1, M1, D1, C1 | polling dimatikan |
| O2 untuk tabel Okupansi per Zona dan donut Okupansi per Zona | polling tetap; seluruh isi kedua card diambil dari O2, supaya "Saat ini", "Puncak periode", dan persen berasal dari waktu yang sama |
| O2 untuk card lain (Peta Kepadatan, list Zona, "Isi zona saat ini") | angka dari `zones[]`; O2 hanya diambil saat halaman dibuka, tersambung ulang, dan data master berubah |
| O3 (sparkline dan chart arus) | polling tetap |

Bila stream tidak tersedia, polling lama (O1/O2 15-30 detik, D1 5-10 detik) tetap menjadi cadangan.

##### Log Deteksi (sudah tersedia)

Jumlah event per kamera memakai stream terpisah yang sudah berjalan: `GET /api/v1/cameras/event-counts/stream` (opsional `zone_id`), event `camera.event_counts.snapshot`. Berbeda dari R1, `data`-nya memakai pembungkus `{success,data}` dan batasnya 4 stream per user.

Di HTTP/1.1 browser membatasi 6 koneksi per origin; halaman yang memakai kedua stream menghabiskan 2.

---

## Perubahan dari teks R1 sekarang

| Hal | Sekarang | Usulan |
| --- | --- | --- |
| Transport | `WS /ws` atau SSE `/stream/events` | SSE saja |
| Auth | `?token=` di URL | Bearer di header |
| `occupancy.updated` | `as_of`, `current_count`, `utilization_pct`, `zones[]` | ditambah seluruh field O1 |
| Pelanggaran | tidak disebut apakah ikut `detection.created` | ikut |
| Batas, error, penutupan, aturan client | belum ada | seperti di atas |

## Bagian lain di kontrak yang ikut berubah

- Bagian 1, "Format response": R1 dikecualikan dari pembungkus `{success,data}` untuk `data` event. Error sebelum `200` tetap memakai format umum.
- Bagian 1, tabel error: tambah `429 TOO_MANY_REQUESTS` dan `503 SERVICE_UNAVAILABLE`.
- Bagian 2, baris R1: `GET /stream/events` (SSE).
- Bagian 2, kelompok Kamera: tambah `GET /cameras/event-counts/stream` (SSE), dipakai di Okupansi, card "Log Deteksi".
- Bagian 5.3, 5.4, 5.6, 5.7, dan 5.8, baris "Update live": ganti `R1 WS /ws` menjadi `R1 SSE /stream/events`.
- Bagian 5.3, baris "Update live": tambah event `violation.created`.

## Perlu disepakati

| Pihak | Pertanyaan |
| --- | --- |
| Tim AI | Bisakah server AI disinkronkan dengan NTP? Deteksi bertimestamp di depan jam backend ditahan sampai waktunya tiba. |
| Kontrak | Apakah `snapshot_url` publik bisa diterima? Kontrak menyarankan signed URL. |
| Desain | Peta Kepadatan mewarnai 80% dan 79% oranye, sedangkan kontrak menetapkan Waspada mulai 85%. R1 mengikuti kontrak; setuju desainnya disesuaikan? |
