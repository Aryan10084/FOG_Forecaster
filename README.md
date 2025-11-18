# FOG Forecaster - Multi-Unit EMG System

A real-time EMG (Electromyography) and IMU (Inertial Measurement Unit) monitoring system for gait analysis and Freezing of Gait (FOG) detection in Parkinson's disease patients.

## System Overview

- **4 Leg Units**: EMG + IMU sensors for Left/Right Calf and Thigh
- **1 Waist Unit**: IMU sensor for trunk movement
- **Real-time BLE streaming**: 1kHz EMG, 200Hz IMU
- **Web-based GUI**: Live data visualization and device control
- **Vibration feedback**: Haptic cues for gait assistance

## Hardware

- **Microcontroller**: Seeed XIAO nRF52840 Sense
- **IMU**: LSM6DS3 (built-in)
- **Motor Driver**: DRV8833 (for vibration motors)
- **Power**: 3.7V LiPo battery

## Quick Start

### 1. Install Dependencies

```bash
# Windows
install.bat

# Linux/Mac
chmod +x install.sh
./install.sh
```

### 2. Upload Firmware

1. Open `firmware/leg_units/leg_unit.ino` in Arduino IDE
2. Set `DEVICE_ID` (1=Left Calf, 2=Right Calf, 3=Left Thigh, 4=Right Thigh)
3. Upload to each leg unit
4. Upload `firmware/waist_unit/waist_unit_v2.2_stable.ino` to waist unit

### 3. Start Backend

```bash
cd backend
python main.py
```

### 4. Open GUI

Navigate to `http://localhost:8000` in your browser

## Usage

1. **Scan & Connect**: Click "Scan Devices" then "Connect Devices"
2. **Select Unit**: Click on body diagram to view specific unit data
3. **Start Session**: Enter patient info and click "Start Session"
4. **Control Vibration**: Use vibration buttons for haptic feedback
5. **Download Data**: Stop session and download CSV

## Project Structure

```
├── firmware/
│   ├── leg_units/leg_unit.ino          # Leg unit firmware (EMG + IMU)
│   └── waist_unit/waist_unit_v2.2_stable.ino  # Waist unit firmware (IMU only)
├── backend/
│   ├── main.py                         # FastAPI server
│   ├── ble_manager.py                  # BLE connection handler
│   ├── session_manager.py              # Data recording
│   └── websocket_handler.py            # Real-time streaming
├── frontend/
│   ├── index.html                      # Web GUI
│   ├── app.js                          # Frontend logic
│   └── image.png                       # Body diagram
├── docs/
│   └── BLE_Protocol.md                 # BLE protocol specification
└── requirements.txt                    # Python dependencies
```

## BLE Protocol

- **Service UUID**: `12345678-1234-5678-1234-56789abcdef0`
- **Data Format**: Minimal packet (3-byte header + payload)
- **EMG Packets**: 10 samples @ 1kHz (20 bytes)
- **IMU Packets**: 1 sample @ 200Hz (12 bytes)

See `docs/BLE_Protocol.md` for details.

## Data Output

CSV format with columns:
- Timestamp
- Device ID
- EMG samples (10 per packet)
- IMU data (ax, ay, az, gx, gy, gz)

## Troubleshooting

**Device won't connect:**
- Check battery level
- Ensure firmware uploaded correctly
- Verify DEVICE_ID is unique

**No vibration:**
- Check DRV8833 wiring
- Verify SLEEP pin (D10) is HIGH
- Test motor with battery directly

**GUI not loading:**
- Hard refresh browser (Ctrl+Shift+R)
- Check backend is running on port 8000

## License

MIT License

## Contributors

Developed for Parkinson's disease gait analysis research.
