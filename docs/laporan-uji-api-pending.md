# Laporan Uji API Pending — Pelanggaran & Prediksi

> **Tanggal uji:** 10 Desember 2026
> **Branch kerja:** `temp/api-integration-pending` (dari `feature/api-integration` @ `af4b079`)
> **Sumber backend yang diuji:** `feat/occupancy-forecast` @ `2b5d006` — **belum merge ke `develop`**
> **Lingkungan:** lokal Windows — PostgreSQL 17 (native), backend FastAPI (port 8001), frontend Next.js 16.4.6 (port 3000)
> **Tujuan:** memastikan 6 endpoint Pelanggaran & Prediksi yang masih tertahan di PR benar-benar sesuai kontrak, lalu menyambungkannya ke frontend tanpa merusak halaman yang sudah jalan.

---

## 1. Ringkasan

| Aspek | Hasil |
| :--- | :--- |
| Endpoint baru yang diuji | **6** — semuanya `200` |
| Endpoint tersebut di `develop` | **404** (belum ada) — sudah dikonfirmasi dengan token `develop` sendiri |
| Mismatch kontrak ditemukan | **9 field** di 2 modul |
| File frontend diubah | **12** (semuanya di `frontend/src`) |
| `tsc --noEmit` / `eslint` | bersih, 0 error |
| Uji E2E browser (login → 7 halaman) | **0 exception, 0 console error, 0 HTTP error, 0 teks rusak** |
| Endpoint Pelanggaran/Prediksi terpanggil dari UI | semua `200`, angka di layar cocok dengan respons API |

Kesimpulan: **kontrak Pelanggaran (V1–V3) dan Prediksi (P1–P3) layak disambungkan.** Yang perlu dibereskan bukan backend, melainkan asumsi tipe di frontend — banyak field yang di mock selalu terisi, ternyata boleh `null`.

---

## 2. Kenapa perlu backend terpisah

Endpoint ini belum ada di `develop`. Kalau frontend diarahkan ke backend `develop` (port 8000), keenam path mengembalikan **404**, sehingga halaman Pelanggaran dan Prediksi jatuh ke error, bukan mock.

Karena itu diuji terhadap worktree terpisah di **`..\ahm-backend-pending`** (di luar folder frontend), dijalankan di **port 8001**. Backend `develop` tetap hidup di 8000 dan tidak disentuh. Tidak ada branch milik orang lain yang di-commit, di-push, atau di-merge.

---

## 3. Isolasi data uji

Data uji tidak boleh mengotori data `develop`. Solusinya bukan database baru (user DB tidak punya hak `CREATEDB`), melainkan **schema terpisah** di database yang sama:

```powershell
$env:PGOPTIONS = "-c search_path=ahm_pending"
```

Isi schema dibuat dari dump `public` dengan prefix diganti. Hasil verifikasi: 8/8 tabel identik dengan `public` sebelum data uji dimasukkan.

| Tabel | `public` | `ahm_pending` (sebelum uji) |
| :--- | ---: | ---: |
| `users` | 2 | 2 |
| `zones` | 5 | 5 |
| `cameras` | 6 | 6 |
| `floors` | 1 | 1 |
| `detections` | 20 | 20 |
| `auth_sessions` | 39 | 39 |
| `refresh_tokens` | 40 | 40 |
| `alembic_version` | 1 | 1 |

Untuk menguji agregasi dengan angka yang masuk akal, ke schema itu ditambahkan **12 pelanggaran** (`safe_zone_violation`: 7 `restricted_zone`, 5 `safety_line`) dan **45 arus masuk** (`people_flow` arah `IN`) pada 10 Des 2026 pukul 06:00–10:26 WIB. Setelah itu:

```
public.detections      = 20   (tidak berubah)
ahm_pending.detections = 77
```

Data `develop` tetap utuh sepanjang pengujian.

> Catatan: migration `feat/occupancy-forecast` identik dengan `develop` (9 file, head `c6evt0001`), jadi skema tabel tidak berubah — yang berbeda hanya kode service dan router.

---

## 4. Endpoint yang diuji

| # | Endpoint | Status | Catatan |
| :-: | :--- | :--- | :--- |
| V1 | `GET /violations/summary` | 200 | angka cocok dengan isi tabel |
| V2 | `GET /violations/timeseries` | 200 | `granularity=hour`, 11 bucket hari ini |
| V3a | `GET /violations/breakdown?group_by=type` | 200 | 2 jenis |
| V3b | `GET /violations/breakdown?group_by=zone` | 200 | 5 zona |
| V3c | `GET /violations/breakdown?group_by=camera` | 200 | 6 kamera |
| P1 | `GET /predictions/summary` | 200 | lihat temuan 7.1 |
| P2 | `GET /predictions/timeseries` | 200 | 24 bucket, `band_pct: 8` |
| P3 | `GET /predictions/zones` | 200 | 5 zona |

Contoh respons nyata (V1, setelah data uji masuk):

```json
{
  "total": 12,
  "by_type": [
    { "type": "restricted_zone", "label": "Masuk zona terlarang", "count": 7 },
    { "type": "safety_line", "label": "Lewat batas aman", "count": 5 }
  ],
  "change_pct_vs_previous": null,
  "previous_label": "kemarin",
  "top_zone": { "id": 1, "name": "Area Tengah", "count": 7, "pct": 58.3 },
  "top_camera": { "id": 2, "code": "CAM-02", "zone_name": "Area Tengah", "count": 4 },
  "rate_per_1000_entries": { "value": 266.7, "violations": 12, "entries": 45 }
}
```

`266.7` = `1000 × 12 / 45`, jadi rumusnya benar.

Contoh P3 (perhatikan `predicted_peak` **berbentuk objek**, bukan angka):

```json
{
  "zone": { "id": 1, "name": "Area Tengah", "type": "parking" },
  "capacity": 500,
  "current_count": 0,
  "predicted_peak": { "count": 8, "at": "2026-12-10T14:00:00+07:00" },
  "predicted_utilization_pct": 1.6,
  "status": "safe",
  "status_label": "Aman"
}
```

---

## 5. Mismatch kontrak yang diperbaiki

Semua mismatch di bawah **tidak terlihat saat mode mock** karena mock selalu mengisi field-nya. Baru muncul ketika data asli masuk.

### 5.1 Pelanggaran

| Field | Asumsi FE | Kenyataan backend | Tindakan |
| :--- | :--- | :--- | :--- |
| `summary.change_pct_vs_previous` | `number` | `null` bila periode pembanding kosong | jadi `number \| null`; UI menampilkan "Belum ada pembanding" |
| `summary.top_zone` | objek wajib | `null` bila belum ada pelanggaran | jadi `... \| null`; kartu menampilkan "—" + penjelasan |
| `summary.top_camera` | objek wajib | idem | idem |
| `summary.rate_per_1000_entries.value` | `number` | `null` bila `entries = 0` | jadi `number \| null` |
| `timeseries.summary.peak` | objek wajib | `null` bila semua bucket 0 | jadi `... \| null`; caption menampilkan "—" |
| `timeseries.series[].shift` | `string` | `null` bila jadwal shift malam tidak dikonfigurasi | jadi `string \| null` |

### 5.2 Prediksi

| Field | Asumsi FE | Kenyataan backend | Tindakan |
| :--- | :--- | :--- | :--- |
| `summary.predicted_peak` | objek wajib | `null` bila ada zona tanpa riwayat (lihat 7.1) | jadi `... \| null` |
| `summary.predicted_peak.utilization_pct` | wajib | hanya ada bila `predicted_peak` ada | jadi `number \| null` |
| `zones[].predicted_peak` + `zones[].peak_at` | dua field angka/string | satu objek `{ count, at }` atau `null` | tipe DTO baru + fungsi perataan di service |
| `zones[].status` / `status_label` | wajib | `null` bila zona tanpa prediksi | jadi nullable; tabel menampilkan "Belum ada prediksi" |
| `zone.type_label` | dipakai | tidak dikirim P3 (hanya `id`, `name`, `type`) | sudah opsional, tabel tidak memakainya |

Bentuk mock `predictions-zones.json` ikut diubah mengikuti DTO backend (objek bersarang), supaya mode mock dan mode API memakai jalur kode yang sama. Perataan ke bentuk tabel dilakukan sekali di `prediction-service.ts`, bukan di komponen.

---

## 6. Perubahan frontend

| File | Perubahan |
| :--- | :--- |
| `lib/constants.ts` | tambah pattern `/violations/(summary\|timeseries\|breakdown)` dan `/predictions/(summary\|timeseries\|zones)` ke `INTEGRATED_PATH_PATTERNS` |
| `features/violations/types.ts` | 6 field jadi nullable (tabel 5.1) |
| `features/violations/components/violations-kpi-grid.tsx` | guard `null` di 4 KPI |
| `features/violations/components/violations-hourly-chart.tsx` | `peak` boleh `null` |
| `features/dashboard/components/violations-kpi-card.tsx` | guard `change_pct_vs_previous` |
| `features/prediction/types.ts` | `PredictionsSummary` nullable + `PredictionZoneDto` baru |
| `features/prediction/services/prediction-service.ts` | `toPredictionZone()` meratakan `{ count, at }` |
| `features/prediction/components/prediction-kpi-grid.tsx` | KPI puncak aman saat `null` |
| `features/prediction/components/prediction-vs-actual-chart.tsx` | anotasi puncak hanya digambar bila ada |
| `features/prediction/components/occupancy-prediction-card.tsx` | idem, untuk kartu di Dashboard |
| `features/prediction/components/prediction-zone-table.tsx` | status/angka `null` → "—" / "Belum ada prediksi" |
| `mocks/predictions-zones.json` | dibentuk ulang mengikuti DTO backend |

Tidak ada file backend yang diubah, dan `.env.local` (yang menunjuk ke port 8001 selama pengujian) tetap masuk `.gitignore`.

---

## 7. Temuan

Dua catatan pertama perlu keputusan bersama tim backend sebelum merge. Dua sisanya sekadar informasi agar tidak salah dibaca sebagai bug.

### 7.1 Prediksi agregat hilang bila satu zona belum punya riwayat

`predictions.py` memakai `total_profile()`, yang mengembalikan `None` bila **ada satu saja** zona tanpa profil forecast:

```python
for zone in zone_ids:
    profile = forecast.by_zone.get(zone)
    if profile is None:
        return None
```

Akibatnya, karena `Blok Selatan` (zona 4) belum punya riwayat, seluruh agregat ikut mati:

- P1 → `"predicted_peak": null`
- P2 → `"predicted": null` untuk **semua 24 bucket** (garis prediksi dan pita ±8% tidak tergambar)
- P3 → tetap normal, karena dihitung per zona

Di UI hasilnya: kartu "Prediksi Puncak" menampilkan "Belum ada prediksi puncak untuk periode ini", grafik hanya berisi garis aktual, tapi tabel zona tetap menampilkan angka prediksi. Secara teknis konsisten, tapi secara UX membingungkan — pengguna melihat prediksi per zona tapi tidak melihat prediksi total.

Opsi yang bisa dipilih tim backend: (a) abaikan zona tanpa riwayat lalu tandai `forecasted_zones < total_zones` (field ini sudah dikirim), atau (b) biarkan seperti sekarang dan frontend menampilkan keterangan tambahan. **Frontend saat ini aman untuk keduanya.**

### 7.2 Frontend mengabaikan `shift`, memakai jam hardcode

`VIOLATIONS_NIGHT_SHIFT_START` / `VIOLATIONS_NIGHT_SHIFT_END` tidak diisi di `backend/.env`, jadi `violations_night_shift` bernilai `None` dan `series[].shift` **selalu `null`** (diverifikasi: 0 dari 155 bucket terisi pada `period=last_7_days`).

Tapi blok "Shift malam" di grafik **tetap tergambar**, karena frontend tidak membaca field itu sama sekali. Di `frontend/src/features/violations/utils.ts` jamnya dipatok konstanta:

```ts
const NIGHT_SHIFT_START_HOUR = 22;
const NIGHT_SHIFT_END_HOUR = 5;

export const isNightHour = (iso: string) => {
  const hour = hourOf(iso);
  return hour >= NIGHT_SHIFT_START_HOUR || hour <= NIGHT_SHIFT_END_HOUR;
};
```

Tidak ada satu baris pun di `frontend/src/features/violations/` yang membaca `bucket.shift`. Akibatnya muncul **config drift**: kalau tim backend nanti mengisi `VIOLATIONS_NIGHT_SHIFT_START=22:00` dan `VIOLATIONS_NIGHT_SHIFT_END=06:00`, backend akan menandai 22:00–06:00, sementara grafik tetap menggambar 22:00–05:00. Tidak ada yang error — angkanya hanya diam-diam berbeda.

Ini **perilaku lama, bukan dari commit ini** (file `utils.ts` tidak diubah oleh integrasi Pelanggaran/Prediksi). Dua opsi:

- **(a) Backend mengisi `VIOLATIONS_NIGHT_SHIFT_*`**, lalu frontend diubah membaca `bucket.shift` dan membuang konstanta hardcode. Ini yang paling benar, karena jadwal shift jadi satu sumber kebenaran.
- **(b) Backend tidak memakai fitur shift**, lalu konstanta di frontend dihapus dan blok "Shift malam" tidak digambar sama sekali.

Yang **jangan** dibiarkan: keduanya jalan sendiri-sendiri seperti sekarang.

### 7.3 `predicted_utilization_pct` bertipe float

Contoh: `1.6`, bukan `2`. Frontend membulatkan saat menampilkan (`Math.round`), jadi tidak masalah — hanya perlu diketahui kalau ada konsumen lain yang mengharapkan integer.

### 7.4 Donut okupansi 100% di satu zona — artefak data uji

Selama pengujian, donut "Okupansi per Zona" menampilkan `Ramp Masuk 100,0%` dan sisanya `0,0%`. Ini **bukan bug**, melainkan karena 45 baris `people_flow` yang dipakai menguji semuanya saya insert dengan `zone_id = 2` (Ramp Masuk). Dengan data produksi yang tersebar antar zona, komposisinya akan normal.

Hal yang sama berlaku untuk kartu **"Peta Area — Kepadatan"** di Dashboard: angkanya (Area Tengah 92%, Ramp Masuk 87%) masih **mock**, karena `/map` belum ada di backend. Jadi dua kartu yang bersebelahan bisa terlihat tidak sinkron — satu dari API, satu dari mock. Ini akan selesai setelah `/map` tersedia.

---

## 8. Bukti uji end-to-end

Skenario: login lewat form sungguhan di Chrome headless (Chrome DevTools Protocol), lalu buka 7 halaman. Semua request API mengarah ke backend pending di port 8001.

```
request API Pelanggaran/Prediksi (semua 200):
  GET /violations/summary?period=today
  GET /violations/timeseries?period=today&granularity=hour
  GET /violations/timeseries?period=today&include_entries=true&granularity=hour
  GET /violations/breakdown?period=today&group_by=type
  GET /violations/breakdown?period=today&group_by=zone
  GET /violations/breakdown?period=today&group_by=camera
  GET /predictions/summary?period=today
  GET /predictions/timeseries?period=today
  GET /predictions/zones?period=today

console error   : 0
exception       : 0
HTTP >= 400     : 0
teks rusak (NaN / undefined / Invalid Date / [object Object]) : 0
```

Angka di layar dibandingkan langsung dengan respons API:

| Halaman | Teks di layar | Nilai API |
| :--- | :--- | :--- |
| Pelanggaran | Total **12** · "Belum ada pembanding" | `total: 12`, `change_pct_vs_previous: null` |
| Pelanggaran | Zona Terbanyak **Area Tengah** · 7 pelanggaran · 58% | `top_zone: {name: "Area Tengah", count: 7, pct: 58.3}` |
| Pelanggaran | Kamera Terbanyak **CAM-02** · Area Tengah · 4 | `top_camera: {code: "CAM-02", count: 4}` |
| Pelanggaran | **266,7** / 1.000 · 12 dari 45 orang masuk | `rate_per_1000_entries: {value: 266.7, ...}` |
| Pelanggaran | Puncak **07:00 (3)** | `peak: {bucket_start: "...T07:00...", count: 3}` |
| Pelanggaran | Per Zona: Area Tengah 7 · 58% | `group_by=zone` item pertama |
| Pelanggaran | Per Kamera: CAM-02 4 · 33% | `group_by=camera` item pertama |
| Prediksi | Prediksi Puncak **—** · "Belum ada prediksi puncak" | `predicted_peak: null` |
| Prediksi | Tabel: Area Tengah 500 / 0 / **8** / **14:00** / 2% / Aman | `{capacity: 500, predicted_peak: {count: 8, at: "...T14:00..."}}` |
| Prediksi | Tabel: Blok Selatan **—** / **—** / **—** / "Belum ada prediksi" | `predicted_peak: null`, `status: null` |
| Dashboard | Pelanggaran Safe Zone **12** · "Belum ada pembanding" · Zona terlarang 7 · Lewat batas aman 5 | V1 |
| Dashboard | 24 jam terakhir **12** · Puncak **07:00 (3)** · Terbanyak Area Tengah 7, Blok Utara 2, Ramp Masuk 1 | V2 `summary` |
| Dashboard | Prediksi Okupansi "Belum ada prediksi puncak untuk periode ini" | P1 `null` |

Halaman lain diuji ulang sebagai regresi: **Dashboard, Okupansi, Live View, Peta Area, Pengaturan** — semuanya tetap tampil normal, tanpa error baru. Dua `net::ERR_ABORTED` di Live View dan Peta Area berasal dari stream HLS pihak ketiga (permintaan dibatalkan saat pindah halaman), bukan dari API.

---

## 9. Keterbatasan yang masih terlihat

1. **Timestamp header masih mock.** Header semua halaman menampilkan "Senin, 16 Nov 2026 · 16:35 WIB" karena `lib/clock.ts` membekukan waktu selama `USE_MOCK=true`, sementara data Pelanggaran/Prediksi sudah asli (10 Des 2026). Akan selesai sendiri setelah `/app-shell` ada dan `USE_MOCK=false`. Selama pengujian ini sengaja dibiarkan agar halaman yang masih mock tetap konsisten.
2. **Endpoint lain masih mock.** `/map`, `/detections`, `/app-shell`, `/navigation/badges`, `/cameras/{id}/stream` belum ada di backend mana pun, jadi Peta Area, Riwayat Deteksi, badge menu (angka "19"), dan snapshot pelanggaran masih memakai data mock.
3. **Galeri snapshot Pelanggaran kosong.** Endpoint snapshot belum ada; backend hanya menyimpan `description`.
4. **Backend pending harus jalan di port 8001.** Kalau diarahkan ke 8000 (`develop`), keenam endpoint 404 dan halaman akan error — bukan fallback ke mock, karena path-nya sudah masuk `INTEGRATED_PATH_PATTERNS`.
5. **Belum ada tes otomatis.** Verifikasi masih manual + skrip E2E sementara di luar repo. Kalau endpoint ini segera merge, layak ditambah smoke test di CI.

---

## 10. Cara mengulang uji

```powershell
# 1. Backend pending (dari ..\ahm-backend-pending\backend)
$env:PGOPTIONS = "-c search_path=ahm_pending"
.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8001 `
  --reload --no-access-log --log-level warning --ws none

# 2. Frontend (dari frontend/)
#    .env.local: NEXT_PUBLIC_API_URL=http://localhost:8001/api/v1
npm run dev

# 3. Cek tipe & lint
npx tsc --noEmit
npx eslint .
```

`--reload` wajib di Windows: tanpa itu uvicorn memakai `ProactorEventLoop` dan koneksi async `psycopg` gagal (`InterfaceError`). Alasannya dijelaskan di [`laporan-uji-api.md`](./laporan-uji-api.md) bagian 3.5.

### Bersih-bersih setelah selesai

```sql
DROP SCHEMA ahm_pending CASCADE;
```

```powershell
git worktree remove ..\ahm-backend-pending
# kembalikan .env.local frontend ke http://localhost:8000/api/v1
```

---

## 11. Status

- Kode frontend siap di-commit dan di-PR ke `develop`.
- **Jangan merge PR ini sebelum PR backend (`feat/occupancy-forecast` → `develop`) masuk.** Kalau frontend merge lebih dulu, halaman Pelanggaran dan Prediksi akan 404 di `develop`.
- Empat catatan di bagian 7 sebaiknya diputuskan bersama tim backend sebelum keduanya merge. Yang paling mendesak **7.2** (config drift shift malam), karena dampaknya diam-diam: tidak ada error, hanya angka yang berbeda dari yang dipikirkan backend.
