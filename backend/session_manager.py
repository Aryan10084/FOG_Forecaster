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
        
    def start_session(self, patient_name: str, patient_age: int) -> str:
        """Start a new recording session"""
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        session_id = f"{patient_name}_{timestamp}"
        
        session_dir = self.data_dir / session_id
        session_dir.mkdir(exist_ok=True)
        
        self.current_session = {
            "session_id": session_id,
            "patient_name": patient_name,
            "patient_age": patient_age,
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
        
        # Write CSV header
        header = [
            "timestamp",
            "left_calf_emg", "left_calf_ax", "left_calf_ay", "left_calf_az",
            "left_calf_gx", "left_calf_gy", "left_calf_gz",
            "right_calf_emg", "right_calf_ax", "right_calf_ay", "right_calf_az",
            "right_calf_gx", "right_calf_gy", "right_calf_gz",
            "left_thigh_emg", "left_thigh_ax", "left_thigh_ay", "left_thigh_az",
            "left_thigh_gx", "left_thigh_gy", "left_thigh_gz",
            "right_thigh_emg", "right_thigh_ax", "right_thigh_ay", "right_thigh_az",
            "right_thigh_gx", "right_thigh_gy", "right_thigh_gz",
            "waist_ax", "waist_ay", "waist_az", "waist_gx", "waist_gy", "waist_gz"
        ]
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
        """Write data row to CSV"""
        if not self.csv_writer or not self.current_session:
            return
        
        with self.lock:
            try:
                # Extract data with defaults
                timestamp = data.get("timestamp", 0)
                
                left_calf = data.get("left_calf", {})
                right_calf = data.get("right_calf", {})
                left_thigh = data.get("left_thigh", {})
                right_thigh = data.get("right_thigh", {})
                waist = data.get("waist", {})
                
                # Helper to get EMG average
                def get_emg_avg(unit_data):
                    emg = unit_data.get("emg", [])
                    return sum(emg) / len(emg) if emg else 0
                
                # Helper to get IMU values
                def get_imu(unit_data):
                    imu = unit_data.get("imu", {})
                    return [
                        imu.get("ax", 0), imu.get("ay", 0), imu.get("az", 0),
                        imu.get("gx", 0), imu.get("gy", 0), imu.get("gz", 0)
                    ]
                
                row = [
                    timestamp,
                    get_emg_avg(left_calf), *get_imu(left_calf),
                    get_emg_avg(right_calf), *get_imu(right_calf),
                    get_emg_avg(left_thigh), *get_imu(left_thigh),
                    get_emg_avg(right_thigh), *get_imu(right_thigh),
                    *get_imu(waist)
                ]
                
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
