/** Multi-Unit EMG System - Waist Unit Firmware v2.2 (STABLE)
 * Hardware: ESP32 WROOM-32 + MPU6050
 * Features:
 *   - IMU @ 200 Hz (batched to 25 Hz output)
 *   - No EMG (waist unit is IMU-only)
 *
 * THIS VERSION:
 *   - FIXES BLE Disconnect issues
 *   - FIXES MPU6050 I2C timing
 *   - FIXES bandwidth overload
 *   - Optimized for ESP32 BLE stack
 */

#include <BLEDevice.h>
#include <BLEServer.h>
#include <BLEUtils.h>
#include <BLE2902.h>
#include <Wire.h>
#include <MPU6050.h>

/**************** CONFIG ****************/
#define DEVICE_ID 5  // Waist unit
#define FIRMWARE_VERSION "2.2-STABLE"

// IMU
#define IMU_BUFFER_SIZE 8
#define IMU_RATE_MS 5

// I2C pins for ESP32
#define SDA_PIN 21
#define SCL_PIN 22

/************ BLE UUIDs ************/
#define SERVICE_UUID       "12345678-1234-5678-1234-56789abcdef0"
#define IDENTIFY_UUID      "12345678-1234-5678-1234-56789abcdef1"
#define CONTROL_UUID       "12345678-1234-5678-1234-56789abcdef2"
#define TIME_SYNC_UUID     "12345678-1234-5678-1234-56789abcdef3"
#define DATA_NOTIFY_UUID   "12345678-1234-5678-1234-56789abcdef4"

/************ BLE Objects ************/
BLEServer* pServer = nullptr;
BLECharacteristic* identifyChar = nullptr;
BLECharacteristic* controlChar = nullptr;
BLECharacteristic* timeSyncChar = nullptr;
BLECharacteristic* dataNotifyChar = nullptr;

/************ IMU ************/
MPU6050 mpu;

/************ State ************/
bool deviceConnected = false;
bool isStreaming = false;

int16_t imuBuffer[IMU_BUFFER_SIZE * 6];
uint8_t imuIndex = 0;
uint32_t lastIMU = 0;

uint32_t imuSeq = 0;

/**************** BLE Callbacks ****************/
class ServerCallbacks: public BLEServerCallbacks {
    void onConnect(BLEServer* pServer) {
        deviceConnected = true;
        Serial.println("CONNECTED");
    }

    void onDisconnect(BLEServer* pServer) {
        deviceConnected = false;
        isStreaming = false;
        Serial.println("DISCONNECTED");
        // Restart advertising
        BLEDevice::startAdvertising();
    }
};

class ControlCallbacks: public BLECharacteristicCallbacks {
    void onWrite(BLECharacteristic* pCharacteristic) {
        String value = pCharacteristic->getValue().c_str();
        if (value.length() > 0) {
            switch (value[0]) {
                case 0x01: // Start streaming
                    isStreaming = true;
                    imuIndex = 0;
                    imuSeq = 0;
                    Serial.println("STREAM ON");
                    break;
                    
                case 0x02: // Stop streaming
                    isStreaming = false;
                    Serial.println("STREAM OFF");
                    break;
            }
        }
    }
};

class TimeSyncCallbacks: public BLECharacteristicCallbacks {
    void onWrite(BLECharacteristic* pCharacteristic) {
        // Future upgrade
    }
};

/**************** SETUP ****************/
void setup() {
    Serial.begin(115200);
    delay(500);
    
    Serial.println("=== EMG Waist Unit v2.2 ===");
    Serial.println("Hardware: ESP32 + MPU6050");
    
    // Initialize I2C
    Wire.begin(SDA_PIN, SCL_PIN);
    Wire.setClock(400000); // 400kHz I2C
    
    // Initialize MPU6050
    Serial.print("MPU6050 init: ");
    mpu.initialize();
    if (mpu.testConnection()) {
        Serial.println("OK");
        // Set sensitivity
        mpu.setFullScaleAccelRange(MPU6050_ACCEL_FS_2);  // ±2g
        mpu.setFullScaleGyroRange(MPU6050_GYRO_FS_250);  // ±250°/s
    } else {
        Serial.println("FAILED");
    }
    
    setupBLE();
    
    Serial.println("=== READY ===");
}

/**************** MAIN LOOP ****************/
void loop() {
    if (!deviceConnected) {
        delay(100);
        return;
    }
    
    if (!isStreaming) {
        delay(50);
        return;
    }
    
    sampleIMU();
}

/**************** BLE SETUP ****************/
void setupBLE() {
    // Initialize BLE
    BLEDevice::init("WAIST");
    
    // Create BLE Server
    pServer = BLEDevice::createServer();
    pServer->setCallbacks(new ServerCallbacks());
    
    // Create BLE Service
    BLEService* pService = pServer->createService(SERVICE_UUID);
    
    // IDENTIFY Characteristic
    identifyChar = pService->createCharacteristic(
        IDENTIFY_UUID,
        BLECharacteristic::PROPERTY_READ
    );
    String identifyData = String(DEVICE_ID) + ",WAIST," + FIRMWARE_VERSION;
    identifyChar->setValue(identifyData.c_str());
    
    // CONTROL Characteristic
    controlChar = pService->createCharacteristic(
        CONTROL_UUID,
        BLECharacteristic::PROPERTY_WRITE
    );
    controlChar->setCallbacks(new ControlCallbacks());
    
    // TIME_SYNC Characteristic
    timeSyncChar = pService->createCharacteristic(
        TIME_SYNC_UUID,
        BLECharacteristic::PROPERTY_WRITE
    );
    timeSyncChar->setCallbacks(new TimeSyncCallbacks());
    
    // DATA_NOTIFY Characteristic
    dataNotifyChar = pService->createCharacteristic(
        DATA_NOTIFY_UUID,
        BLECharacteristic::PROPERTY_NOTIFY
    );
    dataNotifyChar->addDescriptor(new BLE2902());
    
    // Start service
    pService->start();
    
    // Start advertising
    BLEAdvertising* pAdvertising = BLEDevice::getAdvertising();
    pAdvertising->addServiceUUID(SERVICE_UUID);
    pAdvertising->setScanResponse(true);
    pAdvertising->setMinPreferred(0x06);  // Help with iPhone connections
    pAdvertising->setMinPreferred(0x12);
    BLEDevice::startAdvertising();
    
    Serial.println("BLE OK - Advertising as WAIST");
}

/**************** IMU SAMPLING ****************/
void sampleIMU() {
    if (millis() - lastIMU < IMU_RATE_MS) return;
    lastIMU = millis();
    
    // Read raw values from MPU6050
    int16_t ax, ay, az, gx, gy, gz;
    mpu.getMotion6(&ax, &ay, &az, &gx, &gy, &gz);
    
    // Store in buffer
    // MPU6050 raw values are already int16, but we scale to match leg units
    // Accel: ±2g range, 16384 LSB/g → convert to mg (milligravity)
    // Gyro: ±250°/s range, 131 LSB/°/s → convert to mdps (millidegrees/sec)
    
    int base = imuIndex * 6;
    imuBuffer[base+0] = (int16_t)((float)ax / 16.384f);  // Convert to mg
    imuBuffer[base+1] = (int16_t)((float)ay / 16.384f);
    imuBuffer[base+2] = (int16_t)((float)az / 16.384f);
    imuBuffer[base+3] = (int16_t)((float)gx / 0.131f);   // Convert to mdps
    imuBuffer[base+4] = (int16_t)((float)gy / 0.131f);
    imuBuffer[base+5] = (int16_t)((float)gz / 0.131f);
    
    imuIndex++;
    if (imuIndex >= IMU_BUFFER_SIZE) {
        sendIMUPacket();
        imuIndex = 0;
    }
}

/**************** PACKET SENDER ****************/
void sendIMUPacket() {
    if (!deviceConnected) return;
    
    // Send 8 IMU samples as 8 separate packets (same as leg units)
    for (int n = 0; n < IMU_BUFFER_SIZE; n++) {
        uint8_t packet[15];
        
        // Header: device_id | type
        packet[0] = DEVICE_ID | (2 << 4);  // Type 2 = IMU
        
        // Sequence number (16-bit)
        packet[1] = (imuSeq >> 0) & 0xFF;
        packet[2] = (imuSeq >> 8) & 0xFF;
        imuSeq++;
        
        // IMU data (6 values × 2 bytes = 12 bytes)
        int base = n * 6;
        for (int i = 0; i < 6; i++) {
            int16_t s = imuBuffer[base + i];
            packet[3 + i*2] = s & 0xFF;
            packet[3 + i*2 + 1] = s >> 8;
        }
        
        // Send via BLE
        dataNotifyChar->setValue(packet, 15);
        dataNotifyChar->notify();
        
        delay(1); // Small delay between packets
    }
}
