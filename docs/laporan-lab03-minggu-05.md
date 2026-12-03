# Laporan Praktikum Lab-3: HTTP/REST, WebSocket, dan Wireshark

Nama / NPM / Kelompok: ____

## Tabel 3.1 Pengukuran Wireshark (isi dari hasil tangkapan sendiri)
| Metrik | HTTP POST | WebSocket Frame | Sumber bukti |
|---|---|---|---|
| Payload JSON (B) | | | Detail JSON / Text item |
| Total frame (B) | | | Kolom Length |
| Overhead protokol aplikasi (B) | | | Header HTTP vs header WS |
| Bit Masked (Client→Srv) | Tidak berlaku | | Seksi WebSocket |

## Tabel 3.2 Kode status dan latensi
| Skenario | Status / latensi | Respons server / log klien |
|---|---|---|
| POST data valid | `201 Created` (latensi: belum dicatat di log) | `INFO: 127.0.0.1:49413 - "POST /api/v1/telemetry HTTP/1.1" 201 Created` (data telemetri diterima dan disimpan) |
| POST temp_c = -99 | `422 Unprocessable Content` (latensi: belum dicatat di log) | `INFO: 127.0.0.1:49416 - "POST /api/v1/telemetry HTTP/1.1" 422 Unprocessable Content` (gagal validasi skema/batas `temp_c`) |
| Nyalakan Pompa via WS push | *(belum dijalankan / isi saat eksperimen WS)* | *(isi log server / status push WS saat pengujian)* |

## C1. Kode status (RFC 9110)
| Kode | Arti | Aksi firmware ESP32 |
|---|---|---|
| 101 Switching Protocols | Server setuju berpindah protokol (di sini ke WebSocket) | Lanjut memakai frame WS, panggil `webSocket.loop()` terus |
| 201 Created | Permintaan berhasil dan sumber daya dibuat | Anggap terkirim, naikkan seq |
| 422 Unprocessable Content (disebut "Unprocessable Entity" di FastAPI/modul) | Sintaks benar, isi tidak bisa diproses | Jangan kirim ulang payload yang sama; catat log, periksa sensor/rentang |
| 503 Service Unavailable | Server sementara tidak bisa melayani | Coba lagi dengan jeda bertambah (backoff), patuhi `Retry-After` bila ada, simpan data sementara |

Firmware contoh ini baru mencetak kode status; backoff dan penyimpanan sementara adalah rekomendasi.

## C2. Handshake 101 dan masking
[Tempel tangkapan layar HTTP/1.1 101 Switching Protocols]

Klien mengirim `Sec-WebSocket-Key` (16 byte acak, base64). Server menggabungkannya dengan GUID tetap
`258EAFA5-E914-47DA-95CA-C5AB0DC85B11`, menghitung SHA-1, lalu meng-encode hasilnya dengan base64 menjadi
`Sec-WebSocket-Accept`. Ini membuktikan server memahami WebSocket; ini bukan autentikasi.

RFC 6455 mewajibkan frame klien ke server di-mask (Mask=True) dengan kunci acak 4 byte yang di-XOR ke payload,
agar skrip jahat tidak bisa menyusun byte yang disalahartikan proxy perantara sebagai permintaan HTTP
(cache poisoning). Frame server ke klien tidak di-mask (Mask=False). Masking bukan enkripsi.

## C3. Efisiensi muatan
- η = Payload / Total Frame
- η HTTP = ____ / ____ = ____
- η WS = ____ / ____ = ____
- Penghematan = (Total HTTP − Total WS) / Total HTTP × 100% = ____ %

Bandingkan payload yang ukurannya setara. Header WS dari klien untuk payload 126–65535 byte adalah 8 byte
(2 dasar + 2 panjang tambahan + 4 kunci mask); untuk payload ≤125 byte adalah 6 byte. Hitungan ini per paket,
belum termasuk ACK TCP, respons HTTP, dan handshake.

## C4. Alur kendali pompa
1. Tombol di browser memanggil `pump()` dan mengirim `PUMP_CMD` lewat `/ws/dashboard`.
2. `websocket_dashboard()` menerima dengan `receive_json()`.
3. `push_command_to_device()` menyimpan `device_state` dan mengirim `ACTUATOR_CMD` lewat socket `/ws/device/{node_id}`
   (`send_json()`), lalu `broadcast_dashboards()` mengabarkan status pengiriman.
4. ESP32 `onWebSocketEvent()` memanggil `applyPumpState()` dan mengirim ACK.
5. `websocket_device()` menerima ACK dan meneruskannya lewat `broadcast_dashboards()`.

Polling tiap 5 detik menambah tunggu 0–5 detik (rata-rata sekitar 2,5 detik) ditambah waktu jaringan, dan tetap
mengirim request walau tidak ada perintah. Push dikirim saat kejadian pada koneksi yang sudah terbuka, sehingga
tundaannya hanya pemrosesan dan jaringan.

## C5. Apakah WebSocket selalu lebih baik?
Tidak. WebSocket cocok untuk data sering dan dua arah, tetapi harus menjaga koneksi, heartbeat, dan reconnect,
serta lebih boros sumber daya untuk perangkat yang jarang mengirim. Contoh pada PjBL AquaMini:
1. **Mengambil jadwal pakan:** jarang berubah, cukup `GET` HTTPS, hasilnya disimpan di NVS.
2. **Riwayat suhu/kekeruhan atau pengelolaan jadwal:** pola permintaan-respons; REST mendukung kode status,
   caching, autentikasi JWT, dan dokumentasi OpenAPI.

## C6. Pengembangan backend
Kode ada di `backend/main.py`: fungsi `water_stats()` (`GET /api/v1/stats`) dan blok auto-mitigasi di
`process_telemetry()`, berlaku untuk jalur HTTP maupun WebSocket. Selama air ≥ 150 cm, perintah OFF manual
akan ditimpa kembali menjadi ON pada telemetri berikutnya.

[Tempel tangkapan layar /api/v1/stats dan log AUTO_FLOOD_GUARD]
