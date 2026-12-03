# Lab-3: HTTP/REST, WebSocket, dan Wireshark

## 1. Siapkan (Python 3.10+)
    cd lab_minggu_05_http_websocket/backend
    python -m venv .venv
    .venv\Scripts\activate          (Windows)
    source .venv/bin/activate       (Linux/macOS)
    pip install -r requirements.txt

## 2. Jalankan server (terminal 1)
    uvicorn main:app --host 0.0.0.0 --port 8000 --reload --ws-per-message-deflate false
Opsi terakhir mematikan kompresi agar payload WebSocket dari browser terbaca di Wireshark.
Dashboard: http://127.0.0.1:8000/  |  Swagger: http://127.0.0.1:8000/docs
Alternatif Docker (dari folder induk): `docker compose up --build`

## 3. Eksperimen 1: validasi REST (Swagger UI)
POST /api/v1/telemetry > Try it out, kirim:

    {"node_id":"esp32-bengkulu-01","seq":1,"temp_c":28.5,"hum_pct":75,"water_level_cm":100,"pump_state":"OFF"}

Harus 201. Ganti `temp_c` menjadi -99, harus 422. Lalu coba GET /api/v1/telemetry/latest. Isi Tabel 3.2.

## 4. Eksperimen 2: Wireshark dan push WebSocket
1. Buka Wireshark, pilih antarmuka Loopback (Windows: Npcap Loopback; macOS: lo0; Linux: lo). Mulai capture.
2. Filter: `tcp.port == 8000 && (http || websocket)`
3. Buka dashboard, lalu di terminal 2 (venv aktif): `python simulated_esp32_client.py`
   Mulai capture SEBELUM simulator agar paket 101 tertangkap.
4. Biarkan 30 detik, klik Nyalakan Pompa dan Matikan. Terminal menampilkan [WS-PUSH] beserta latensi.
5. Isi Tabel 3.1: klik paket POST dan paket WebSocket Text (client ke server); catat Length, ukuran payload,
   panjang header HTTP, dan bit Mask. Screenshot paket 101.

## 5. Uji C6
Air simulator mulai 120 cm dan naik sekitar 4 cm per kiriman, jadi melewati 150 cm dalam kira-kira 25 detik.
Perhatikan log `sumber=AUTO_FLOOD_GUARD`, lalu buka http://127.0.0.1:8000/api/v1/stats

## 6. Eksperimen 3: ESP32 di Wokwi (VS Code)
1. Pasang ekstensi PlatformIO dan Wokwi for VS Code (aktifkan lisensi Wokwi).
2. Hentikan simulator Python (memakai NODE_ID yang sama). Server tetap jalan.
3. Buka folder `esp32_wokwi`, jalankan PlatformIO: Build.
4. F1 > "Wokwi: Start Simulator". Pastikan Private IoT Gateway aktif agar `host.wokwi.internal` mengarah ke laptop
   (cek ketentuan paket Wokwi Anda).
5. Tekan tombol biru: LED merah harus langsung berubah. Putar potensiometer di atas 30% untuk memicu auto guard.
Perangkat fisik: ganti WIFI_SSID, WIFI_PASS, SERVER_HOST (IP laptop), izinkan port 8000 di firewall.
Sensor DHT22 data di GPIO4 (pilihan kode ini; sesuaikan bila starter kit dosen memakai pin lain).

## 7. Laporan dan Git
Lengkapi `docs/laporan-lab03-minggu-05.md`, lalu:

    git checkout -b lab-03
    git add .
    git commit -m "Lab-3: REST, WebSocket, stats, auto flood guard"
    git push -u origin lab-03

## Masalah umum
- Port 8000 terpakai: hentikan proses lama.
- Dashboard tidak menerima data: pastikan Node ID sama.
- Paket tidak muncul: antarmuka harus Loopback.
