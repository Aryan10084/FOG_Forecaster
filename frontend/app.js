// Multi-Unit EMG System - Frontend Application

// ===== STATE =====
let ws = null;
let isRecording = false;
let selectedUnit = null;
let connectedUnits = new Set();
let charts = {
    emg: null,
    imu: null
};

const unitNames = {
    1: "Left Calf",
    2: "Right Calf",
    3: "Left Thigh",
    4: "Right Thigh",
    5: "Waist IMU"
};

// ===== INITIALIZATION =====
document.addEventListener('DOMContentLoaded', () => {
    initCharts();
    initEventListeners();
    connectWebSocket();
    updateStatus();
});

// ===== WEBSOCKET =====
function connectWebSocket() {
    const protocol = window.location.protocol === 'https:' ? 'wss:' : 'ws:';
    const wsUrl = `${protocol}//${window.location.host}/ws`;
    
    ws = new WebSocket(wsUrl);
    
    ws.onopen = () => {
        console.log('WebSocket connected');
    };
    
    ws.onmessage = (event) => {
        const data = JSON.parse(event.data);
        // Debug: log first few messages
        if (!ws.messageCount) ws.messageCount = 0;
        ws.messageCount++;
        if (ws.messageCount <= 3) {
            console.log('WebSocket message received:', data);
        }
        updateCharts(data);
    };
    
    ws.onerror = (error) => {
        console.error('WebSocket error:', error);
    };
    
    ws.onclose = () => {
        console.log('WebSocket disconnected, reconnecting...');
        setTimeout(connectWebSocket, 3000);
    };
}

// ===== UNIT SELECTION =====
function selectUnit(unitId) {
    selectedUnit = unitId;
    
    // Update SVG indicators
    document.querySelectorAll('.unit-indicator').forEach(el => {
        el.classList.remove('selected');
    });
    document.getElementById(`unit-${unitId}`).classList.add('selected');
    
    // Update device list
    document.querySelectorAll('[id^="device-status-"]').forEach(el => {
        el.classList.remove('bg-gray-600');
        el.classList.add('bg-gray-700');
    });
    document.getElementById(`device-status-${unitId}`).classList.remove('bg-gray-700');
    document.getElementById(`device-status-${unitId}`).classList.add('bg-gray-600');
    
    // Show graphs
    document.getElementById('no-selection').classList.add('hidden');
    document.getElementById('unit-graphs').classList.remove('hidden');
    
    // Update title
    document.getElementById('graph-title').textContent = `${unitNames[unitId]} - Live Data`;
    
    // Show/hide EMG chart based on unit
    const emgContainer = document.getElementById('emg-chart-container');
    if (unitId === 5) {
        emgContainer.classList.add('hidden');
    } else {
        emgContainer.classList.remove('hidden');
    }
    
    // Reset charts
    resetCharts();
}

// Make selectUnit available globally
window.selectUnit = selectUnit;

// ===== CHART INITIALIZATION =====
function initCharts() {
    // EMG Chart - Shows muscle activity over time
    const emgConfig = {
        type: 'line',
        data: {
            labels: [],  // Will be filled with time points
            datasets: [{
                label: 'EMG Signal',
                data: [],
                borderColor: 'rgb(59, 130, 246)',  // Blue
                backgroundColor: 'rgba(59, 130, 246, 0.1)',
                borderWidth: 2,
                pointRadius: 0,
                tension: 0.2,
                fill: true
            }]
        },
        options: {
            responsive: true,
            maintainAspectRatio: false,
            animation: false,
            scales: {
                x: { 
                    display: true,
                    title: {
                        display: true,
                        text: 'Time',
                        color: '#9ca3af'
                    },
                    ticks: { color: '#6b7280' },
                    grid: { color: '#374151' }
                },
                y: { 
                    title: {
                        display: true,
                        text: 'Amplitude',
                        color: '#9ca3af'
                    },
                    ticks: { color: '#6b7280' },
                    grid: { color: '#374151' }
                }
            },
            plugins: {
                legend: { 
                    display: true,
                    position: 'top',
                    labels: { color: '#9ca3af' }
                }
            }
        }
    };
    
    // IMU Chart - Shows 3-axis accelerometer data over time
    const imuConfig = {
        type: 'line',
        data: {
            labels: [],  // Will be filled with time points
            datasets: [
                { 
                    label: 'X-axis', 
                    data: [], 
                    borderColor: 'rgb(239, 68, 68)',  // Red
                    backgroundColor: 'rgba(239, 68, 68, 0.1)',
                    borderWidth: 2, 
                    pointRadius: 0,
                    tension: 0.2,
                    fill: false
                },
                { 
                    label: 'Y-axis', 
                    data: [], 
                    borderColor: 'rgb(34, 197, 94)',  // Green
                    backgroundColor: 'rgba(34, 197, 94, 0.1)',
                    borderWidth: 2, 
                    pointRadius: 0,
                    tension: 0.2,
                    fill: false
                },
                { 
                    label: 'Z-axis', 
                    data: [], 
                    borderColor: 'rgb(59, 130, 246)',  // Blue
                    backgroundColor: 'rgba(59, 130, 246, 0.1)',
                    borderWidth: 2, 
                    pointRadius: 0,
                    tension: 0.2,
                    fill: false
                }
            ]
        },
        options: {
            responsive: true,
            maintainAspectRatio: false,
            animation: false,
            scales: {
                x: { 
                    display: true,
                    title: {
                        display: true,
                        text: 'Time',
                        color: '#9ca3af'
                    },
                    ticks: { color: '#6b7280' },
                    grid: { color: '#374151' }
                },
                y: { 
                    title: {
                        display: true,
                        text: 'Acceleration (mg)',
                        color: '#9ca3af'
                    },
                    ticks: { color: '#6b7280' },
                    grid: { color: '#374151' }
                }
            },
            plugins: {
                legend: { 
                    display: true, 
                    position: 'top',
                    labels: { color: '#9ca3af' }
                }
            }
        }
    };
    
    charts.emg = new Chart(
        document.getElementById('chart-selected-emg'),
        emgConfig
    );
    
    charts.imu = new Chart(
        document.getElementById('chart-selected-imu'),
        imuConfig
    );
}

function resetCharts() {
    // Reset EMG chart
    charts.emg.data.labels = [];
    charts.emg.data.datasets[0].data = [];
    charts.emg.update('none');
    
    // Reset IMU chart
    charts.imu.data.labels = [];
    charts.imu.data.datasets.forEach(dataset => {
        dataset.data = [];
    });
    charts.imu.update('none');
    
    // Reset time counter
    chartTimeCounter = 0;
}

// Time counter for x-axis labels
let chartTimeCounter = 0;

// ===== UPDATE CHARTS =====
function updateCharts(data) {
    if (!selectedUnit) return;
    
    const unitMap = {
        1: 'left_calf',
        2: 'right_calf',
        3: 'left_thigh',
        4: 'right_thigh',
        5: 'waist'
    };
    
    const unitKey = unitMap[selectedUnit];
    const unitData = data[unitKey];
    
    if (!unitData) {
        console.log('No data for unit:', unitKey);
        return;
    }
    
    // Debug: log received data occasionally
    if (Math.random() < 0.05) {  // 5% of the time
        console.log('Data received:', unitKey, unitData);
    }
    
    // Increment time counter (represents time in 0.05s increments)
    chartTimeCounter += 0.05;
    const timeLabel = chartTimeCounter.toFixed(2) + 's';
    
    // Update EMG chart (if not waist unit)
    if (selectedUnit !== 5 && unitData.emg && unitData.emg.length > 0) {
        const avg = unitData.emg.reduce((a, b) => a + b, 0) / unitData.emg.length;
        
        // Add new data point
        charts.emg.data.labels.push(timeLabel);
        charts.emg.data.datasets[0].data.push(avg);
        
        // Keep only last 100 points (5 seconds at 20Hz)
        if (charts.emg.data.labels.length > 100) {
            charts.emg.data.labels.shift();
            charts.emg.data.datasets[0].data.shift();
        }
        
        charts.emg.update('none');
    }
    
    // Update IMU chart - check if IMU data has actual values
    if (unitData.imu && typeof unitData.imu.ax !== 'undefined') {
        const { ax, ay, az } = unitData.imu;
        
        // Add new data point
        charts.imu.data.labels.push(timeLabel);
        charts.imu.data.datasets[0].data.push(ax);
        charts.imu.data.datasets[1].data.push(ay);
        charts.imu.data.datasets[2].data.push(az);
        
        // Keep only last 100 points (5 seconds at 20Hz)
        if (charts.imu.data.labels.length > 100) {
            charts.imu.data.labels.shift();
            charts.imu.data.datasets.forEach(dataset => {
                dataset.data.shift();
            });
        }
        
        charts.imu.update('none');
    }
}

// ===== EVENT LISTENERS =====
function initEventListeners() {
    document.getElementById('btn-scan').addEventListener('click', scanDevices);
    document.getElementById('btn-connect').addEventListener('click', connectDevices);
    document.getElementById('btn-disconnect').addEventListener('click', disconnectDevices);
    
    document.getElementById('btn-start-session').addEventListener('click', startSession);
    document.getElementById('btn-stop-session').addEventListener('click', stopSession);
    document.getElementById('btn-download').addEventListener('click', downloadCSV);
    
    document.getElementById('btn-vib-left-on').addEventListener('click', () => setVibration(1, 'on'));
    document.getElementById('btn-vib-left-off').addEventListener('click', () => setVibration(1, 'off'));
    document.getElementById('btn-vib-right-on').addEventListener('click', () => setVibration(2, 'on'));
    document.getElementById('btn-vib-right-off').addEventListener('click', () => setVibration(2, 'off'));
}

// ===== API CALLS =====
async function scanDevices() {
    try {
        const response = await fetch('/api/scan');
        const data = await response.json();
        const deviceList = data.devices.map(d => d.name).join('\n');
        alert(`Found ${data.devices.length} device(s):\n${deviceList || 'None'}`);
    } catch (error) {
        console.error('Scan error:', error);
        alert('Failed to scan devices');
    }
}

async function connectDevices() {
    try {
        const response = await fetch('/api/connect', { method: 'POST' });
        const data = await response.json();
        
        const message = `Connected: ${data.connected.length}\n${data.connected.join('\n')}\n\nFailed: ${data.failed.length}\n${data.failed.join('\n')}`;
        alert(message);
        
        updateStatus();
    } catch (error) {
        console.error('Connect error:', error);
        alert('Failed to connect devices');
    }
}

async function disconnectDevices() {
    try {
        await fetch('/api/disconnect', { method: 'POST' });
        connectedUnits.clear();
        alert('All devices disconnected');
        updateStatus();
    } catch (error) {
        console.error('Disconnect error:', error);
    }
}

async function updateStatus() {
    try {
        const response = await fetch('/api/status');
        const status = await response.json();
        
        console.log('Status response:', status);
        
        const deviceMap = {
            'Left Calf': 1,
            'Right Calf': 2,
            'Left Thigh': 3,
            'Right Thigh': 4,
            'Waist IMU': 5
        };
        
        connectedUnits.clear();
        let connectedCount = 0;
        
        Object.entries(status).forEach(([name, info]) => {
            const id = deviceMap[name];
            console.log(`Raw info for ${name}:`, info, typeof info.connected, info.connected);
            const isConnected = Boolean(info.connected);
            console.log(`Device: ${name} -> ID: ${id}, Connected: ${isConnected}`);
            
            if (isConnected) {
                connectedUnits.add(id);
                connectedCount++;
            }
            
            // Update SVG indicator
            const svgUnit = document.getElementById(`unit-${id}`);
            if (svgUnit) {
                svgUnit.classList.remove('online', 'offline');
                svgUnit.classList.add(isConnected ? 'online' : 'offline');
            }
            
            // Update device list
            const deviceStatus = document.getElementById(`device-status-${id}`);
            if (deviceStatus) {
                const statusDot = deviceStatus.querySelector('.status-dot');
                if (statusDot) {
                    statusDot.className = `status-dot ${isConnected ? 'text-green-500' : 'text-red-500'}`;
                }
            }
        });
        
        console.log('Connected units:', Array.from(connectedUnits));
        
        // Update connection info
        const connectionInfo = document.getElementById('connection-info');
        if (connectedCount === 0) {
            connectionInfo.textContent = 'No devices connected';
            connectionInfo.className = 'mt-3 text-xs text-red-400';
        } else {
            connectionInfo.textContent = `${connectedCount} device(s) connected`;
            connectionInfo.className = 'mt-3 text-xs text-green-400';
        }
        
    } catch (error) {
        console.error('Status error:', error);
    }
}

async function startSession() {
    const name = document.getElementById('patient-name').value;
    const age = parseInt(document.getElementById('patient-age').value);
    const activity = document.getElementById('activity-type').value;
    
    if (!name || !age) {
        alert('Please enter patient name and age');
        return;
    }
    
    if (!activity) {
        alert('Please select an activity');
        return;
    }
    
    if (connectedUnits.size === 0) {
        alert('No devices connected. Please connect at least one device first.');
        return;
    }
    
    try {
        const response = await fetch(`/api/session/start?patient_name=${encodeURIComponent(name)}&patient_age=${age}&activity=${encodeURIComponent(activity)}`, {
            method: 'POST'
        });
        const data = await response.json();
        
        isRecording = true;
        document.getElementById('btn-start-session').disabled = true;
        document.getElementById('btn-stop-session').disabled = false;
        document.getElementById('btn-download').disabled = true;
        document.getElementById('session-status').textContent = `Recording: ${activity}`;
        document.getElementById('session-status').className = 'text-xs text-green-400';
    } catch (error) {
        console.error('Start session error:', error);
        alert('Failed to start session');
    }
}

async function stopSession() {
    try {
        const response = await fetch('/api/session/stop', { method: 'POST' });
        const data = await response.json();
        
        isRecording = false;
        document.getElementById('btn-start-session').disabled = false;
        document.getElementById('btn-stop-session').disabled = true;
        document.getElementById('btn-download').disabled = false;
        document.getElementById('session-status').textContent = 'Session stopped. Ready to download.';
        document.getElementById('session-status').className = 'text-xs text-yellow-400';
    } catch (error) {
        console.error('Stop session error:', error);
        alert('Failed to stop session');
    }
}

async function downloadCSV() {
    window.location.href = '/api/session/download';
}

async function setVibration(unitId, state) {
    console.log(`setVibration called: unitId=${unitId}, state=${state}`);
    console.log(`connectedUnits:`, Array.from(connectedUnits));
    console.log(`Has unit ${unitId}?`, connectedUnits.has(unitId));
    
    if (!connectedUnits.has(unitId)) {
        alert(`Unit ${unitId} (${unitNames[unitId]}) is not connected`);
        return;
    }
    
    try {
        const response = await fetch(`/api/vibration/${unitId}/${state}`, { method: 'POST' });
        const data = await response.json();
        console.log(`Vibration ${state} for unit ${unitId}:`, data);
    } catch (error) {
        console.error('Vibration control error:', error);
        alert('Failed to control vibration');
    }
}

// Update status periodically
setInterval(updateStatus, 3000);
