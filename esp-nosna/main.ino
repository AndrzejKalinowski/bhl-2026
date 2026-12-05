#include <SPI.h>
#include <RF24.h>

#define PIN_SCK  12
#define PIN_MISO 13
#define PIN_MOSI 11
#define PIN_CSN  10
#define PIN_CE   9

#define BEACON_CHANNEL 84

RF24 radio(PIN_CE, PIN_CSN);
const byte address[6] = "BCN01";
const char payload[] = "BEACON_2484";

void setup() {
  Serial.begin(115200);
  delay(1000);

  SPI.begin(PIN_SCK, PIN_MISO, PIN_MOSI, PIN_CSN);

  if (!radio.begin(&SPI)) {
    Serial.println("BŁĄD: Brak komunikacji z nRF24L01+.");
    while (1) { delay(1000); }
  }

  radio.setChannel(BEACON_CHANNEL);
  radio.setPALevel(RF24_PA_LOW);
  radio.setDataRate(RF24_1MBPS);
  radio.setAutoAck(false);      // Nadawanie rozgłoszeniowe (nie czeka na ACK)
  radio.openWritingPipe(address);
  radio.stopListening();

  Serial.println("Latarnia pakietowa uruchomiona.");
}

void loop() {
  radio.writeFast(&payload, sizeof(payload));
  radio.txStandBy();            // Opróżnia bufor TX
  delay(50);                    // Interwał nadawania (50 ms)
}