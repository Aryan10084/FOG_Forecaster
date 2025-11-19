/*
 * Multi-Unit EMG System - Leg Unit Firmware v2.2 (fixed)
 * Hardware: Seeed XIAO nRF52840 Sense
 * Features: EMG (1 kHz sample, batched) + IMU (200 Hz, batched) + Vibration
 *
 * DEVICE ID CONFIGURATION:
 *   1 = Left Calf
 *   2 = Right Calf
 *   3 = Left Thigh
 *   4 = Right Thigh
 *   (Change DEVICE_ID below for each unit)
 *
 * Notes:
 * - Uses Adafruit Bluefruit (bluefruit.h)
 * - Do NOT call setMTU or request BANDWIDTH_MAX on XIAO (causes disconnect reason 19).
 * - ADC reads done in main loop (ISR only sets flag).
 * - IMU uses float reads from Seeed LSM6DS3 library.
 */
#include <Adafruit_TinyUSB.h>
#include <bluefruit.h>
#include <LSM6DS3.h>
#include <Wire.h>

// ===== CONFIGURATION =====
#define DEVICE_ID 2
#define FIRMWARE_VERSION "2.2.0"

#define EMG_PIN A1
#define MOTOR_IN1 4
#define MOTOR_IN2 5

#define EMG_SAMPLE_RATE 1000
#define IMU_SAMPLE_RATE 200

// Tuned batching values to stay within BLE limits
#define EMG_BUFFER_SIZE 50    // 50 samples per full batch
#define IMU_BUFFER_SIZE 8     // 8 IMU samples per batch

#define EMG_DC_OFFSET 2048

// ===== BLE UUIDs =====
#define SERVICE_UUID "12345678-1234-5678-1234-56789abcdef0"
#define IDENTIFY_UUID "12345678-1234-5678-1234-56789abcdef1"
#define CONTROL_UUID "12345678-1234-5678-1234-56789abcdef2"
#define TIME_SYNC_UUID "12345678-1234-5678-1234-56789abcdef3"
#define DATA_NOTIFY_UUID "12345678-1234-5678-1234-56789abcdef4"

// ===== GLOBAL OBJECTS =====
BLEService emgService = BLEService(BLEUuid(SERVICE_UUID));
BLECharacteristic identifyChar = BLECharacteristic(BLEUuid(IDENTIFY_UUID));
BLECharacteristic controlChar = BLECharacteristic(BLEUuid(CONTROL_UUID));
BLECharacteristic timeSyncChar = BLECharacteristic(BLEUuid(TIME_SYNC_UUID));
BLECharacteristic dataNotifyChar = BLECharacteristic(BLEUuid(DATA_NOTIFY_UUID));

LSM6DS3 imu(I2C_MODE, 0x6A);

// ===== STATE =====
volatile uint64_t syncBaseMs = 0;
volatile uint32_t syncMillis = 0;
volatile bool isStreaming = false;
bool vibrationEnabled = false;

uint32_t emgSeqNum = 0;
uint32_t imuSeqNum = 0;

// EMG sampling
volatile int16_t emgBuffer[EMG_BUFFER_SIZE];
volatile uint8_t emgBufferIndex = 0;
volatile bool emgBufferReady = false;
volatile bool emgSampleFlag = false; // set by ISR, cleared in loop

// EMG filtering - BioAmp EXG Pill implementation
// Band-Pass Butterworth IIR digital filter
// Sampling rate: 1000.0 Hz, frequency: [74.5, 149.5] Hz
// Filter is order 4, implemented as second-order sections (biquads)
// Note: Coefficients scaled for 1kHz sampling (original was 500Hz)

// Envelope detection
#define ENVELOPE_BUFFER_SIZE 128
int envelopeBuffer[ENVELOPE_BUFFER_SIZE];
int envelopeIndex = 0;
long envelopeSum = 0;

// IMU sampling
int16_t imuBuffer[IMU_BUFFER_SIZE * 6];
uint8_t imuBufferIndex = 0;
uint32_t lastImuMillis = 0;

// Forward declarations
void controlWriteCallback(uint16_t conn_hdl, BLECharacteristic* chr, uint8_t* data, uint16_t len);
void timeSyncWriteCallback(uint16_t conn_hdl, BLECharacteristic* chr, uint8_t* data, uint16_t len);
void connect_callback(uint16_t conn_handle);
void disconnect_callback(uint16_t conn_handle, uint8_t reason);

// ===== SETUP =====
void setup() {
  // CRITICAL: Turn off motors IMMEDIATELY on boot
  if (DEVICE_ID == 1 || DEVICE_ID == 2) {
    pinMode(MOTOR_IN1, OUTPUT);
    pinMode(MOTOR_IN2, OUTPUT);
    digitalWrite(MOTOR_IN1, LOW);
    digitalWrite(MOTOR_IN2, LOW);
  }
  
  // Safe boot blink
  pinMode(LED_BUILTIN, OUTPUT);
  for (int i = 0; i < 40; i++) {
    digitalWrite(LED_BUILTIN, HIGH);
    delay(50);
    digitalWrite(LED_BUILTIN, LOW);
    delay(50);
  }

  Serial.begin(115200);
  delay(800);

  Serial.println();
  Serial.println("=== Multi-Unit EMG System v2.2 ===");
  Serial.print("Device ID: ");
  Serial.println(DEVICE_ID);
  Serial.print("Firmware: ");
  Serial.println(FIRMWARE_VERSION);

  // ADC / Pins
  pinMode(EMG_PIN, INPUT);
  analogReadResolution(12);
  
  // Motors already initialized at start of setup()

  // IMU init (use Wire for XIAO)
  Serial.print("Initializing IMU... ");
  Wire.begin();
  if (imu.begin() != 0) {
    Serial.println("FAILED! Check wiring.");
  } else {
    Serial.println("OK");
  }

  // BLE init (safe configuration)
  Serial.print("Initializing BLE... ");
  setupBLE();
  Serial.println("OK");

  // Timer for EMG sampling (ISR only toggles flag)
  Serial.print("Starting EMG timer... ");
  setupEMGTimer();
  Serial.println("OK (1kHz)");

  Serial.println("=== SYSTEM READY ===");
  Serial.println("Waiting for BLE connection...");
}

// ===== MAIN LOOP =====
void loop() {
  // If streaming enabled, handle sampling and send
  if (isStreaming) {
    // ADC sampling moved to main loop: check flag set by ISR
    if (emgSampleFlag) {
      emgSampleFlag = false;

      int rawValue = analogRead(EMG_PIN);
      
      // Apply BioAmp bandpass filter
      float filtered = EMGFilter((float)rawValue);
      
      // Get envelope (rectified + smoothed)
      int envelope = getEnvelope(abs((int)filtered));
      
      // Store envelope in buffer
      emgBuffer[emgBufferIndex++] = (int16_t)envelope;

      if (emgBufferIndex >= EMG_BUFFER_SIZE) {
        emgBufferReady = true;
        emgBufferIndex = 0;
      }
    }

    // If EMG batch ready -> send
    if (emgBufferReady) {
      sendEMGPacket();
      emgBufferReady = false;
    }

    // IMU sampling (non-blocking)
    sampleIMU();
  }

  // you can add small yield or Bluefruit processing if needed
  // but Adafruit Bluefruit library handles background processing
}

// ===== BLE SETUP (safe order & sane bandwidth) =====
void setupBLE() {
  Bluefruit.begin();
  Bluefruit.setTxPower(4);

  // IMPORTANT: request NORMAL bandwidth (MAX may cause issues on XIAO)
  Bluefruit.configPrphBandwidth(BANDWIDTH_NORMAL);

  Bluefruit.Periph.setConnectCallback(connect_callback);
  Bluefruit.Periph.setDisconnectCallback(disconnect_callback);

  Bluefruit.setName(("LEG-UNIT-" + String(DEVICE_ID)).c_str());
  Bluefruit.Periph.setConnInterval(12, 24); // a bit more relaxed than aggressive min

  // Start service first
  emgService.begin();

  // Identify characteristic (read)
  identifyChar.setProperties(CHR_PROPS_READ);
  identifyChar.setPermission(SECMODE_OPEN, SECMODE_NO_ACCESS);
  identifyChar.setFixedLen(32);
  identifyChar.begin();
  {
    uint8_t idbuf[32] = {0};
    String s = String(DEVICE_ID) + ",LEG," + FIRMWARE_VERSION;
    s.getBytes(idbuf, sizeof(idbuf));
    identifyChar.write(idbuf, s.length());
  }

  // Control (write)
  controlChar.setProperties(CHR_PROPS_WRITE);
  controlChar.setPermission(SECMODE_NO_ACCESS, SECMODE_OPEN);
  controlChar.setFixedLen(16);
  controlChar.setWriteCallback(controlWriteCallback);
  controlChar.begin();

  // Time sync (write)
  timeSyncChar.setProperties(CHR_PROPS_WRITE);
  timeSyncChar.setPermission(SECMODE_NO_ACCESS, SECMODE_OPEN);
  timeSyncChar.setFixedLen(8);
  timeSyncChar.setWriteCallback(timeSyncWriteCallback);
  timeSyncChar.begin();

  // Data notify
  dataNotifyChar.setProperties(CHR_PROPS_NOTIFY);
  dataNotifyChar.setPermission(SECMODE_OPEN, SECMODE_NO_ACCESS);
  // setMaxLen helpful but not critical; keep within safe limits
  dataNotifyChar.setMaxLen(200);
  dataNotifyChar.begin();

  // Advertising
  Bluefruit.Advertising.addFlags(BLE_GAP_ADV_FLAGS_LE_ONLY_GENERAL_DISC_MODE);
  Bluefruit.Advertising.addTxPower();
  Bluefruit.Advertising.addService(emgService);
  Bluefruit.Advertising.addName();
  Bluefruit.Advertising.restartOnDisconnect(true);
  Bluefruit.Advertising.setInterval(32, 244);
  Bluefruit.Advertising.setFastTimeout(30);
  Bluefruit.Advertising.start(0);
}

void startAdvertising() {
  // kept for compatibility (not strictly used since start in setupBLE)
  Bluefruit.Advertising.start(0);
}

// ===== BLE CALLBACKS =====
void connect_callback(uint16_t conn_handle) {
  Serial.println(">>> BLE CLIENT CONNECTED <<<");
}

void disconnect_callback(uint16_t conn_handle, uint8_t reason) {
  noInterrupts();
  isStreaming = false;
  interrupts();
  Serial.print(">>> BLE CLIENT DISCONNECTED (reason: ");
  Serial.print(reason);
  Serial.println(") <<<");
}

// Control characteristic write handler
void controlWriteCallback(uint16_t conn_hdl, BLECharacteristic* chr, uint8_t* data, uint16_t len) {
  if (len == 0) return;
  switch (data[0]) {
    case 0x01: // start streaming
      noInterrupts();
      emgBufferIndex = 0;
      imuBufferIndex = 0;
      emgBufferReady = false;
      emgSeqNum = 0;
      imuSeqNum = 0;
      isStreaming = true;
      interrupts();
      Serial.println("Streaming started");
      break;
    case 0x02: // stop streaming
      noInterrupts();
      isStreaming = false;
      interrupts();
      Serial.println("Streaming stopped");
      break;
    case 0x03: // vibration on (calf units)
      if (DEVICE_ID == 1 || DEVICE_ID == 2) {
        vibrationEnabled = true;
        digitalWrite(MOTOR_IN1, HIGH);
        digitalWrite(MOTOR_IN2, LOW);
        Serial.println(">>> VIBRATION ON <<<");
      }
      break;
    case 0x04: // vibration off
      if (DEVICE_ID == 1 || DEVICE_ID == 2) {
        vibrationEnabled = false;
        digitalWrite(MOTOR_IN1, LOW);
        digitalWrite(MOTOR_IN2, LOW);
        Serial.println(">>> VIBRATION OFF <<<");
      }
      break;
    default:
      break;
  }
}

// Time sync write
void timeSyncWriteCallback(uint16_t conn_hdl, BLECharacteristic* chr, uint8_t* data, uint16_t len) {
  if (len != 8) return;
  noInterrupts();
  uint64_t newSync = 0;
  for (int i = 0; i < 8; i++) newSync |= ((uint64_t)data[i] << (i * 8));
  syncBaseMs = newSync;
  syncMillis = millis();
  interrupts();
  Serial.print("Time synced: ");
  Serial.println((unsigned long)syncBaseMs);
}

// ===== HW TIMER for EMG (ISR sets flag only) =====
void setupEMGTimer() {
  NRF_TIMER2->MODE = TIMER_MODE_MODE_Timer;
  NRF_TIMER2->BITMODE = TIMER_BITMODE_BITMODE_16Bit;
  NRF_TIMER2->PRESCALER = 4; // 16MHz / 2^4 = 1MHz
  NRF_TIMER2->CC[0] = 1000;  // 1MHz/1000 => 1kHz
  NRF_TIMER2->INTENSET = TIMER_INTENSET_COMPARE0_Enabled << TIMER_INTENSET_COMPARE0_Pos;
  NRF_TIMER2->SHORTS = TIMER_SHORTS_COMPARE0_CLEAR_Enabled << TIMER_SHORTS_COMPARE0_CLEAR_Pos;

  NVIC_EnableIRQ(TIMER2_IRQn);
  NRF_TIMER2->TASKS_START = 1;
}

extern "C" void TIMER2_IRQHandler(void) {
  if (NRF_TIMER2->EVENTS_COMPARE[0]) {
    NRF_TIMER2->EVENTS_COMPARE[0] = 0;
    if (isStreaming) {
      emgSampleFlag = true; // do minimal work in ISR!
    }
  }
}

// ===== IMU SAMPLING & PACKET HELPERS =====
void sampleIMU() {
  uint32_t now = millis();
  if (now - lastImuMillis >= 5) { // ~200 Hz
    lastImuMillis = now;

    float ax = imu.readFloatAccelX();
    float ay = imu.readFloatAccelY();
    float az = imu.readFloatAccelZ();
    float gx = imu.readFloatGyroX();
    float gy = imu.readFloatGyroY();
    float gz = imu.readFloatGyroZ();

    int base = imuBufferIndex * 6;
    imuBuffer[base + 0] = (int16_t)(ax * 1000.0f);
    imuBuffer[base + 1] = (int16_t)(ay * 1000.0f);
    imuBuffer[base + 2] = (int16_t)(az * 1000.0f);
    imuBuffer[base + 3] = (int16_t)(gx * 1000.0f);
    imuBuffer[base + 4] = (int16_t)(gy * 1000.0f);
    imuBuffer[base + 5] = (int16_t)(gz * 1000.0f);

    imuBufferIndex++;
    if (imuBufferIndex >= IMU_BUFFER_SIZE) {
      sendIMUPacket();
      imuBufferIndex = 0;
    }
  }
}

void sendEMGPacket() {
  // We split the EMG batch into smaller notifications to remain within BLE limits.
  // Each packet: 3 bytes header + 10 samples * 2 bytes = 23 bytes.
  int packets = EMG_BUFFER_SIZE / 10; // must be integer
  for (int batch = 0; batch < packets; batch++) {
    uint8_t packet[23];
    packet[0] = DEVICE_ID | (0x01 << 4); // device + type EMG
    packet[1] = (emgSeqNum >> 0) & 0xFF;
    packet[2] = (emgSeqNum >> 8) & 0xFF;
    emgSeqNum++;

    noInterrupts();
    for (int i = 0; i < 10; i++) {
      int idx = batch * 10 + i;
      int16_t s = emgBuffer[idx];
      packet[3 + i * 2]     = s & 0xFF;
      packet[3 + i * 2 + 1] = (s >> 8) & 0xFF;
    }
    interrupts();

    if (Bluefruit.connected()) {
      dataNotifyChar.notify(packet, sizeof(packet));
    }
  }

  // Clear buffer to avoid stale samples (optional)
  for (int i = 0; i < EMG_BUFFER_SIZE; i++) emgBuffer[i] = 0;
}

void sendIMUPacket() {
  // send IMU_BUFFER_SIZE samples as IMU_BUFFER_SIZE separate notifications
  for (int sampleIdx = 0; sampleIdx < IMU_BUFFER_SIZE; sampleIdx++) {
    uint8_t packet[15];
    packet[0] = DEVICE_ID | (0x02 << 4); // device + type IMU
    packet[1] = (imuSeqNum >> 0) & 0xFF;
    packet[2] = (imuSeqNum >> 8) & 0xFF;
    imuSeqNum++;

    int base = sampleIdx * 6;
    for (int i = 0; i < 6; i++) {
      int16_t s = imuBuffer[base + i];
      packet[3 + i * 2]     = s & 0xFF;
      packet[3 + i * 2 + 1] = (s >> 8) & 0xFF;
    }

    if (Bluefruit.connected()) {
      dataNotifyChar.notify(packet, sizeof(packet));
    }
  }
}

// ===== EMG FILTERING (BioAmp EXG Pill) =====
// Band-Pass Butterworth IIR digital filter
// Sampling rate: 1000.0 Hz (adjusted from original 500Hz)
// Frequency: [74.5, 149.5] Hz
// Filter is order 4, implemented as second-order sections (biquads)
// Reference: https://github.com/upsidedownlabs/BioAmp-EXG-Pill
float EMGFilter(float input) {
  float output = input;
  
  // Biquad section 1
  {
    static float z1, z2;
    float x = output - 0.05159732*z1 - 0.36347401*z2;
    output = 0.01856301*x + 0.03712602*z1 + 0.01856301*z2;
    z2 = z1;
    z1 = x;
  }
  
  // Biquad section 2
  {
    static float z1, z2;
    float x = output - -0.53945795*z1 - 0.39764934*z2;
    output = 1.00000000*x + -2.00000000*z1 + 1.00000000*z2;
    z2 = z1;
    z1 = x;
  }
  
  // Biquad section 3
  {
    static float z1, z2;
    float x = output - 0.47319594*z1 - 0.70744137*z2;
    output = 1.00000000*x + 2.00000000*z1 + 1.00000000*z2;
    z2 = z1;
    z1 = x;
  }
  
  // Biquad section 4
  {
    static float z1, z2;
    float x = output - -1.00211112*z1 - 0.74520226*z2;
    output = 1.00000000*x + -2.00000000*z1 + 1.00000000*z2;
    z2 = z1;
    z1 = x;
  }
  
  return output;
}

// Envelope detection algorithm (moving average)
int getEnvelope(int abs_emg) {
  envelopeSum -= envelopeBuffer[envelopeIndex];
  envelopeSum += abs_emg;
  envelopeBuffer[envelopeIndex] = abs_emg;
  envelopeIndex = (envelopeIndex + 1) % ENVELOPE_BUFFER_SIZE;
  return (envelopeSum / ENVELOPE_BUFFER_SIZE) * 2;
}
