"""
Multi-Unit EMG System - Backend Server
FastAPI + BLE + WebSocket
"""

from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse
import asyncio
import json
from pathlib import Path

from ble_manager import BLEManager
from session_manager import SessionManager
from websocket_handler import WebSocketHandler

# Initialize FastAPI
app = FastAPI(title="Multi-Unit EMG System")

# CORS middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Global managers
ble_manager = BLEManager()
session_manager = SessionManager()
ws_handler = WebSocketHandler()

# Serve frontend
frontend_path = Path(__file__).parent.parent / "frontend"

@app.get("/")
async def root():
    return FileResponse(frontend_path / "index.html")

# Serve individual frontend files
@app.get("/app.js")
async def get_app_js():
    return FileResponse(frontend_path / "app.js")

@app.get("/image.png")
async def get_image():
    return FileResponse(frontend_path / "image.png")

@app.get("/favicon.ico")
async def get_favicon():
    # Return 204 No Content if favicon doesn't exist
    from fastapi.responses import Response
    return Response(status_code=204)

# ===== BLE ENDPOINTS =====

@app.get("/api/scan")
async def scan_devices():
    """Scan for BLE devices"""
    devices = await ble_manager.scan()
    return {"devices": devices}

@app.post("/api/connect")
async def connect_devices():
    """Connect to all 5 units"""
    result = await ble_manager.connect_all()
    return result

@app.post("/api/disconnect")
async def disconnect_devices():
    """Disconnect all units"""
    await ble_manager.disconnect_all()
    return {"status": "disconnected"}

@app.get("/api/status")
async def get_status():
    """Get connection status of all units"""
    return ble_manager.get_status()

# ===== SESSION ENDPOINTS =====

@app.post("/api/session/start")
async def start_session(patient_name: str, patient_age: int, activity: str):
    """Start a new recording session"""
    # Get list of connected device IDs
    connected_devices = list(ble_manager.clients.keys())
    session_id = session_manager.start_session(patient_name, patient_age, activity, connected_devices)
    await ble_manager.start_streaming()
    return {"session_id": session_id, "status": "started", "connected_devices": connected_devices}

@app.post("/api/session/stop")
async def stop_session():
    """Stop current recording session"""
    await ble_manager.stop_streaming()
    csv_path = session_manager.stop_session()
    return {"status": "stopped", "csv_path": str(csv_path)}

@app.get("/api/session/download")
async def download_session():
    """Download current session CSV"""
    csv_path = session_manager.get_current_csv()
    if csv_path and csv_path.exists():
        return FileResponse(csv_path, filename=csv_path.name)
    return {"error": "No session data available"}

# ===== CONTROL ENDPOINTS =====

@app.post("/api/vibration/{unit_id}/{state}")
async def control_vibration(unit_id: int, state: str):
    """Control vibration motors (unit_id: 1 or 2, state: on/off)"""
    if unit_id not in [1, 2]:
        return {"error": "Invalid unit ID (must be 1 or 2)"}
    
    success = await ble_manager.set_vibration(unit_id, state == "on")
    return {"unit_id": unit_id, "state": state, "success": success}

# ===== WEBSOCKET =====

@app.websocket("/ws")
async def websocket_endpoint(websocket: WebSocket):
    """WebSocket for real-time data streaming"""
    await websocket.accept()
    await ws_handler.connect(websocket)
    
    message_count = 0
    try:
        while True:
            # Send data whenever available (not just when recording)
            data = ble_manager.get_latest_data()
            if data and data.get("timestamp", 0) > 0:
                await websocket.send_json(data)
                message_count += 1
                
                # Debug: Print first 3 messages
                if message_count <= 3:
                    print(f"\n=== WebSocket Message {message_count} ===")
                    print(f"Timestamp: {data.get('timestamp', 0)}")
                    for unit in ['left_calf', 'right_calf', 'left_thigh', 'right_thigh', 'waist']:
                        unit_data = data.get(unit, {})
                        emg = unit_data.get('emg', [])
                        imu = unit_data.get('imu', {})
                        if emg or (imu and 'ax' in imu):
                            print(f"  {unit}: EMG={len(emg)} samples, IMU={'yes' if 'ax' in imu else 'no'}")
                            
            await asyncio.sleep(0.05)  # 20Hz update rate
            
    except WebSocketDisconnect:
        await ws_handler.disconnect(websocket)
        print(f"WebSocket disconnected after {message_count} messages")

# ===== STARTUP/SHUTDOWN =====

@app.on_event("startup")
async def startup_event():
    """Initialize on startup"""
    print("=== Multi-Unit EMG System Backend ===")
    print("Starting server...")
    
    # Start BLE manager
    asyncio.create_task(ble_manager.start())
    
    # Start data writer task
    asyncio.create_task(data_writer_task())
    
    # Create data directory
    Path("data/sessions").mkdir(parents=True, exist_ok=True)

async def data_writer_task():
    """Background task to write data to CSV"""
    print("Data writer task started")
    write_count = 0
    last_timestamp = 0
    while True:
        if session_manager.is_active():
            data = ble_manager.get_latest_data()
            # Only write if we have new data (timestamp changed)
            if data and data.get("timestamp", 0) > last_timestamp:
                session_manager.write_data(data)
                last_timestamp = data.get("timestamp", 0)
                write_count += 1
                if write_count % 100 == 0:  # Print every 100 writes (~5 seconds)
                    print(f"Written {write_count} data rows to CSV")
        await asyncio.sleep(0.05)  # 20Hz write rate

@app.on_event("shutdown")
async def shutdown_event():
    """Cleanup on shutdown"""
    await ble_manager.disconnect_all()
    print("Server stopped")

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)
