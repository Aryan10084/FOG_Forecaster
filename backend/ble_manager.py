"""
BLE Manager - Handles connection and data streaming from all 5 units
"""

import asyncio
from bleak import BleakScanner, BleakClient
from typing import Dict, List, Optional
import struct
import time

# BLE UUIDs
SERVICE_UUID = "12345678-1234-5678-1234-56789abcdef0"
IDENTIFY_UUID = "12345678-1234-5678-1234-56789abcdef1"
CONTROL_UUID = "12345678-1234-5678-1234-56789abcdef2"
TIME_SYNC_UUID = "12345678-1234-5678-1234-56789abcdef3"
DATA_NOTIFY_UUID = "12345678-1234-5678-1234-56789abcdef4"

# Device names (Anatomical names for medical professionals)
DEVICE_NAMES = {
    1: "Left Calf",
    2: "Right Calf",
    3: "Left Thigh",
    4: "Right Thigh",
    5: "Waist IMU"
}

# BLE advertised names (short to avoid truncation)
BLE_ADVERTISED_NAMES = {
    1: "LEG1",
    2: "LEG2",
    3: "LEG3",
    4: "LEG4",
    5: "WAIST"
}

class BLEManager:
    def __init__(self):
        self.clients: Dict[int, BleakClient] = {}
        self.devices: Dict[int, dict] = {}
        self.streaming = False
        self.data_buffer = {}
        self.latest_data = {
            "timestamp": 0,
            "left_calf": {"emg": [], "imu": {}},
            "right_calf": {"emg": [], "imu": {}},
            "left_thigh": {"emg": [], "imu": {}},
            "right_thigh": {"emg": [], "imu": {}},
            "waist": {"imu": {}}
        }
        
    async def start(self):
        """Start BLE manager"""
        print("BLE Manager started")
        
    async def scan(self, timeout: float = 5.0) -> List[dict]:
        """Scan for BLE devices"""
        print(f"Scanning for devices ({timeout}s)...")
        devices = await BleakScanner.discover(timeout=timeout)
        
        print(f"Total devices found: {len(devices)}")
        
        found_devices = []
        for device in devices:
            # Debug: print all devices
            if device.name:
                print(f"  Checking: {device.name}")
            
            # Check if device name contains "LEG-UNIT" or "LEG-U" (truncated) or "WAIST"
            if device.name and ("LEG-UNIT" in device.name or "LEG-U" in device.name or "WAIST" in device.name):
                found_devices.append({
                    "name": device.name,
                    "address": device.address,
                    "rssi": device.rssi
                })
                print(f"  ✓ MATCHED: {device.name} ({device.address})")
        
        print(f"Matched devices: {len(found_devices)}")
        return found_devices
    
    async def connect_all(self) -> dict:
        """Connect to all available units (supports partial connections)"""
        print("Connecting to available units...")
        devices = await self.scan(timeout=10.0)
        
        connected = []
        failed = []
        
        if not devices:
            return {
                "connected": connected,
                "failed": ["No devices found during scan"],
                "total": 0
            }
        
        # Connect all available devices (match by BLE advertised names)
        leg_devices = [d for d in devices if d["name"].startswith("LEG")]
        waist_devices = [d for d in devices if d["name"] == BLE_ADVERTISED_NAMES[5]]
        
        # Try to connect each LEG device
        for leg_device in leg_devices:
            matching = [leg_device]
            device_name = "Unknown Device"  # Initialize before try block
            device_id = None
            try:
                print(f"  Attempting connection to device at {matching[0]['address']}...")
                client = BleakClient(matching[0]["address"], timeout=15.0)
                await client.connect()
                print(f"  ✓ BLE connected: {device_name}")
                
                # Request larger MTU for big packets
                try:
                    mtu = await client.get_mtu_size()
                    print(f"  Current MTU: {mtu} bytes")
                    if mtu < 200:
                        print(f"  WARNING: MTU too small for large packets (need 247)")
                except:
                    print(f"  MTU info not available")
                
                # Check if connected
                if not client.is_connected:
                    raise Exception("Connection established but client reports not connected")
                
                # List all services and characteristics (debug)
                print(f"  Discovering services...")
                services = client.services
                
                if not services:
                    raise Exception("No services found - device may not be advertising properly")
                
                for service in services:
                    print(f"    Service: {service.uuid}")
                    for char in service.characteristics:
                        print(f"      Char: {char.uuid} - {char.properties}")
                
                # Check if our service exists
                our_service = None
                for service in services:
                    if SERVICE_UUID.lower() in str(service.uuid).lower():
                        our_service = service
                        break
                
                if not our_service:
                    raise Exception(f"Service {SERVICE_UUID} not found - firmware may not be running")
                
                # Read the identify characteristic to get the actual device ID
                print(f"  Reading device identity...")
                try:
                    identity_data = await client.read_gatt_char(IDENTIFY_UUID)
                    print(f"  Raw identity data: {identity_data}")
                    # Decode only up to the first null byte or non-ASCII character
                    identity_str = identity_data.split(b'\x00')[0].decode('utf-8', errors='ignore').strip()
                    print(f"  Identity string: '{identity_str}'")
                    
                    # Parse: "1,LEG,2.2.0" or similar
                    parts = identity_str.split(',')
                    print(f"  Parsed parts: {parts}")
                    if len(parts) >= 1 and parts[0].isdigit():
                        device_id = int(parts[0])
                        device_name = DEVICE_NAMES.get(device_id, f"Unknown-{device_id}")
                        print(f"  ✓ Identified as: {device_name} (ID {device_id})")
                    else:
                        raise Exception(f"Invalid identity format: parts={parts}")
                except Exception as e:
                    print(f"  ✗ Failed to read identity: {e}")
                    import traceback
                    traceback.print_exc()
                    print(f"  Using default assignment")
                    # Fallback: assign to first available slot
                    device_id = None
                    for unit_id in [1, 2, 3, 4]:
                        if unit_id not in self.clients:
                            device_id = unit_id
                            device_name = DEVICE_NAMES[unit_id]
                            break
                    if device_id is None:
                        raise Exception("All leg unit slots full")
                
                # Check if this device ID is already connected
                if device_id in self.clients:
                    raise Exception(f"Device ID {device_id} already connected")
                
                # Subscribe to notifications
                print(f"  Subscribing to notifications: {DATA_NOTIFY_UUID}")
                
                def notification_handler(sender, data):
                    self._handle_notification(device_id, data)
                
                await client.start_notify(DATA_NOTIFY_UUID, notification_handler)
                print(f"  ✓ Subscribed to notifications")
                
                self.clients[device_id] = client
                self.devices[device_id] = matching[0]
                connected.append(device_name)
                
                # Sync time
                await self._sync_time(device_id)
                
                # Don't auto-start streaming - wait for user to start recording
                print(f"✓ Setup complete: {device_name} (ready)")
                
            except Exception as e:
                error_msg = str(e)
                if not error_msg:
                    error_msg = "Connection timeout or unknown error"
                failed.append(f"{device_name}: {error_msg}")
                print(f"✗ Failed to connect to {device_name}: {error_msg}")
                
                # Try to disconnect if partially connected
                try:
                    if 'client' in locals() and client.is_connected:
                        await client.disconnect()
                except:
                    pass
        
        # Try to connect waist unit if found
        if waist_devices and 5 not in self.clients:
            device_id = 5
            device_name = DEVICE_NAMES[5]
            matching = waist_devices
            
            try:
                print(f"  Attempting connection to {device_name} at {matching[0]['address']}...")
                client = BleakClient(matching[0]["address"], timeout=15.0)
                await client.connect()
                print(f"  ✓ BLE connected: {device_name}")
                
                # Subscribe to notifications (same process as leg units)
                def notification_handler(sender, data):
                    self._handle_notification(device_id, data)
                
                await client.start_notify(DATA_NOTIFY_UUID, notification_handler)
                
                self.clients[device_id] = client
                self.devices[device_id] = matching[0]
                connected.append(device_name)
                
                await self._sync_time(device_id)
                # Don't auto-start streaming - wait for user to start recording
                print(f"✓ Setup complete: {device_name} (ready)")
                
            except Exception as e:
                error_msg = str(e) or "Connection timeout"
                failed.append(f"{device_name}: {error_msg}")
                print(f"✗ Failed to connect to {device_name}: {error_msg}")
        
        if len(connected) > 0:
            print(f"\n✓ Successfully connected to {len(connected)} unit(s)")
        else:
            print("\n✗ No units connected")
        
        return {
            "connected": connected,
            "failed": failed,
            "total": len(connected)
        }
    
    async def disconnect_all(self):
        """Disconnect all units"""
        for device_id, client in self.clients.items():
            try:
                if client.is_connected:
                    await client.disconnect()
                    print(f"Disconnected: {DEVICE_NAMES[device_id]}")
            except Exception as e:
                print(f"Error disconnecting {device_id}: {e}")
        
        self.clients.clear()
        self.devices.clear()
    
    def get_status(self) -> dict:
        """Get connection status"""
        print(f"DEBUG: self.clients keys = {list(self.clients.keys())}")
        status = {}
        for device_id, device_name in DEVICE_NAMES.items():
            is_connected = device_id in self.clients and self.clients[device_id].is_connected
            status[device_name] = {
                "connected": is_connected,
                "device_id": device_id
            }
            print(f"Status check: {device_name} (ID {device_id}) = {'Connected' if is_connected else 'Disconnected'}")
        return status
    
    async def start_streaming(self):
        """Start data streaming from all units (called when session starts)"""
        self.streaming = True
        # Send start command to all connected devices
        for device_id, client in self.clients.items():
            try:
                await client.write_gatt_char(CONTROL_UUID, bytes([0x01]))
                print(f"Started streaming: {DEVICE_NAMES.get(device_id, f'Device {device_id}')}")
            except Exception as e:
                print(f"Error starting streaming for device {device_id}: {e}")
        print("Session recording started - data will be saved to CSV")
    
    async def stop_streaming(self):
        """Stop data streaming (called when session stops)"""
        self.streaming = False
        # Send stop command to all connected devices
        for device_id, client in self.clients.items():
            try:
                await client.write_gatt_char(CONTROL_UUID, bytes([0x02]))
                print(f"Stopped streaming: {DEVICE_NAMES.get(device_id, f'Device {device_id}')}")
            except Exception as e:
                print(f"Error stopping streaming for device {device_id}: {e}")
        print("Session recording stopped - CSV file finalized")
    
    async def set_vibration(self, unit_id: int, enabled: bool) -> bool:
        """Control vibration motor (calf units only)"""
        print(f"set_vibration called: unit_id={unit_id}, enabled={enabled}")
        
        if unit_id not in [1, 2]:
            print(f"  ERROR: Invalid unit_id {unit_id} (must be 1 or 2)")
            return False
        
        if unit_id not in self.clients:
            print(f"  ERROR: Unit {unit_id} not in clients dict. Available: {list(self.clients.keys())}")
            return False
        
        try:
            cmd = bytes([0x03 if enabled else 0x04])
            print(f"  Sending command {cmd.hex()} to CONTROL_UUID {CONTROL_UUID}")
            await self.clients[unit_id].write_gatt_char(CONTROL_UUID, cmd)
            print(f"  ✓ Vibration {'ON' if enabled else 'OFF'}: Unit {unit_id} ({DEVICE_NAMES[unit_id]})")
            return True
        except Exception as e:
            print(f"  ✗ Error setting vibration: {e}")
            import traceback
            traceback.print_exc()
            return False
    
    async def _sync_time(self, device_id: int):
        """Sync time with device"""
        try:
            timestamp = int(time.time() * 1000)  # milliseconds
            time_bytes = struct.pack('<Q', timestamp)
            await self.clients[device_id].write_gatt_char(TIME_SYNC_UUID, time_bytes)
            print(f"Time synced: {DEVICE_NAMES[device_id]}")
        except Exception as e:
            print(f"Error syncing time {device_id}: {e}")
    
    def _handle_notification(self, connection_id: int, data: bytearray):
        """Handle incoming data notifications
        
        Args:
            connection_id: The device_id used for BLE connection (may not match firmware ID)
            data: The notification data packet
        """
        # MINIMAL packet format:
        # [0] = device_id | (type << 4)
        # [1-2] = sequence number (16-bit)
        # [3+] = payload
        
        if len(data) < 3:
            print(f"Packet too short: {len(data)} bytes")
            return
        
        # Parse minimal header
        dev_id = data[0] & 0x0F  # Lower 4 bits
        packet_type = (data[0] >> 4) & 0x0F  # Upper 4 bits
        seq_num = struct.unpack('<H', data[1:3])[0]  # 16-bit sequence
        
        # Payload starts at byte 3
        payload = data[3:]
        timestamp = int(time.time() * 1000)  # Use system time
        
        print(f"Received packet: conn={connection_id}, dev={dev_id}, type={packet_type}, len={len(data)}, seq={seq_num}")
        
        if packet_type == 0x01:  # EMG
            # Format: 10 EMG samples (20 bytes)
            emg_samples = []
            for i in range(10):
                if i * 2 + 2 <= len(payload):
                    value = struct.unpack('<h', payload[i*2:(i+1)*2])[0]
                    emg_samples.append(value)
            
            if emg_samples:
                self._update_latest_emg(dev_id, emg_samples, timestamp)
            else:
                print(f"  WARNING: EMG payload too short: {len(payload)} bytes")
            
        elif packet_type == 0x02:  # IMU
            # Minimal format: 1 IMU sample (12 bytes: ax,ay,az,gx,gy,gz)
            if len(payload) >= 12:
                ax, ay, az, gx, gy, gz = struct.unpack('<hhhhhh', payload[0:12])
                imu_sample = {
                    "ax": ax, "ay": ay, "az": az,
                    "gx": gx, "gy": gy, "gz": gz
                }
                self._update_latest_imu(dev_id, [imu_sample], timestamp)
                if seq_num % 50 == 0:  # Print every 50th packet
                    print(f"  IMU: ax={ax}, ay={ay}, az={az}")
            else:
                print(f"  WARNING: IMU payload too short: {len(payload)} bytes")
    
    def _update_latest_emg(self, device_id: int, samples: List[int], timestamp: int):
        """Update latest EMG data"""
        unit_map = {
            1: "left_calf",
            2: "right_calf",
            3: "left_thigh",
            4: "right_thigh"
        }
        
        if device_id in unit_map:
            unit_key = unit_map[device_id]
            # Update EMG in-place (don't replace the whole dict!)
            self.latest_data[unit_key]["emg"] = samples
            self.latest_data["timestamp"] = timestamp
    
    def _update_latest_imu(self, device_id: int, samples: List[dict], timestamp: int):
        """Update latest IMU data"""
        unit_map = {
            1: "left_calf",
            2: "right_calf",
            3: "left_thigh",
            4: "right_thigh",
            5: "waist"
        }
        
        if device_id in unit_map and samples:
            unit_key = unit_map[device_id]
            # Update IMU in-place (don't replace the whole dict!)
            self.latest_data[unit_key]["imu"] = samples[-1]  # Latest sample
            self.latest_data["timestamp"] = timestamp
    
    def is_streaming(self) -> bool:
        """Check if streaming"""
        return self.streaming
    
    def get_latest_data(self) -> dict:
        """Get latest data for WebSocket"""
        return self.latest_data.copy()
