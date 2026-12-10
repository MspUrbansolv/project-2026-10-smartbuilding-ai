# Deploy ke VPS (Docker + Docker Compose)

Panduan deploy service AI Smart Building ke VPS agar bisa diakses backend yang sudah ada.

## 1. Arsitektur

```text
Internet ──► Apache :80 (existing)
                 │
BE NestJS (container dkst-be-api-1, 127.0.0.1:4000)
   │  network dkst-be_default → http://smartbuilding-ai:8000
   │
   └──► [container smartbuilding-ai] ◄── 127.0.0.1:8000 (akses dari host/PM2/debug)
```

- **1 container** (`smartbuilding-ai`): FastAPI + uvicorn di port `8000`.
- **Tanpa database** — Phase 1 membaca `data/mock_sensor_readings.csv` yang ikut di-copy ke image.
- **Port di-bind ke `127.0.0.1` saja** — tidak ada port publik baru. Akses publik tetap lewat
  backend/Apache yang sudah ada.
- **Dua jalur akses**: backend container via DNS Docker (`http://smartbuilding-ai:8000`),
  proses di host (BE lama PM2, curl debug) via `http://127.0.0.1:8000`.
- Nama service sengaja `smartbuilding-ai` (bukan `api`) karena alias `api` di network
  `dkst-be_default` sudah dipakai backend NestJS.

Kondisi VPS saat dokumen ini ditulis (`10.0.107.19`, user `building-x`):

| Item | Nilai |
| :--- | :--- |
| Path repo AI | `~/ai/project-2026-10-smartbuilding-ai` |
| Backend NestJS | container `dkst-be-api-1`, network `dkst-be_default` (`172.19.0.0/16`) |
| Port 8000 | kosong, siap dipakai |
| Docker / Compose | 29.8.0 / v5.5.1 (akses via `sudo docker`) |

## 2. File Docker

| File | Fungsi |
| :--- | :--- |
| `Dockerfile` | Image `python:3.11-slim`, install dari `pyproject.toml`, copy `backend/`, `model/`, `data/`, jalan sebagai user non-root |
| `docker-compose.yml` | 1 service + join network eksternal `dkst-be_default` + healthcheck ke `/api/v1/health` |
| `.dockerignore` | Mengecualikan `.venv/`, `.git/`, `.env`, `tests/`, `.harness/`, dll. dari image |
| `.env.example` | Template variabel (salin ke `.env`, jangan commit) |

## 3. Test lokal (sebelum deploy)

```bash
# 1. Network eksternal wajib ada walau hanya dummy saat test lokal
docker network create dkst-be_default

# 2. Siapkan env lokal (tanpa GEMINI_API_KEY pun /forecast tetap jalan)
cp .env.example .env

# 3. Build & jalankan
docker compose up -d --build

# 4. Verifikasi
curl http://127.0.0.1:8000/api/v1/health
curl -X POST http://127.0.0.1:8000/api/v1/forecast \
  -H "Content-Type: application/json" -d '{"horizon_minutes": 60}'
docker compose ps

# 5. Bersihkan setelah test
docker compose down
```

## 4. Deploy di VPS

```bash
# 1. Masuk VPS lalu update kode
ssh building-x@10.0.107.19
cd ~/ai/project-2026-10-smartbuilding-ai
git pull

# 2. Buat .env (sekali saja, lalu isi GEMINI_API_KEY yang asli)
cp .env.example .env
nano .env

# 3. Build & jalankan (user belum masuk grup docker, jadi pakai sudo)
sudo docker compose up -d --build
```

Verifikasi berlapis:

```bash
# a. Health dari host
curl http://127.0.0.1:8000/api/v1/health
# → {"status":"ok"}

# b. KUNCI: buktikan backend NestJS bisa mencapai AI via nama DNS Docker
sudo docker exec dkst-be-api-1 wget -qO- http://smartbuilding-ai:8000/api/v1/health
# → {"status":"ok"}

# c. Forecast end-to-end (tidak butuh GEMINI_API_KEY)
curl -X POST http://127.0.0.1:8000/api/v1/forecast \
  -H "Content-Type: application/json" -d '{"horizon_minutes": 60}'

# d. Status & log
sudo docker compose ps
sudo docker compose logs --tail=50 smartbuilding-ai
```

## 5. Operasional

```bash
cd ~/ai/project-2026-10-smartbuilding-ai

sudo docker compose logs -f smartbuilding-ai   # lihat log
sudo docker compose restart smartbuilding-ai   # restart
sudo docker compose down                       # stop total

# Update kode:
git pull && sudo docker compose up -d --build
```

Opsional (agar tak perlu `sudo` tiap deploy, perlu logout-login ulang setelahnya):

```bash
sudo usermod -aG docker building-x
```

## 6. Integrasi backend

Saat integrasi dikerjakan di repo backend (`project-2026-10-smartbuilding-be`), cukup tambah env:

```bash
AI_BASE_URL=http://smartbuilding-ai:8000
```

Lalu panggil `POST ${AI_BASE_URL}/api/v1/forecast`, `/api/v1/insights`, atau
`/api/v1/lamp-power` dari kode NestJS.

## 7. Troubleshooting

| Gejala | Penyebab & solusi |
| :--- | :--- |
| `network dkst-be_default not found` | Backend compose belum jalan / nama project berubah. Jalankan backend dulu (`docker compose up -d` di repo BE), atau sesuaikan blok `networks` di `docker-compose.yml`. |
| `503 LLM_INSIGHT_UNAVAILABLE` di `/insights` | `GEMINI_API_KEY` kosong/salah di `.env`. Isi lalu `docker compose up -d` ulang. `/forecast` tidak butuh key ini. |
| `422 INSUFFICIENT_OR_DISCONNECTED_DATA` | By design (validasi kontinuitas data), bukan error deploy. Cek `MOCK_SCENARIO` di `.env`. |
| `permission denied ... docker.sock` | User belum masuk grup `docker`. Pakai `sudo docker ...` atau jalankan `usermod` di seksi 5. |
| Healthcheck `unhealthy` | Cek log: `sudo docker compose logs smartbuilding-ai`. Start period 20s — tunggu dulu setelah build. |
