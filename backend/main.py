"""Lab-3: backend FastAPI (HTTP/REST + WebSocket full-duplex)."""
import time
from collections import deque
from pathlib import Path
from typing import Literal

from fastapi import FastAPI, HTTPException, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field, ValidationError

FLOOD_LIMIT_CM = 150.0

app = FastAPI(title="Lab-3 IoT HTTP/REST & WebSocket", version="1.0.0")

# Penyimpanan di memori (hilang saat server restart)
telemetry_history: deque = deque(maxlen=500)
device_sockets: dict[str, WebSocket] = {}
dashboard_sockets: set[WebSocket] = set()
device_state: dict[str, str] = {}


class TelemetryPayload(BaseModel):
    node_id: str = Field(..., min_length=3, max_length=40)
    seq: int = Field(..., ge=0)
    temp_c: float = Field(..., ge=-40.0, le=85.0)
    hum_pct: float = Field(..., ge=0.0, le=100.0)
    water_level_cm: float = Field(..., ge=0.0, le=500.0)
    pump_state: Literal["ON", "OFF"] = "OFF"


class PumpCommand(BaseModel):
    pump_state: Literal["ON", "OFF"]


async def broadcast_dashboards(message: dict) -> None:
    for ws in list(dashboard_sockets):
        try:
            await ws.send_json(message)
        except Exception:
            dashboard_sockets.discard(ws)


async def push_command_to_device(node_id: str, pump_state: str, source: str = "DASHBOARD") -> bool:
    """Simpan status yang diinginkan, lalu dorong ke perangkat jika WebSocket-nya aktif."""
    device_state[node_id] = pump_state
    command = {"type": "ACTUATOR_CMD", "node_id": node_id, "pump_state": pump_state,
               "source": source, "sent_at": time.time()}
    delivered = False
    ws = device_sockets.get(node_id)
    if ws is not None:
        try:
            await ws.send_json(command)
            delivered = True
        except Exception:
            device_sockets.pop(node_id, None)
    print(f"[WS-PUSH] {node_id} pompa={pump_state} sumber={source} terkirim={delivered}")
    await broadcast_dashboards({"type": "COMMAND", "data": {**command, "delivered": delivered}})
    return delivered


async def process_telemetry(payload: TelemetryPayload, transport: str) -> dict:
    record = payload.model_dump()
    record["transport"] = transport
    record["alert"] = payload.water_level_cm >= FLOOD_LIMIT_CM
    record["received_at"] = time.time()
    telemetry_history.append(record)
    await broadcast_dashboards({"type": "TELEMETRY", "data": record})
    # C6(b): auto-mitigasi banjir. Tidak mengirim ulang jika pompa sudah ON.
    if record["alert"] and not (payload.pump_state == "ON" and device_state.get(payload.node_id) == "ON"):
        await push_command_to_device(payload.node_id, "ON", source="AUTO_FLOOD_GUARD")
    return record


@app.get("/")
async def dashboard():
    return FileResponse(Path(__file__).with_name("dashboard.html"))


@app.post("/api/v1/telemetry", status_code=201)
async def ingest_telemetry_http(payload: TelemetryPayload):
    await process_telemetry(payload, "HTTP_POST")
    return {"status": "accepted", "desired_pump_state": device_state.get(payload.node_id, "OFF")}


@app.get("/api/v1/telemetry/latest")
async def latest_telemetry(limit: int = 10):
    limit = max(1, min(limit, 100))
    return {"count": len(telemetry_history), "data": list(telemetry_history)[-limit:]}


# C6(a): statistik tinggi muka air dari 50 rekaman terakhir
@app.get("/api/v1/stats")
async def water_stats():
    levels = [r["water_level_cm"] for r in list(telemetry_history)[-50:]]
    if not levels:
        return {"samples": 0, "avg_cm": None, "min_cm": None, "max_cm": None}
    return {"samples": len(levels), "avg_cm": round(sum(levels) / len(levels), 2),
            "min_cm": min(levels), "max_cm": max(levels)}


@app.post("/api/v1/devices/{node_id}/pump")
async def pump_via_rest(node_id: str, command: PumpCommand):
    if not await push_command_to_device(node_id, command.pump_state, source="REST"):
        raise HTTPException(503, "Perangkat tidak terhubung WebSocket; status disimpan")
    return {"status": "pushed"}


@app.websocket("/ws/device/{node_id}")
async def websocket_device(websocket: WebSocket, node_id: str):
    await websocket.accept()
    device_sockets[node_id] = websocket
    print(f"[WS] perangkat {node_id} terhubung")
    try:
        while True:
            try:
                msg = await websocket.receive_json()
                if isinstance(msg, dict) and msg.get("type") == "ACK":
                    print(f"[ACK] dari {node_id}")
                    await broadcast_dashboards({"type": "ACK", "data": msg})
                    continue
                payload = TelemetryPayload.model_validate(msg)
                if payload.node_id != node_id:
                    raise ValueError("node_id tidak sama dengan alamat WebSocket")
                await process_telemetry(payload, "WEBSOCKET")
            except (ValidationError, ValueError) as err:
                await websocket.send_json({"type": "ERROR", "detail": str(err)})
    except WebSocketDisconnect:
        pass
    finally:
        if device_sockets.get(node_id) is websocket:
            device_sockets.pop(node_id)
        print(f"[WS] perangkat {node_id} terputus")


@app.websocket("/ws/dashboard")
async def websocket_dashboard(websocket: WebSocket):
    await websocket.accept()
    dashboard_sockets.add(websocket)
    try:
        while True:
            try:
                msg = await websocket.receive_json()
                if msg.get("type") != "PUMP_CMD" or msg.get("pump_state") not in ("ON", "OFF"):
                    continue
                await push_command_to_device(str(msg.get("node_id", "")), msg["pump_state"])
            except (ValueError, AttributeError):
                continue
    except WebSocketDisconnect:
        pass
    finally:
        dashboard_sockets.discard(websocket)
