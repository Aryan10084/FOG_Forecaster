# BLE Protocol Specification

## Overview

All 5 units communicate with the laptop server using Bluetooth Low Energy (BLE) in a star topology:
- **Laptop**: BLE Central (connects to all units)
- **Units 1-5**: BLE Peripherals (advertise and accept connections)

## Service & Characteristics

### GATT Service
**UUID**: `12345678-1234-5678-1234-56789abcdef0`

### Characteristics

| Characteristic | UUID | Properties | Purpose |
|----------------|------|------------|---------|
| IDENTIFY | `12345678-1234-5678-1234-56789abcdef1` | Read | Device identification |
| CONTROL | `12345678-1234-5678-1234-56789abcdef2` | Write | Control commands |
| TIME_SYNC | `12345678-1234-5678-1234-56789abcdef3` | Write | Time synchronization |
| DATA_NOTIFY | `12345678-1234-5678-1234-56789abcdef4` | Notify | Data streaming |

## Device Naming

Units advertise with the following names:

| Device ID | Name | Hardware |
|-----------|------|----------|
| 1 | LEG-UNIT-1 | Seeed XIAO nRF52840 Sense (Left Calf) |
| 2 | LEG-UNIT-2 | Seeed XIAO nRF52840 Sense (Right Calf) |
| 3 | LEG-UNIT-3 | Seeed XIAO nRF52840 Sense (Left Thigh) |
| 4 | LEG-UNIT-4 | Seeed XIAO nRF52840 Sense (Right Thigh) |
| 5 | WAIST-IMU | ESP32 + MPU6050 (Waist) |

## IDENTIFY Characteristic

**Direction**: Central reads from Peripheral

**Format**: ASCII string
```
<device_id>,<device_type>,<firmware_version>
```

**Examples**:
```
1,LEG,1.0.0
5,WAIST,1.0.0
```

## CONTROL Characteristic

**Direction**: Central writes to Peripheral

**Format**: Binary command byte(s)

| Command | Byte Value | Description | Applicable Units |
|---------|------------|-------------|------------------|
| Start Streaming | 0x01 | Begin EMG/IMU data transmission | All |
| Stop Streaming | 0x02 | Stop data transmission | All |
| Vibration ON | 0x03 | Enable vibration motor | 1, 2 (calf units) |
| Vibration OFF | 0x04 | Disable vibration motor | 1, 2 (calf units) |

## TIME_SYNC Characteristic

**Direction**: Central writes to Peripheral

**Format**: 8 bytes (uint64_t, little-endian)

**Purpose**: Synchronize peripheral's timestamp with central's system time

**Value**: Unix timestamp in milliseconds

**Example**:
```
Timestamp: 1700000000000 ms
Bytes: [0x00, 0xE8, 0x76, 0x48, 0x17, 0x01, 0x00, 0x00]
```

**Sync Strategy**:
- Initial sync on connection
- Periodic sync every 5 seconds during streaming
- Peripheral maintains offset and updates timestamps

## DATA_NOTIFY Characteristic

**Direction**: Peripheral notifies Central

**Format**: Binary packet with header + payload

### Packet Structure

#### Header (12 bytes)
```
Byte 0:     Device ID (1-5)
Byte 1:     Packet Type (0x01 = EMG, 0x02 = IMU)
Byte 2:     Sample Count (N)
Byte 3:     Flags (reserved)
Bytes 4-11: Timestamp (uint64_t, little-endian, milliseconds)
```

#### EMG Payload (Packet Type 0x01)
```
N samples × 2 bytes each
Each sample: int16_t (little-endian)
Range: 0-1023 (10-bit ADC) or scaled
```

**Example** (3 samples):
```
Header: [0x01, 0x01, 0x03, 0x00, <timestamp 8 bytes>]
Payload: [0x2A, 0x01, 0x2B, 0x01, 0x2C, 0x01]
         (298, 299, 300 in decimal)
Total: 12 + 6 = 18 bytes
```

#### IMU Payload (Packet Type 0x02)
```
N samples × 12 bytes each
Each sample: 6× int16_t (little-endian)
  ax, ay, az: Accelerometer X, Y, Z
  gx, gy, gz: Gyroscope X, Y, Z
```

**Example** (1 sample):
```
Header: [0x01, 0x02, 0x01, 0x00, <timestamp 8 bytes>]
Payload: [ax_low, ax_high, ay_low, ay_high, az_low, az_high,
          gx_low, gx_high, gy_low, gy_high, gz_low, gz_high]
Total: 12 + 12 = 24 bytes
```

### Packet Types by Unit

| Unit ID | EMG Packets | IMU Packets |
|---------|-------------|-------------|
| 1 (Left Calf) | ✓ | ✓ |
| 2 (Right Calf) | ✓ | ✓ |
| 3 (Left Thigh) | ✓ | ✓ |
| 4 (Right Thigh) | ✓ | ✓ |
| 5 (Waist) | ✗ | ✓ |

## Sampling Rates

| Data Type | Rate | Buffer Size | Notification Frequency |
|-----------|------|-------------|------------------------|
| EMG | 1000 Hz | 20 samples | ~50 Hz (every 20ms) |
| IMU | 200 Hz | 5 samples | ~40 Hz (every 25ms) |

## Connection Flow

```
1. Peripheral powers on
   ↓
2. Peripheral starts advertising
   ↓
3. Central scans and discovers peripheral
   ↓
4. Central connects to peripheral
   ↓
5. Central reads IDENTIFY characteristic
   ↓
6. Central subscribes to DATA_NOTIFY
   ↓
7. Central writes TIME_SYNC
   ↓
8. Central writes CONTROL (0x01 - Start Streaming)
   ↓
9. Peripheral sends DATA_NOTIFY packets
   ↓
10. [Recording session]
   ↓
11. Central writes CONTROL (0x02 - Stop Streaming)
   ↓
12. Central disconnects (optional)
```

## Error Handling

### Connection Loss
- Peripheral continues advertising if disconnected
- Central attempts reconnection
- Data buffering not implemented (real-time only)

### Packet Loss
- No retransmission mechanism
- Timestamps allow detection of gaps
- Monitor notification rate for issues

### Time Drift
- Periodic TIME_SYNC every 5 seconds
- Peripheral tracks offset from last sync
- Acceptable drift: <10ms per sync interval

## BLE Parameters

### Connection Interval
- Min: 7.5ms
- Max: 15ms
- Preferred: 10ms (for high throughput)

### MTU (Maximum Transmission Unit)
- Default: 23 bytes (20 bytes payload)
- Negotiated: Up to 247 bytes
- Packet size designed for default MTU

### Advertising Interval
- 100ms (fast advertising for quick discovery)

## Throughput Calculation

### Per Unit
- EMG: 1000 samples/s × 2 bytes = 2000 bytes/s
- IMU: 200 samples/s × 12 bytes = 2400 bytes/s
- Total per leg unit: ~4400 bytes/s
- Waist unit: ~2400 bytes/s

### Total System
- 4 leg units: 4 × 4400 = 17,600 bytes/s
- 1 waist unit: 2400 bytes/s
- **Total: ~20,000 bytes/s (160 kbps)**

### BLE Capacity
- BLE 4.0: ~1 Mbps theoretical
- Practical: ~200-300 kbps
- **System usage: ~50-80% of practical capacity**

## Security

- No encryption implemented (local use)
- No authentication required
- Consider adding pairing for production use

## Future Enhancements

1. **Adaptive Sampling**: Reduce rate if BLE congested
2. **Data Compression**: Reduce packet size
3. **Buffering**: Store data if connection lost
4. **Battery Status**: Add to FLAGS byte
5. **Signal Quality**: Add to FLAGS byte
