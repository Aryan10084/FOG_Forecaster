/*
 * MINIMAL TEST - Just BLE connection, no EMG/IMU
 * Use this to verify BLE setup is correct
 */

#include <bluefruit.h>

#define DEVICE_ID 1

// BLE UUIDs
#define SERVICE_UUID "12345678-1234-5678-1234-56789abcdef0"
#define DATA_NOTIFY_UUID "12345678-1234-5678-1234-56789abcdef4"

BLEService emgService = BLEService(BLEUuid(SERVICE_UUID));
BLECharacteristic dataNotifyChar = BLECharacteristic(BLEUuid(DATA_NOTIFY_UUID));

void setup() {
  Serial.begin(115200);
  delay(1000);
  
  Serial.println("=== MINIMAL BLE TEST ===");
  Serial.println("Step 1: Starting Bluefruit...");
  
  // Configure Bluefruit
  Bluefruit.begin();
  Serial.println("Step 2: Bluefruit started");
  
  Bluefruit.setTxPower(4);
  Serial.println("Step 3: TX power set");
  
  String deviceName = "LEG" + String(DEVICE_ID);
  Bluefruit.setName(deviceName.c_str());
  Serial.println("Step 4: Name set");
  
  Bluefruit.Periph.setConnInterval(9, 16);
  Bluefruit.Periph.setConnSupervisionTimeout(400);
  
  // Start service FIRST
  emgService.begin();
  
  // THEN set up characteristic
  dataNotifyChar.setProperties(CHR_PROPS_NOTIFY);
  dataNotifyChar.setPermission(SECMODE_OPEN, SECMODE_NO_ACCESS);
  dataNotifyChar.setMaxLen(244);
  dataNotifyChar.begin();
  
  // Start advertising
  Bluefruit.Advertising.addFlags(BLE_GAP_ADV_FLAGS_LE_ONLY_GENERAL_DISC_MODE);
  Bluefruit.Advertising.addTxPower();
  Bluefruit.Advertising.addService(emgService);
  Bluefruit.Advertising.addName();
  Bluefruit.Advertising.restartOnDisconnect(true);
  Bluefruit.Advertising.setInterval(32, 244);
  Bluefruit.Advertising.setFastTimeout(30);
  Bluefruit.Advertising.start(0);
  
  Serial.println("BLE advertising started");
  Serial.print("Device name: ");
  Serial.println(deviceName);
}

void loop() {
  if (Bluefruit.connected()) {
    Serial.println("Connected!");
    delay(1000);
  }
}
