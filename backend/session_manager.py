"""
Session Manager - Handles patient sessions and data storage
"""

import json
import csv
from pathlib import Path
from datetime import datetime
from typing import Optional
import threading

class SessionManager:
    def __init__(self):
        self.current_session = None
        self.last_session_csv = None  # Track last completed session for download
        self.data_dir = Path("data/sessions")
        self.data_dir.mkdir(parents=True, exist_ok=True)
        self.csv_writer = None
        self.csv_file = None
        self.lock = threading.Lock()
        
    def start_session(self, patient_name: str, patient_age: int, activity: str, connected_devices: list) -> str:
        """Start a new recording session"""
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        session_id = f"{patient_name}_{activity}_{timestamp}"
        
        session_dir = self.data_dir / session_id
        session_dir.mkdir(exist_ok=True)
        
        self.current_session = {
            "session_id": session_id,
            "patient_name": patient_name,
            "patient_age": patient_age,
            "activity": activity,
            "connected_devices": connected_devices,
            "start_time": datetime.now().isoformat(),
            "session_dir": session_dir
        }
        
        # Save metadata
        metadata_path = session_dir / "metadata.json"
        with open(metadata_path, 'w') as f:
            json.dump(self.current_session, f, indent=2, default=str)
        
        # Initialize CSV
        csv_path = session_dir / f"{session_id}.csv"
        self.csv_file = open(csv_path, 'w', newline='')
        self.csv_writer = csv.writer(self.csv_file)
        
        # Write CSV header - only for connected devices
        header = ["timestamp", "patient_name", "patient_age", "activity"]
        device_names = {1: "left_calf", 2: "right_calf", 3: "left_thigh", 4: "right_thigh", 5: "waist"}
        
        for device_id in connected_devices:
            device_name = device_names.get(device_id, f"device_{device_id}")
            if device_id in [1, 2, 3, 4]:  # Leg units have EMG
                header.extend([
                    f"{device_name}_emg",
                    f"{device_name}_ax", f"{device_name}_ay", f"{device_name}_az",
                    f"{device_name}_gx", f"{device_name}_gy", f"{device_name}_gz"
                ])
            else:  # Waist unit - IMU only
                header.extend([
                    f"{device_name}_ax", f"{device_name}_ay", f"{device_name}_az",
                    f"{device_name}_gx", f"{device_name}_gy", f"{device_name}_gz"
                ])
        
        self.csv_writer.writerow(header)
        
        print(f"Session started: {session_id}")
        return session_id
    
    def stop_session(self) -> Optional[Path]:
        """Stop current session and finalize CSV"""
        if not self.current_session:
            return None
        
        # Close CSV file
        if self.csv_file:
            self.csv_file.close()
            self.csv_file = None
            self.csv_writer = None
        
        # Update metadata
        self.current_session["end_time"] = datetime.now().isoformat()
        metadata_path = self.current_session["session_dir"] / "metadata.json"
        with open(metadata_path, 'w') as f:
            json.dump(self.current_session, f, indent=2, default=str)
        
        csv_path = self.current_session["session_dir"] / f"{self.current_session['session_id']}.csv"
        self.last_session_csv = csv_path  # Save for download
        print(f"Session stopped: {self.current_session['session_id']}")
        print(f"CSV saved: {csv_path}")
        
        self.current_session = None
        return csv_path
    
    def write_data(self, data: dict):
        """Write data row to CSV - only for connected devices"""
        if not self.csv_writer or not self.current_session:
            return
        
        with self.lock:
            try:
                timestamp = data.get("timestamp", 0)
                patient_name = self.current_session.get("patient_name", "")
                patient_age = self.current_session.get("patient_age", "")
                activity = self.current_session.get("activity", "")
                connected_devices = self.current_session.get("connected_devices", [])
                
                device_names = {1: "left_calf", 2: "right_calf", 3: "left_thigh", 4: "right_thigh", 5: "waist"}
                
                # Helper to get EMG average
                def get_emg_avg(unit_data):
                    emg = unit_data.get("emg", [])
                    return sum(emg) / len(emg) if emg else ""
                
                # Helper to get IMU values
                def get_imu(unit_data):
                    imu = unit_data.get("imu", {})
                    if not imu or "ax" not in imu:
                        return ["", "", "", "", "", ""]
                    return [
                        imu.get("ax", ""), imu.get("ay", ""), imu.get("az", ""),
                        imu.get("gx", ""), imu.get("gy", ""), imu.get("gz", "")
                    ]
                
                # Build row - only include connected devices
                row = [timestamp, patient_name, patient_age, activity]
                
                for device_id in connected_devices:
                    device_key = device_names.get(device_id, f"device_{device_id}")
                    unit_data = data.get(device_key, {})
                    
                    if device_id in [1, 2, 3, 4]:  # Leg units have EMG
                        row.append(get_emg_avg(unit_data))
                        row.extend(get_imu(unit_data))
                    else:  # Waist unit - IMU only
                        row.extend(get_imu(unit_data))
                
                self.csv_writer.writerow(row)
                self.csv_file.flush()
                
            except Exception as e:
                print(f"Error writing data: {e}")
    
    def get_current_csv(self) -> Optional[Path]:
        """Get current or last session CSV path for download"""
        if self.current_session:
            return self.current_session["session_dir"] / f"{self.current_session['session_id']}.csv"
        # Return last completed session if available
        return self.last_session_csv
    
    def is_active(self) -> bool:
        """Check if session is active"""
        return self.current_session is not None
