#include <Arduino.h>
#include <WiFi.h>
#if __has_include(<LEAmDNS.h>)
#include <LEAmDNS.h>
#define HAS_LEAMDNS 1
#else
#define HAS_LEAMDNS 0
#endif
#include <Wire.h>
#include "wifi_secrets.h"

namespace {

constexpr uint8_t GPS_TX_PIN = 16;
constexpr uint8_t GPS_RX_PIN = 17;
constexpr uint32_t GPS_BAUD = 9600;

constexpr uint8_t IMU_SDA_PIN = 26;
constexpr uint8_t IMU_SCL_PIN = 27;
constexpr uint8_t MPU6050_ADDR_LOW = 0x68;
constexpr uint8_t MPU6050_ADDR_HIGH = 0x69;

constexpr uint8_t MPU6050_REG_ACCEL_XOUT_H = 0x3B;
constexpr uint8_t MPU6050_REG_PWR_MGMT_1 = 0x6B;
constexpr uint8_t MPU6050_REG_WHO_AM_I = 0x75;

constexpr size_t GPS_LINE_CAPACITY = 128;
constexpr uint32_t IMU_SAMPLE_INTERVAL_MS = 200;
constexpr uint32_t IMU_RETRY_INTERVAL_MS = 1000;
constexpr uint32_t GPS_STALE_INTERVAL_MS = 3000;
constexpr uint32_t WIFI_RETRY_INTERVAL_MS = 15000;

WiFiServer webServer(80);

struct SensorData {
  bool imuValid = false;
  float acceleration[3] = {0, 0, 0};
  float gyroscope[3] = {0, 0, 0};
};

SensorData sensorData;

char gpsLine[GPS_LINE_CAPACITY];
size_t gpsLineLength = 0;
bool gpsLineOverflow = false;
bool gpsHasFix = false;
bool gpsHasHdop = false;
bool gpsByteSeen = false;
bool gpsGgaSeen = false;
bool gpsGsvSeen = false;
double gpsLatitude = 0;
double gpsLongitude = 0;
double gpsHdop = 0;
uint32_t gpsRxBytes = 0;
uint32_t gpsNmeaSentences = 0;
uint32_t gpsChecksumErrors = 0;
uint32_t gpsSatellitesUsed = 0;
uint32_t gpsSatellitesInView = 0;
uint32_t lastGpsByteMs = 0;
uint32_t lastGpsUpdateMs = 0;

uint8_t imuAddress = 0;
bool imuAvailable = false;
bool imuBusInitialized = false;
uint32_t lastImuSampleMs = 0;
uint32_t lastImuInitAttemptMs = 0;
uint32_t lastWifiAttemptMs = 0;
bool wifiAttempted = false;
bool webServerStarted = false;
bool mdnsStarted = false;

const char DASHBOARD_PAGE[] = R"HTML(
<!doctype html>
<html lang="pl">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width,initial-scale=1">
  <title>Lokalizator</title>
  <style>
    body{font:16px system-ui,sans-serif;background:#101820;color:#eef4f7;margin:0;padding:24px}
    main{max-width:760px;margin:auto}h1{font-size:1.6rem}
    .grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(230px,1fr));gap:14px}
    article{background:#1b2b34;border-radius:12px;padding:18px}
    h2{font-size:1rem;color:#9dc8d7;margin:0 0 12px}
    p{font-size:1.15rem;margin:6px 0;overflow-wrap:anywhere}
    small{color:#aab8bf}
    .controls{display:flex;flex-wrap:wrap;align-items:center;gap:10px;margin-top:18px}
    button{border:0;border-radius:8px;padding:10px 14px;font:inherit;background:#26738a;color:#fff}
    button:disabled{opacity:.5}
    .note{font-size:.9rem;color:#aab8bf}
  </style>
</head>
<body>
  <main>
    <h1>Lokalizator</h1>
    <section class="grid">
      <article><h2>Przyspieszenie (g)</h2><p id="accel">--</p></article>
      <article><h2>Żyroskop (°/s)</h2><p id="gyro">--</p></article>
      <article><h2>Pozycja GPS</h2><p id="position">Brak fixa</p><small id="gps-status">Oczekiwanie na dane z GPS</small><br><small>Satelity użyte: <span id="satellites-used">--</span> | widziane: <span id="satellites-in-view">--</span> | HDOP: <span id="hdop">--</span></small><br><small>UART: <span id="rx-bytes">0</span> B | NMEA: <span id="nmea-count">0</span> | błędne sumy: <span id="checksum-errors">0</span></small></article>
    </section>
    <section class="controls">
      <button id="start-recording">Rozpocznij logowanie</button>
      <button id="stop-recording" disabled>Zatrzymaj</button>
      <button id="download-log" disabled>Pobierz CSV</button>
      <small id="recording-status">Logowanie wyłączone</small>
    </section>
    <p class="note">Po rozpoczęciu trzymaj urządzenie nieruchomo przez 1 s. Pozycja IMU jest względna i będzie dryfować; podczas nagrania nie zmieniaj orientacji urządzenia. Pobierz CSV przed zamknięciem strony.</p>
    <small id="connection-error"></small>
  </main>
  <script>
    const logRows=[];
    let recording=false;
    let recordingStartedAt=0;
    let imuCalibrationSamples=[];
    let imuGravity=null;
    let previousLinearAcceleration=null;
    let previousMotionTime=null;
    let imuVelocity=[0,0,0];
    let imuPosition=[0,0,0];

    function formatVector(values){
      return values.map(value=>value.toFixed(2)).join(', ');
    }

    function appendLogSample(data){
      if(!recording)return;
      const now=performance.now();
      const elapsedMs=now-recordingStartedAt;
      let imuState='no_imu';
      let validAcceleration=null;

      if(data.imuValid&&Array.isArray(data.acceleration)&&data.acceleration.length===3){
        validAcceleration=data.acceleration.map(Number);
        if(imuGravity===null){
          imuCalibrationSamples.push(validAcceleration);
          if(elapsedMs>=1000&&imuCalibrationSamples.length>=3){
            imuGravity=[0,1,2].map(axis=>
              imuCalibrationSamples.reduce((sum,sample)=>sum+sample[axis],0)/imuCalibrationSamples.length
            );
            previousLinearAcceleration=null;
            previousMotionTime=null;
          }
        }

        if(imuGravity!==null){
          imuState='tracking';
          const linearAcceleration=validAcceleration.map((value,axis)=>
            (value-imuGravity[axis])*9.80665
          );
          if(previousLinearAcceleration!==null&&previousMotionTime!==null){
            const deltaSeconds=(now-previousMotionTime)/1000;
            if(deltaSeconds>0&&deltaSeconds<=1){
              for(let axis=0;axis<3;axis++){
                const oldVelocity=imuVelocity[axis];
                imuVelocity[axis]+=(previousLinearAcceleration[axis]+linearAcceleration[axis])*0.5*deltaSeconds;
                imuPosition[axis]+=(oldVelocity+imuVelocity[axis])*0.5*deltaSeconds;
              }
            }
          }
          previousLinearAcceleration=linearAcceleration;
          previousMotionTime=now;
        }else{
          imuState='calibrating';
        }
      }else{
        previousLinearAcceleration=null;
        previousMotionTime=null;
      }

      const tracking=imuState==='tracking';
      const gyro=data.imuValid&&Array.isArray(data.gyroscope)&&data.gyroscope.length===3
        ?data.gyroscope.map(value=>Number(value).toFixed(2))
        :['','',''];
      const acceleration=validAcceleration
        ?validAcceleration.map(value=>value.toFixed(2))
        :['','',''];
      const position=data.gpsFix
        ?[Number(data.latitude).toFixed(6),Number(data.longitude).toFixed(6)]
        :['',''];
      const speed=tracking?Math.hypot(...imuVelocity):'';
      logRows.push([
        new Date().toISOString(),
        (elapsedMs/1000).toFixed(3),
        data.imuValid?'1':'0',
        ...acceleration,
        ...gyro,
        imuState,
        ...(tracking?imuVelocity.map(value=>value.toFixed(4)):['','','']),
        tracking?speed.toFixed(4):'',
        ...(tracking?imuPosition.map(value=>value.toFixed(4)):['','','']),
        data.gpsFix?'1':'0',
        ...position,
        data.gpsFix&&data.hdop!==null?Number(data.hdop).toFixed(1):''
      ]);

      const status=document.getElementById('recording-status');
      status.textContent=`Nagrywanie: ${logRows.length} próbek${imuGravity===null?' — kalibracja, trzymaj nieruchomo':''}`;
    }

    function downloadCsv(){
      const header=[
        'timestamp_utc','elapsed_s','imu_valid',
        'accel_x_g','accel_y_g','accel_z_g',
        'gyro_x_dps','gyro_y_dps','gyro_z_dps','imu_state',
        'imu_vx_mps','imu_vy_mps','imu_vz_mps','imu_speed_mps',
        'imu_x_m','imu_y_m','imu_z_m',
        'gps_fix','gps_latitude_deg','gps_longitude_deg','gps_hdop'
      ];
      const csv=[header,...logRows]
        .map(row=>row.map(value=>`"${String(value).replace(/"/g,'""')}"`).join(','))
        .join('\r\n');
      const url=URL.createObjectURL(new Blob(['\uFEFF',csv],{type:'text/csv;charset=utf-8'}));
      const link=document.createElement('a');
      link.href=url;
      link.download=`lokalizator-${new Date().toISOString().replace(/[:.]/g,'-')}.csv`;
      link.click();
      setTimeout(()=>URL.revokeObjectURL(url),1000);
    }

    document.getElementById('start-recording').addEventListener('click',()=>{
      logRows.length=0;
      recording=true;
      recordingStartedAt=performance.now();
      imuCalibrationSamples=[];
      imuGravity=null;
      previousLinearAcceleration=null;
      previousMotionTime=null;
      imuVelocity=[0,0,0];
      imuPosition=[0,0,0];
      document.getElementById('start-recording').disabled=true;
      document.getElementById('stop-recording').disabled=false;
      document.getElementById('download-log').disabled=true;
      document.getElementById('recording-status').textContent='Nagrywanie: kalibracja, trzymaj nieruchomo przez 1 s';
    });

    document.getElementById('stop-recording').addEventListener('click',()=>{
      recording=false;
      document.getElementById('start-recording').disabled=false;
      document.getElementById('stop-recording').disabled=true;
      document.getElementById('download-log').disabled=logRows.length===0;
      document.getElementById('recording-status').textContent=`Zatrzymano: ${logRows.length} próbek`;
    });

    document.getElementById('download-log').addEventListener('click',downloadCsv);

    async function refresh(){
      try{
        const response=await fetch('/data',{cache:'no-store'});
        if(!response.ok)throw new Error(`HTTP ${response.status}`);
        const data=await response.json();
        document.getElementById('accel').textContent=data.imuValid?formatVector(data.acceleration):'--';
        document.getElementById('gyro').textContent=data.imuValid?formatVector(data.gyroscope):'--';
        document.getElementById('position').textContent=data.gpsFix?data.latitude.toFixed(6)+', '+data.longitude.toFixed(6):'Brak fixa';
        document.getElementById('gps-status').textContent=data.gpsStatus;
        document.getElementById('satellites-used').textContent=data.gpsGgaSeen?data.gpsSatellitesUsed:'--';
        document.getElementById('satellites-in-view').textContent=data.gpsGsvSeen?data.gpsSatellitesInView:'--';
        document.getElementById('hdop').textContent=data.gpsFix&&data.hdop!==null?data.hdop.toFixed(1):'--';
        document.getElementById('rx-bytes').textContent=data.gpsRxBytes;
        document.getElementById('nmea-count').textContent=data.gpsNmeaSentences;
        document.getElementById('checksum-errors').textContent=data.gpsChecksumErrors;
        document.getElementById('connection-error').textContent='';
        appendLogSample(data);
      }catch(error){
        document.getElementById('connection-error').textContent='Brak połączenia z serwerem';
      }finally{
        setTimeout(refresh,200);
      }
    }
    refresh();
  </script>
</body>
</html>
)HTML";

int hexDigit(char value) {
  if (value >= '0' && value <= '9') {
    return value - '0';
  }
  if (value >= 'A' && value <= 'F') {
    return value - 'A' + 10;
  }
  if (value >= 'a' && value <= 'f') {
    return value - 'a' + 10;
  }
  return -1;
}

bool hasValidNmeaChecksum(const char *line) {
  if (line[0] != '$') {
    return false;
  }

  const char *separator = strchr(line, '*');
  if (separator == nullptr || separator[1] == '\0' || separator[2] == '\0') {
    return false;
  }

  const int high = hexDigit(separator[1]);
  const int low = hexDigit(separator[2]);
  if (high < 0 || low < 0) {
    return false;
  }

  uint8_t checksum = 0;
  for (const char *character = line + 1; character < separator; ++character) {
    checksum ^= static_cast<uint8_t>(*character);
  }

  return checksum == static_cast<uint8_t>((high << 4) | low);
}

bool copyNmeaField(const char *line, uint8_t fieldIndex, char *output,
                   size_t outputSize) {
  const char *fieldStart = line;
  for (uint8_t index = 0; index < fieldIndex; ++index) {
    fieldStart = strchr(fieldStart, ',');
    if (fieldStart == nullptr) {
      return false;
    }
    ++fieldStart;
  }

  const char *fieldEnd = strchr(fieldStart, ',');
  if (fieldEnd == nullptr) {
    fieldEnd = strchr(fieldStart, '*');
  }
  if (fieldEnd == nullptr) {
    fieldEnd = fieldStart + strlen(fieldStart);
  }

  const size_t fieldLength = static_cast<size_t>(fieldEnd - fieldStart);
  if (fieldLength + 1 > outputSize) {
    return false;
  }

  memcpy(output, fieldStart, fieldLength);
  output[fieldLength] = '\0';
  return true;
}

bool parseNmeaCoordinate(const char *value, const char *hemisphere,
                         char positiveHemisphere, char negativeHemisphere,
                         double &coordinate) {
  if (value[0] == '\0' || hemisphere[0] == '\0' || hemisphere[1] != '\0') {
    return false;
  }

  char *end = nullptr;
  const double raw = strtod(value, &end);
  if (end == value || *end != '\0' || raw < 0) {
    return false;
  }

  const int degrees = static_cast<int>(raw / 100.0);
  const double minutes = raw - degrees * 100.0;
  if (minutes < 0 || minutes >= 60) {
    return false;
  }

  coordinate = degrees + minutes / 60.0;
  if (hemisphere[0] == negativeHemisphere) {
    coordinate = -coordinate;
  } else if (hemisphere[0] != positiveHemisphere) {
    return false;
  }
  return true;
}

void updateGpsData(const char *line) {
  const char *firstComma = strchr(line, ',');
  if (firstComma == nullptr || firstComma - line < 3) {
    return;
  }

  if (strncmp(firstComma - 3, "GSV", 3) == 0) {
    char satellitesInView[8];
    if (copyNmeaField(line, 3, satellitesInView, sizeof(satellitesInView))) {
      char *end = nullptr;
      const long parsedSatellites = strtol(satellitesInView, &end, 10);
      if (satellitesInView[0] != '\0' && end != satellitesInView &&
          *end == '\0' && parsedSatellites >= 0) {
        gpsSatellitesInView = static_cast<uint32_t>(parsedSatellites);
        gpsGsvSeen = true;
      }
    }
    return;
  }
  if (strncmp(firstComma - 3, "GGA", 3) != 0) {
    return;
  }

  lastGpsUpdateMs = millis();

  char latitude[20];
  char latitudeHemisphere[2];
  char longitude[20];
  char longitudeHemisphere[2];
  char fixQuality[8];
  char satellites[8];
  char hdop[12];
  if (!copyNmeaField(line, 2, latitude, sizeof(latitude)) ||
      !copyNmeaField(line, 3, latitudeHemisphere, sizeof(latitudeHemisphere)) ||
      !copyNmeaField(line, 4, longitude, sizeof(longitude)) ||
      !copyNmeaField(line, 5, longitudeHemisphere, sizeof(longitudeHemisphere)) ||
      !copyNmeaField(line, 6, fixQuality, sizeof(fixQuality)) ||
      !copyNmeaField(line, 7, satellites, sizeof(satellites)) ||
      !copyNmeaField(line, 8, hdop, sizeof(hdop))) {
    gpsHasFix = false;
    gpsHasHdop = false;
    gpsSatellitesUsed = 0;
    return;
  }

  char *satellitesEnd = nullptr;
  const long parsedSatellites = strtol(satellites, &satellitesEnd, 10);
  gpsSatellitesUsed =
      satellites[0] != '\0' && satellitesEnd != satellites &&
              *satellitesEnd == '\0' && parsedSatellites >= 0
          ? static_cast<uint32_t>(parsedSatellites)
          : 0;
  gpsGgaSeen = true;
  if (atoi(fixQuality) <= 0 ||
      !parseNmeaCoordinate(latitude, latitudeHemisphere, 'N', 'S',
                           gpsLatitude) ||
      !parseNmeaCoordinate(longitude, longitudeHemisphere, 'E', 'W',
                           gpsLongitude) ||
      gpsLatitude > 90 || gpsLongitude > 180) {
    gpsHasFix = false;
    gpsHasHdop = false;
    return;
  }

  gpsHasFix = true;
  char *end = nullptr;
  gpsHdop = strtod(hdop, &end);
  gpsHasHdop = hdop[0] != '\0' && end != hdop && *end == '\0' && gpsHdop >= 0;
}

void processGpsLine() {
  gpsLine[gpsLineLength] = '\0';

  if (hasValidNmeaChecksum(gpsLine)) {
    ++gpsNmeaSentences;
    updateGpsData(gpsLine);
  } else if (gpsLine[0] == '$') {
    ++gpsChecksumErrors;
  }
}

void pollGps() {
  char character;
  while (Serial1.available() > 0) {
    character = static_cast<char>(Serial1.read());
    ++gpsRxBytes;
    gpsByteSeen = true;
    lastGpsByteMs = millis();

    if (character == '\r') {
      continue;
    }
    if (character == '\n') {
      if (!gpsLineOverflow && gpsLineLength > 0) {
        processGpsLine();
      }
      gpsLineLength = 0;
      gpsLineOverflow = false;
      continue;
    }

    if (!gpsLineOverflow) {
      if (gpsLineLength + 1 < sizeof(gpsLine)) {
        gpsLine[gpsLineLength++] = character;
      } else {
        gpsLineOverflow = true;
      }
    }
  }
}

bool writeImuRegister(uint8_t reg, uint8_t value) {
  Wire1.beginTransmission(imuAddress);
  Wire1.write(reg);
  Wire1.write(value);
  return Wire1.endTransmission() == 0;
}

bool readImuRegisters(uint8_t firstRegister, uint8_t *buffer, uint8_t count) {
  Wire1.beginTransmission(imuAddress);
  Wire1.write(firstRegister);
  if (Wire1.endTransmission(false) != 0) {
    return false;
  }

  const uint8_t received =
      Wire1.requestFrom(imuAddress, static_cast<uint8_t>(count));
  if (received != count) {
    while (Wire1.available() > 0) {
      Wire1.read();
    }
    return false;
  }

  for (uint8_t index = 0; index < count; ++index) {
    buffer[index] = static_cast<uint8_t>(Wire1.read());
  }
  return true;
}

bool initializeImu() {
  if (!imuBusInitialized) {
    Wire1.setSDA(IMU_SDA_PIN);
    Wire1.setSCL(IMU_SCL_PIN);
    Wire1.begin();
    imuBusInitialized = true;
    delay(50);
  }

  const uint8_t addresses[] = {MPU6050_ADDR_LOW, MPU6050_ADDR_HIGH};
  for (uint8_t address : addresses) {
    imuAddress = address;
    uint8_t identity = 0;
    if (readImuRegisters(MPU6050_REG_WHO_AM_I, &identity, 1) &&
        identity == 0x68) {
      break;
    }
    imuAddress = 0;
  }

  if (imuAddress == 0) {
    return false;
  }

  const bool configured =
      writeImuRegister(MPU6050_REG_PWR_MGMT_1, 0x00);
  if (!configured) {
    return false;
  }

  delay(100);
  return true;
}

int16_t combineBytes(uint8_t high, uint8_t low) {
  return static_cast<int16_t>((static_cast<uint16_t>(high) << 8) | low);
}

const char *gpsDiagnosticStatus();

void printSensorData() {
  uint8_t data[14];
  const bool hasImuSample =
      imuAvailable &&
      readImuRegisters(MPU6050_REG_ACCEL_XOUT_H, data, sizeof(data));
  sensorData.imuValid = hasImuSample;
  if (imuAvailable && !hasImuSample) {
    imuAvailable = false;
  }
  if (hasImuSample) {
    sensorData.acceleration[0] = combineBytes(data[0], data[1]) / 16384.0f;
    sensorData.acceleration[1] = combineBytes(data[2], data[3]) / 16384.0f;
    sensorData.acceleration[2] = combineBytes(data[4], data[5]) / 16384.0f;
    sensorData.gyroscope[0] = combineBytes(data[8], data[9]) / 131.0f;
    sensorData.gyroscope[1] = combineBytes(data[10], data[11]) / 131.0f;
    sensorData.gyroscope[2] = combineBytes(data[12], data[13]) / 131.0f;
  }

  Serial.print("ACC[g]=");
  if (hasImuSample) {
    Serial.print(sensorData.acceleration[0], 2);
    Serial.print(',');
    Serial.print(sensorData.acceleration[1], 2);
    Serial.print(',');
    Serial.print(sensorData.acceleration[2], 2);
  } else {
    Serial.print("--");
  }
  Serial.print(" | GYRO[dps]=");
  if (hasImuSample) {
    Serial.print(sensorData.gyroscope[0], 2);
    Serial.print(',');
    Serial.print(sensorData.gyroscope[1], 2);
    Serial.print(',');
    Serial.print(sensorData.gyroscope[2], 2);
  } else {
    Serial.print("--");
  }

  const bool hasCurrentGpsFix =
      gpsHasFix && millis() - lastGpsUpdateMs <= GPS_STALE_INTERVAL_MS;
  Serial.print(" | GPS=");
  if (hasCurrentGpsFix) {
    Serial.print(gpsLatitude, 6);
    Serial.print(',');
    Serial.print(gpsLongitude, 6);
    Serial.print(" | HDOP=");
    if (gpsHasHdop) {
      Serial.print(gpsHdop, 1);
    } else {
      Serial.print("--");
    }
  } else {
    Serial.print("brak fixa | HDOP=--");
  }
  Serial.print(" | GPS status=");
  Serial.print(gpsDiagnosticStatus());
  Serial.print(" | sat=");
  if (gpsGgaSeen) {
    Serial.print(gpsSatellitesUsed);
  } else {
    Serial.print("--");
  }
  Serial.print(" used / ");
  if (gpsGsvSeen) {
    Serial.print(gpsSatellitesInView);
  } else {
    Serial.print("--");
  }
  Serial.print(" in view");
  Serial.print(" | UART bytes=");
  Serial.print(gpsRxBytes);
  Serial.print(" NMEA=");
  Serial.print(gpsNmeaSentences);
  Serial.print(" checksum errors=");
  Serial.print(gpsChecksumErrors);
  Serial.println();
}

bool hasCurrentGpsFix() {
  return gpsHasFix && millis() - lastGpsUpdateMs <= GPS_STALE_INTERVAL_MS;
}

const char *gpsDiagnosticStatus() {
  const uint32_t now = millis();
  if (!gpsByteSeen) {
    return "Oczekiwanie na dane z GPS";
  }
  if (now - lastGpsByteMs > GPS_STALE_INTERVAL_MS) {
    return "Brak danych z GPS UART";
  }
  if (gpsNmeaSentences == 0) {
    return "Dane UART, brak poprawnego NMEA";
  }
  if (!gpsGgaSeen) {
    return "NMEA OK, brak zdań GGA";
  }
  if (now - lastGpsUpdateMs > GPS_STALE_INTERVAL_MS) {
    return "Dane GPS są nieaktualne";
  }
  if (!gpsHasFix) {
    return "Brak fixa";
  }
  return "Fix";
}

void sendJson(WiFiClient &client) {
  const bool gpsFix = hasCurrentGpsFix();
  client.print("{\"imuValid\":");
  client.print(sensorData.imuValid ? "true" : "false");
  client.print(",\"acceleration\":[");
  client.print(sensorData.acceleration[0], 2);
  client.print(',');
  client.print(sensorData.acceleration[1], 2);
  client.print(',');
  client.print(sensorData.acceleration[2], 2);
  client.print("],\"gyroscope\":[");
  client.print(sensorData.gyroscope[0], 2);
  client.print(',');
  client.print(sensorData.gyroscope[1], 2);
  client.print(',');
  client.print(sensorData.gyroscope[2], 2);
  client.print("],\"gpsFix\":");
  client.print(gpsFix ? "true" : "false");
  client.print(",\"gpsStatus\":\"");
  client.print(gpsDiagnosticStatus());
  client.print("\",\"gpsGgaSeen\":");
  client.print(gpsGgaSeen ? "true" : "false");
  client.print(",\"gpsSatellitesUsed\":");
  client.print(gpsSatellitesUsed);
  client.print(",\"gpsGsvSeen\":");
  client.print(gpsGsvSeen ? "true" : "false");
  client.print(",\"gpsSatellitesInView\":");
  client.print(gpsSatellitesInView);
  client.print(",\"gpsNmeaSentences\":");
  client.print(gpsNmeaSentences);
  client.print(",\"gpsChecksumErrors\":");
  client.print(gpsChecksumErrors);
  client.print(",\"gpsRxBytes\":");
  client.print(gpsRxBytes);
  client.print(",\"latitude\":");
  if (gpsFix) {
    client.print(gpsLatitude, 6);
  } else {
    client.print("null");
  }
  client.print(",\"longitude\":");
  if (gpsFix) {
    client.print(gpsLongitude, 6);
  } else {
    client.print("null");
  }
  client.print(",\"hdop\":");
  if (gpsFix && gpsHasHdop) {
    client.print(gpsHdop, 1);
  } else {
    client.print("null");
  }
  client.print('}');
}

void handleWebRequest() {
  WiFiClient client = webServer.accept();
  if (!client) {
    return;
  }

  client.setTimeout(500);
  const String request = client.readStringUntil('\n');
  if (request.length() == 0) {
    client.stop();
    return;
  }

  client.setTimeout(100);
  for (uint8_t headerCount = 0; headerCount < 24; ++headerCount) {
    const String header = client.readStringUntil('\n');
    if (header.length() == 0 || header == "\r") {
      break;
    }
  }

  if (request.startsWith("GET /data ")) {
    client.print("HTTP/1.1 200 OK\r\nContent-Type: application/json\r\n");
    client.print("Cache-Control: no-store\r\nConnection: close\r\n\r\n");
    sendJson(client);
  } else if (request.startsWith("GET / ")) {
    client.print("HTTP/1.1 200 OK\r\nContent-Type: text/html; charset=utf-8\r\n");
    client.print("Cache-Control: no-store\r\nConnection: close\r\n\r\n");
    client.print(DASHBOARD_PAGE);
  } else {
    client.print("HTTP/1.1 404 Not Found\r\nConnection: close\r\n\r\n");
  }

  client.stop();
}

void maintainWifi() {
  const uint32_t now = millis();
  if (WiFi.status() == WL_CONNECTED) {
    if (!webServerStarted) {
      webServer.begin();
      webServerStarted = true;
    }
#if HAS_LEAMDNS
    if (!mdnsStarted) {
      mdnsStarted = MDNS.begin("lokalizator");
      if (mdnsStarted) {
        MDNS.addService("http", "tcp", 80);
      }
    }
    if (mdnsStarted) {
      MDNS.update();
    }
#endif
    return;
  }

  if (webServerStarted) {
    webServer.stop();
    webServerStarted = false;
  }
#if HAS_LEAMDNS
  if (mdnsStarted) {
    MDNS.end();
    mdnsStarted = false;
  }
#endif

  if (!wifiAttempted || now - lastWifiAttemptMs >= WIFI_RETRY_INTERVAL_MS) {
    wifiAttempted = true;
    lastWifiAttemptMs = now;
    WiFi.begin(WIFI_SSID, WIFI_PASSWORD);
  }
}

}  // namespace

void setup() {
  Serial.begin(115200);
  delay(1000);
  Serial1.setTX(GPS_TX_PIN);
  Serial1.setRX(GPS_RX_PIN);
  Serial1.begin(GPS_BAUD);

  imuAvailable = initializeImu();
  lastImuInitAttemptMs = millis();
  lastImuSampleMs = millis();
}

void loop() {
  pollGps();
  maintainWifi();
  handleWebRequest();

  const uint32_t now = millis();
  if (!imuAvailable && now - lastImuInitAttemptMs >= IMU_RETRY_INTERVAL_MS) {
    lastImuInitAttemptMs = now;
    imuAvailable = initializeImu();
  }

  if (now - lastImuSampleMs >= IMU_SAMPLE_INTERVAL_MS) {
    lastImuSampleMs = now;
    printSensorData();
  }
}
