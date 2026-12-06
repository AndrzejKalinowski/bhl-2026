// Obrotnica reflektora radaru: Raspberry Pi Pico W + bipolarny silnik krokowy na mostku L298N
// (cewka A: OUT1/OUT2, cewka B: OUT3/OUT4) + kontaktron jako znacznik pozycji zerowej.
// Sterowanie polkrokowe (400 polkrokow/obrot dla silnika 1,8 st) albo pelnokrokowe (wiecej momentu).
// L298N nie ogranicza pradu: prad cewki ~ (napiecie zasilania - ~2 V spadku na mostku) / opor cewki.
// Zasilanie dobierz do silnika; na postoju prad jest zmniejszany PWM-em na ENA/ENB (HOLD).
//
// Sterowanie z Raspberry Pi przez USB (115200, jedna komenda na linie). Kazda komenda odpowiada
// od razu "OK ..." albo "ERR <powod>"; koniec ruchu jest zglaszany osobna linia "DONE <kat>".
//
//   HOME               bazowanie na kontaktronie: kat 0 = srodek strefy zadzialania magnesu
//   GOTO <kat>         ruch do kata bezwzglednego [stopnie, ciagle: 370 = pelny obrot + 10]
//   MOVE <kat>         ruch wzgledny
//   STOP               hamowanie z zadanym przyspieszeniem (DONE po zatrzymaniu)
//   POS?               "POS <kat> <ruch 0/1> <zbazowany 0/1> <kontaktron 0/1>"
//   SPEED <st/s>       predkosc maks. reflektora (domyslnie 60 st/s)
//   ACCEL <st/s2>      przyspieszenie (domyslnie 120 st/s2)
//   LIMIT <min> <max>  programowe granice ruchu [st] (domyslnie -720..720)
//   ZERO               biezaca pozycja = 0 bez bazowania
//   EN <0/1>           wylacza / wlacza prad cewek (0 = reflektor luzem)
//   RUN <0-100>        prad w ruchu w % (PWM na ENA/ENB; domyslnie 100)
//   HOLD <0-100>       prad postoju w % (domyslnie 50, 0 = cewki bez pradu)
//   CFG?               kroki/obrot, polkrok, przekladnia, kroki/st, predkosc, przysp., granice, HOLD
//   PING               test lacza
//
// Pomiar radarem tylko na postoju: ruchomy reflektor przy antenie daje silne echo Dopplera.
// Po DONE odczekaj ~0,2 s na wygaszenie drgan.

#include <Arduino.h>

// ---------------- pinout (Pico W; GP23/24/25/29 zajete przez modul Wi-Fi) ----------------
#define PIN_ENA    2    // GP2, pin 4  -> ENA (zdejmij zworke ENA na module), PWM pradu cewki A
#define PIN_IN1    3    // GP3, pin 5  -> IN1 (cewka A)
#define PIN_IN2    4    // GP4, pin 6  -> IN2 (cewka A)
#define PIN_IN3    6    // GP6, pin 9  -> IN3 (cewka B)
#define PIN_IN4    7    // GP7, pin 10 -> IN4 (cewka B)
#define PIN_ENB    8    // GP8, pin 11 -> ENB (zdejmij zworke ENB na module), PWM pradu cewki B
#define PIN_REED   5    // GP5, pin 7  -> kontaktron, drugi koniec do GND (pull-up wewnetrzny)

// ---------------- mechanika - dopasuj do sprzetu ----------------
#define MOTOR_STEPS   200     // krokow pelnych na obrot silnika (1,8 st)
#define HALF_STEP     true    // true: polkroki (plynniej, 2x rozdzielczosc); false: pelne kroki (wiecej momentu)
#define GEAR_RATIO    5.0f    // obroty silnika na 1 obrot reflektora (np. 3.0 dla paska 60:20)
#define DIR_INVERT    false   // true, jezeli dodatni kat kreci w zla strone
#define REED_ACTIVE   LOW     // kontaktron zwarty = LOW
#define RUN_DUTY      100     // prad w ruchu [% PWM]; L298N przy 30% nie ruszal silnika
#define HOLD_DUTY     50      // prad na postoju [% PWM]; mniej = chlodniejszy mostek, ale slabsze trzymanie
#define HOLD_DELAY_MS 300     // po tylu ms od zatrzymania prad spada do HOLD

const float STEPS_PER_DEG = MOTOR_STEPS * (HALF_STEP ? 2 : 1) * GEAR_RATIO / 360.0f;

// Polkroki: stan cewek A, B (+1 / 0 / -1); pelne kroki uzywaja stanow nieparzystych (obie cewki)
const int8_t SEQ[8][2] = {{1, 0}, {1, 1}, {0, 1}, {-1, 1}, {-1, 0}, {-1, -1}, {0, -1}, {1, -1}};

// ---------------- stan ruchu ----------------
float vmax = 60.0f, acc = 120.0f;           // st/s, st/s^2
const float VMIN = 5.0f;                    // predkosc startowa [st/s]
const float HOME_FAST = 40.0f, HOME_SLOW = 5.0f;
float limMin = -720.0f, limMax = 720.0f;

long pos = 0;            // pozycja [kroki]
long target = 0;
long phase = 0;          // licznik faz cewek (niezalezny od pos, bo bazowanie przesuwa pos)
bool moving = false, homed = false, enabled = true;
uint32_t nextStepUs = 0, stoppedAt = 0;
long stepsDone = 0;      // od poczatku biezacego ruchu (do rampy przyspieszania)
float speedLimit = 0;    // chwilowe ograniczenie predkosci (bazowanie)
int holdDuty = HOLD_DUTY, runDuty = RUN_DUTY;
bool holding = false;    // prad zmniejszony do HOLD

enum HomeState { H_IDLE, H_SEEK, H_BACKOFF, H_APPROACH, H_EDGE2, H_CENTER };
HomeState hs = H_IDLE;
long edge1 = 0;

float deg(long steps) { return steps / STEPS_PER_DEG; }
long steps(float d) { return lroundf(d * STEPS_PER_DEG); }
bool reed() { return digitalRead(PIN_REED) == REED_ACTIVE; }

void setDuty(int pct) {
  int v = constrain(pct, 0, 100) * 255 / 100;
  analogWrite(PIN_ENA, v);
  analogWrite(PIN_ENB, v);
}

void applyPhase() {
  int i = HALF_STEP ? (int)(((phase % 8) + 8) % 8) : (int)((((phase % 4) + 4) % 4) * 2 + 1);
  int a = SEQ[i][0], b = SEQ[i][1];
  digitalWrite(PIN_IN1, a > 0); digitalWrite(PIN_IN2, a < 0);   // 0: oba nisko = cewka bez pradu
  digitalWrite(PIN_IN3, b > 0); digitalWrite(PIN_IN4, b < 0);
}

void setEnabled(bool on) {
  enabled = on;
  if (on) {
    applyPhase();
    holding = !moving;
    setDuty(moving ? runDuty : holdDuty);
  } else {
    setDuty(0);
    digitalWrite(PIN_IN1, LOW); digitalWrite(PIN_IN2, LOW);
    digitalWrite(PIN_IN3, LOW); digitalWrite(PIN_IN4, LOW);
  }
}

void startMove(long to, float vlim = 0) {
  target = to;
  speedLimit = vlim;
  stepsDone = 0;
  moving = (target != pos);
  nextStepUs = micros();
  if (!enabled) setEnabled(true);
  if (moving) { holding = false; setDuty(runDuty); }
}

// Krok, gdy minal czas; predkosc z rampy: min(vmax, sqrt(2 a s_zrobione), sqrt(2 a s_pozostale))
void runMotor() {
  if (!moving) return;
  uint32_t now = micros();
  if ((int32_t)(now - nextStepUs) < 0) return;
  long remain = labs(target - pos);
  if (remain == 0) { moving = false; stoppedAt = millis(); return; }
  bool fwd = target > pos;
  phase += (fwd ^ DIR_INVERT) ? 1 : -1;
  applyPhase();
  pos += fwd ? 1 : -1;
  stepsDone++;
  float a = acc * STEPS_PER_DEG, vtop = (speedLimit > 0 ? speedLimit : vmax) * STEPS_PER_DEG;
  float v = min(vtop, min(sqrtf(2 * a * stepsDone), sqrtf(2 * a * (remain - 1))));
  v = max(v, VMIN * STEPS_PER_DEG);
  nextStepUs = now + (uint32_t)(1e6f / v);
  if (pos == target) { moving = false; stoppedAt = millis(); }
}

// Po zatrzymaniu prad spada do HOLD (L298N i silnik grzeja sie przy pelnym pradzie)
void runHold() {
  if (enabled && !moving && !holding && millis() - stoppedAt > HOLD_DELAY_MS) {
    setDuty(holdDuty);
    holding = true;
  }
}

// Bazowanie: szybko do strefy magnesu, wycofanie, powolne podejscie, oba brzegi strefy, srodek = 0
void runHoming() {
  if (hs == H_IDLE) return;
  switch (hs) {
    case H_SEEK:
      if (reed()) { moving = false; startMove(pos - steps(25), HOME_FAST); hs = H_BACKOFF; }
      else if (!moving) { hs = H_IDLE; Serial.println("ERR home: brak kontaktronu w 1,2 obrotu"); }
      break;
    case H_BACKOFF:
      if (!moving) {
        if (reed()) { hs = H_IDLE; Serial.println("ERR home: strefa magnesu szersza niz 25 st"); break; }
        startMove(pos + steps(40), HOME_SLOW); hs = H_APPROACH;
      }
      break;
    case H_APPROACH:
      if (reed()) { edge1 = pos; startMove(pos + steps(40), HOME_SLOW); hs = H_EDGE2; }
      else if (!moving) { hs = H_IDLE; Serial.println("ERR home: zgubiony magnes przy podejsciu"); }
      break;
    case H_EDGE2:
      if (!reed()) {
        long center = (edge1 + pos) / 2;
        moving = false;
        pos -= center;                         // 0 w srodku strefy (phase bez zmian - cewki nie skacza)
        edge1 = 0;
        startMove(0, HOME_SLOW * 4); hs = H_CENTER;
      } else if (!moving) { hs = H_IDLE; Serial.println("ERR home: magnes nie opuscil strefy"); }
      break;
    case H_CENTER:
      if (!moving) {
        hs = H_IDLE; homed = true;
        Serial.print("DONE "); Serial.println(deg(pos), 2);
      }
      break;
    default: break;
  }
}

bool parseF(const char *s, float &out) {
  if (!s) return false;
  char *end; out = strtof(s, &end);
  return end != s && *end == '\0';
}

bool goTo(float d) {
  if (d < limMin || d > limMax) { Serial.println("ERR poza granicami (LIMIT)"); return false; }
  if (hs != H_IDLE) { Serial.println("ERR trwa bazowanie"); return false; }
  startMove(steps(d));
  Serial.print("OK "); Serial.println(d, 2);
  if (!moving) { Serial.print("DONE "); Serial.println(deg(pos), 2); }
  return true;
}

void handle(char *line) {
  char *cmd = strtok(line, " \t");
  if (!cmd) return;
  char *a1 = strtok(NULL, " \t"), *a2 = strtok(NULL, " \t");
  float v, w;
  if (!strcasecmp(cmd, "HOME")) {
    if (moving) { Serial.println("ERR w ruchu"); return; }
    homed = false; hs = H_SEEK;
    Serial.println("OK");
    if (reed()) {                                      // juz w strefie magnesu: najpierw wycofaj
      startMove(pos - steps(25), HOME_FAST); hs = H_BACKOFF;
    } else {
      startMove(pos + steps(432), HOME_FAST);          // szukanie: do 1,2 obrotu
    }
  } else if (!strcasecmp(cmd, "GOTO")) {
    if (!parseF(a1, v)) { Serial.println("ERR GOTO <kat>"); return; }
    goTo(v);
  } else if (!strcasecmp(cmd, "MOVE")) {
    if (!parseF(a1, v)) { Serial.println("ERR MOVE <kat>"); return; }
    goTo(deg(moving ? target : pos) + v);
  } else if (!strcasecmp(cmd, "STOP")) {
    hs = H_IDLE;
    if (moving) {                                      // droga hamowania v^2/2a
      float vnow = speedLimit > 0 ? speedLimit : vmax;
      long brake = steps(vnow * vnow / (2 * acc));
      long rem = labs(target - pos);
      if (brake < rem) target = pos + (target > pos ? brake : -brake);
    }
    Serial.println("OK");
    if (!moving) { Serial.print("DONE "); Serial.println(deg(pos), 2); }
  } else if (!strcasecmp(cmd, "POS?")) {
    Serial.printf("POS %.2f %d %d %d\n", deg(pos), moving ? 1 : 0, homed ? 1 : 0, reed() ? 1 : 0);
  } else if (!strcasecmp(cmd, "SPEED")) {
    if (!parseF(a1, v) || v < VMIN || v > 360) { Serial.println("ERR SPEED 5..360"); return; }
    vmax = v; Serial.println("OK");
  } else if (!strcasecmp(cmd, "ACCEL")) {
    if (!parseF(a1, v) || v < 5 || v > 2000) { Serial.println("ERR ACCEL 5..2000"); return; }
    acc = v; Serial.println("OK");
  } else if (!strcasecmp(cmd, "LIMIT")) {
    if (!parseF(a1, v) || !parseF(a2, w) || v >= w) { Serial.println("ERR LIMIT <min> <max>"); return; }
    limMin = v; limMax = w; Serial.println("OK");
  } else if (!strcasecmp(cmd, "ZERO")) {
    if (moving) { Serial.println("ERR w ruchu"); return; }
    pos = target = 0; homed = false; Serial.println("OK");
  } else if (!strcasecmp(cmd, "EN")) {
    if (!a1 || (strcmp(a1, "0") && strcmp(a1, "1"))) { Serial.println("ERR EN 0/1"); return; }
    if (moving && a1[0] == '0') { Serial.println("ERR w ruchu"); return; }
    setEnabled(a1[0] == '1'); Serial.println("OK");
  } else if (!strcasecmp(cmd, "HOLD")) {
    if (!parseF(a1, v) || v < 0 || v > 100) { Serial.println("ERR HOLD 0..100"); return; }
    holdDuty = (int)v;
    if (enabled && !moving) { setDuty(holdDuty); holding = true; }
    Serial.println("OK");
  } else if (!strcasecmp(cmd, "RUN")) {
    if (!parseF(a1, v) || v < 0 || v > 100) { Serial.println("ERR RUN 0..100"); return; }
    runDuty = (int)v;
    if (moving) setDuty(runDuty);
    Serial.println("OK");
  } else if (!strcasecmp(cmd, "CFG?")) {
    Serial.printf("CFG %d %d %.3f %.3f %.1f %.1f %.1f %.1f %d %d\n", MOTOR_STEPS, HALF_STEP ? 1 : 0,
                  GEAR_RATIO, STEPS_PER_DEG, vmax, acc, limMin, limMax, holdDuty, runDuty);
  } else if (!strcasecmp(cmd, "PING")) {
    Serial.println("OK");
  } else {
    Serial.println("ERR nieznana komenda");
  }
}

void setup() {
  pinMode(PIN_IN1, OUTPUT); pinMode(PIN_IN2, OUTPUT);
  pinMode(PIN_IN3, OUTPUT); pinMode(PIN_IN4, OUTPUT);
  pinMode(PIN_ENA, OUTPUT); pinMode(PIN_ENB, OUTPUT);
  pinMode(PIN_REED, INPUT_PULLUP);
  analogWriteFreq(1000);           // L298N jest za wolny na 20 kHz (przy czesciowym wypelnieniu prawie nie przewodzil)
  analogWriteRange(255);
  setEnabled(true);
  Serial.begin(115200);
  uint32_t t0 = millis();
  while (!Serial && millis() - t0 < 2000) delay(10);
  Serial.println("READY obrotnica L298N");
}

void loop() {
  static char buf[64];
  static uint8_t len = 0;
  static bool overflow = false;
  static bool wasMoving = false;

  while (Serial.available()) {
    char c = Serial.read();
    if (c == '\n' || c == '\r') {
      if (overflow) Serial.println("ERR za dluga linia");
      else if (len) { buf[len] = '\0'; handle(buf); }
      len = 0; overflow = false;
    } else if (len < sizeof(buf) - 1) buf[len++] = c;
    else overflow = true;
  }

  runMotor();
  runHoming();
  runHold();
  if (wasMoving && !moving && hs == H_IDLE) {          // koniec zwyklego ruchu
    Serial.print("DONE "); Serial.println(deg(pos), 2);
  }
  wasMoving = moving && hs == H_IDLE;
}
