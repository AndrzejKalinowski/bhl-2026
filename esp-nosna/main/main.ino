// Nadajnik CW radaru 2,4 GHz: nRF24L01+ sterowany komendami szeregowymi z Raspberry Pi.
// Protokół (115200 baud, jedna komenda na linię, odpowiedź OK albo ERR <powód>):
//   CW <kanał> <moc>   ciągła nośna na 2400+kanał MHz; kanał 0..83, moc 0..3 = -18/-12/-6/0 dBm
//   CH <kanał>         zmiana kanału przy zachowaniu mocy (krok sweepu SFCW)
//   OFF                wyłączenie nośnej
//   STATUS             stan nadajnika, np. "STATUS CW 83 0"
//   PING               test łącza
// Bez Pi (np. jako beacon kalibracyjny) ustaw AUTOSTART na 1.

#include <SPI.h>
#include <RF24.h>

#if defined(ARDUINO_XIAO_ESP32C3)
// Seeed XIAO ESP32C3. Omijamy wszystkie piny rozruchowe: D0 (GPIO2), D8 (GPIO8), D9 (GPIO9).
// nRF24 na D8/D9 ściągał je w dół przy resecie i C3 startował w trybie wgrywania (cisza na
// serialu). Omijamy też D6/D7 (UART0). SPI w C3 przechodzi przez matrycę GPIO, więc piny są dowolne.
#define PIN_SCK  D4   // GPIO6
#define PIN_MISO D5   // GPIO7
#define PIN_MOSI D10  // GPIO10
#define PIN_CSN  D3   // GPIO5
#define PIN_CE   D2   // GPIO4
#elif defined(CONFIG_IDF_TARGET_ESP32C3)
// Pinout S3 na C3 trafia w piny pamięci flash (GPIO11–17) i zawiesza układ bez żadnego komunikatu
#error "Wybierz plytke XIAO_ESP32C3 (Tools > Board), nie ogolne ESP32C3"
#else
// Poprzedni pinout (ESP32-S3)
#define PIN_SCK  12
#define PIN_MISO 13
#define PIN_MOSI 11
#define PIN_CSN  10
#define PIN_CE   9
#endif

#define AUTOSTART        0    // 1 = nadawanie CW od razu po starcie
#define DEFAULT_CHANNEL  83   // 2483 MHz – poza WiFi, wewnątrz ISM
#define DEFAULT_POWER    0    // -18 dBm (najmniejszy przeciek)
#define MAX_CHANNEL      83   // 2483 MHz; ISM kończy się na 2483,5 MHz – wyżej nie nadajemy

static const int POWER_DBM[4] = { -18, -12, -6, 0 };

RF24 radio(PIN_CE, PIN_CSN);

bool carrierOn = false;
uint8_t curChannel = DEFAULT_CHANNEL;
uint8_t curPower = DEFAULT_POWER;

void carrierStop() {
  if (carrierOn) radio.stopConstCarrier();
  carrierOn = false;
}

void carrierStart(uint8_t channel, uint8_t power) {
  carrierStop();
  radio.powerUp();   // stopConstCarrier() wyłącza zasilanie radia, a startConstCarrier() go nie włącza
  radio.startConstCarrier((rf24_pa_dbm_e)power, channel);
  curChannel = channel;
  curPower = power;
  carrierOn = true;
}

// Liczba całkowita z tekstu; false, gdy to nie jest poprawna liczba z zakresu
bool parseNum(const char *s, long lo, long hi, long &out) {
  if (!s) return false;
  char *end;
  out = strtol(s, &end, 10);
  return end != s && *end == '\0' && out >= lo && out <= hi;
}

void handleCommand(char *line) {
  char *cmd = strtok(line, " \t");
  if (!cmd) return;
  char *a1 = strtok(NULL, " \t");
  char *a2 = strtok(NULL, " \t");
  long ch, pw;

  if (!strcasecmp(cmd, "CW")) {
    if (!parseNum(a1, 0, MAX_CHANNEL, ch)) { Serial.println("ERR kanal 0..83"); return; }
    if (!parseNum(a2, 0, 3, pw))           { Serial.println("ERR moc 0..3"); return; }
    carrierStart(ch, pw);
    Serial.println("OK");
  } else if (!strcasecmp(cmd, "CH")) {
    if (!parseNum(a1, 0, MAX_CHANNEL, ch)) { Serial.println("ERR kanal 0..83"); return; }
    carrierStart(ch, curPower);
    Serial.println("OK");
  } else if (!strcasecmp(cmd, "OFF")) {
    carrierStop();
    Serial.println("OK");
  } else if (!strcasecmp(cmd, "STATUS")) {
    Serial.printf("STATUS %s %u %u (%u MHz, %d dBm)\n", carrierOn ? "CW" : "OFF",
                  curChannel, curPower, 2400 + curChannel, POWER_DBM[curPower]);
  } else if (!strcasecmp(cmd, "PING")) {
    Serial.println("OK");
  } else {
    Serial.println("ERR nieznana komenda");
  }
}

void printBanner() {
  Serial.println(radio.isPVariant() ? "INFO nRF24L01+" : "INFO uklad bez wariantu + (klon?)");
  Serial.println("READY");
}

void setup() {
  Serial.begin(115200);
#if ARDUINO_USB_CDC_ON_BOOT
  Serial.setTxTimeoutMs(0);   // bez podłączonego hosta print nie blokuje (tryb beacona)
#endif
  uint32_t t0 = millis();
  while (!Serial && millis() - t0 < 2000) delay(10);   // czekamy chwilę na otwarcie portu

  SPI.begin(PIN_SCK, PIN_MISO, PIN_MOSI, PIN_CSN);

  if (!radio.begin(&SPI)) {
    while (1) {   // powtarzamy komunikat, żeby było go widać po podłączeniu monitora
      Serial.println("ERR brak komunikacji z nRF24L01+");
      delay(1000);
    }
  }
  radio.setAutoAck(false);
  radio.stopListening();
  radio.powerDown();

#if AUTOSTART
  carrierStart(DEFAULT_CHANNEL, DEFAULT_POWER);
#endif
  // Klony (np. Si24R1) zwykle nie są wykrywane jako wariant „+”; nośną sprawdzić w ESP-WebSDR
  printBanner();
}

void loop() {
  // Komunikaty ze startu giną, jeśli port otwarto później – powtarzamy je po każdym otwarciu portu
  static bool wasConnected = true;
  bool connected = (bool)Serial;
  if (connected && !wasConnected) printBanner();
  wasConnected = connected;

  static char buf[48];
  static uint8_t len = 0;
  static bool overflow = false;

  while (Serial.available()) {
    char c = Serial.read();
    if (c == '\n' || c == '\r') {
      if (overflow) Serial.println("ERR za dluga linia");
      else if (len) {
        buf[len] = '\0';
        handleCommand(buf);
      }
      len = 0;
      overflow = false;
    } else if (len < sizeof(buf) - 1) {
      buf[len++] = c;
    } else {
      overflow = true;   // reszta linii jest odrzucana do końca wiersza
    }
  }
}
