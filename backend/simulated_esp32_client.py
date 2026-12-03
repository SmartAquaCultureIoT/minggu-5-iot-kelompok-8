"""Simulator ESP32: seq ganjil lewat HTTP POST, seq genap lewat WebSocket."""
import asyncio
import json
import random
import time

import httpx
import websockets

HOST = "127.0.0.1:8000"
NODE_ID = "esp32-bengkulu-01"
INTERVAL_S = 3
state = {"pump": "OFF", "water": 120.0}


def set_pump(value: str) -> None:
    if value != state["pump"]:
        state["pump"] = value
        print(f"[POMPA] {value}")


async def listen(ws):
    async for raw in ws:
        msg = json.loads(raw)
        if msg.get("type") == "ACTUATOR_CMD":
            latency = (time.time() - msg["sent_at"]) * 1000
            set_pump(msg["pump_state"])
            print(f"[WS-PUSH] pompa={msg['pump_state']} sumber={msg['source']} latensi={latency:.2f} ms")
            await ws.send(json.dumps({"type": "ACK", "node_id": NODE_ID}, separators=(",", ":")))
        else:
            print("[WS]", msg)


async def send(ws, client):
    seq = 0
    while True:
        seq += 1
        # air naik saat pompa mati, turun saat pompa menyala
        delta = -6 if state["pump"] == "ON" else 4
        state["water"] = min(500.0, max(0.0, state["water"] + delta + random.uniform(-1, 1)))
        data = {"node_id": NODE_ID, "seq": seq, "temp_c": round(random.uniform(26, 31), 1),
                "hum_pct": round(random.uniform(65, 90), 1),
                "water_level_cm": round(state["water"], 1), "pump_state": state["pump"]}
        body = json.dumps(data, separators=(",", ":"))
        if seq % 2:
            start = time.perf_counter()
            r = await client.post(f"http://{HOST}/api/v1/telemetry", content=body,
                                  headers={"Content-Type": "application/json"})
            ms = (time.perf_counter() - start) * 1000
            print(f"[HTTP POST #{seq}] kode={r.status_code} payload={len(body)} B latensi={ms:.2f} ms")
        else:
            await ws.send(body)
            print(f"[WS SEND #{seq}] payload={len(body)} B air={data['water_level_cm']} cm")
        await asyncio.sleep(INTERVAL_S)


async def main():
    # compression=None agar JSON terbaca dan ukuran frame bisa dibandingkan
    async with websockets.connect(f"ws://{HOST}/ws/device/{NODE_ID}", compression=None) as ws:
        async with httpx.AsyncClient(timeout=3.0, trust_env=False) as client:
            await asyncio.gather(listen(ws), send(ws, client))


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        print("\nSimulator dihentikan")
