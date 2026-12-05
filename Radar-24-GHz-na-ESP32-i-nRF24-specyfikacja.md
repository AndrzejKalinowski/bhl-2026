# Radar 2,4 GHz na ESP32 i nRF24 — specyfikacja

Dec 5, 2026 · @Michał

## Cel i zakres

Budujemy w 24 h quasi-monostatyczny radar CW w paśmie 2,4 GHz: nRF24L01+ nadaje ciągłą nośną, ESP32-S3 z firmware ESP-SDR odbiera surowe IQ, a obracana cantenna daje kierunek. Główny produkt to radar Dopplerowski z mapą kierunku ruchu; odległość przez przemiatanie częstotliwości (SFCW, tylko amplitudy) to cel dodatkowy.

**Kryteria sukcesu demo (priorytet malejąco):**

1. MVP: spektrogram Dopplera na żywo — idąca osoba widoczna jako prążek ±10–30 Hz, ze znakiem (zbliża się / oddala).
2. Wykres biegunowy (PPI): energia Dopplera w funkcji kąta anteny, skan 180° w ≤ 10 s.
3. Efekt wow: detekcja oddechu z 2–4 m przez fazę (przemieszczenie z dokładnością do mm).
4. Stretch: zgrubna odległość (rozdzielczość \~1,2 m w układzie quasi-monostatycznym) i punkt 2D = odległość × kierunek.

**Poza zakresem:** pomiar odległości z czasu przelotu, śledzenie wielu celów, praca na zewnątrz na dużych dystansach.

**Plan awaryjny demo:** pasywna mapa RF — moc źródeł 2,4 GHz (AP WiFi, BLE) w funkcji kąta, sam odbiór bez nadajnika.

## Architektura i sprzęt

Raspberry Pi steruje nadajnikiem nRF24 przez ESP32-DevKit i odbiera surowe IQ z ESP32-S3; monopol TX i cantenna RX obracają się razem na serwie.

&#91;embedded content: architektura · tor TX, tor RX, sterowanie\]

Przeciek z monopolu do cantenny nie jest błędem, tylko referencją fazy dla całego DSP; echo celu wraca tą samą cantenną.

| Element | Ilość | Źródło | Funkcja |
| --- | --- | --- | --- |
| ESP32-S3-DevKit N8R8 | 1 (+1 zapas) | własne lub sklepik (55 żet./szt., limit 2) | odbiornik IQ (ESP-SDR) |
| ESP32-DevKit (WROOM-32) | 1 | własne lub sklepik | sterownik nRF24 i serwa |
| nRF24L01+ | 2 | sklepik (10 żet./szt., limit 3) | nadajnik CW + beacon kalibracyjny |
| Raspberry Pi | 1 | własne | akwizycja, DSP, GUI |
| Analog Discovery 3 | 1 | własne | debug SPI, PWM, zasilania |
| Serwo 180° (np. MG996R) | 1 | do zdobycia | obrotnica |
| Puszka Ø 80–90 mm, drut 1,5–2 mm | 1 | do zdobycia | cantenna |
| Koncentryk RG-316/RG-174, gniazda SMA, ferryty | kilka | do zdobycia | połączenia RF |
| Blacha lub laminat Ø 60–70 mm | 1 | do zdobycia | przeciwwaga monopola, cel testowy |

Koszt ze sklepiku przy zakupie dwóch S3 i dwóch nRF24: 130 żetonów; przy własnych ESP tylko 20.

## Parametry RF i budżet łącza

Nośna 2483 MHz (kanał nRF24 nr 83), λ = 12,08 cm; echo człowieka z 5 m to ok. −67 dBm, czyli \~37 dB pod przeciekiem — wykonalne przy zysku przetwarzania FFT \~50 dB.

| Parametr | Wartość | Uwagi |
| --- | --- | --- |
| Częstotliwość CW | 2483 MHz | poza WiFi (kończy się \~2482 MHz), 3 MHz od spuru ESP na 2480 MHz |
| Moc TX (nRF24) | −18 / −12 / −6 / 0 dBm | regulacja poziomu przecieku |
| Zysk TX (monopol λ/4) | \~2 dBi | dookólny w azymucie |
| Zysk RX (cantenna) | \~10 dBi | wiązka \~50–60° |
| Próbkowanie RX | 250 kS/s ciągłe (ESP32-S3) | decymacja do \~500 S/s w DSP |
| Doppler 1 m/s | 16,6 Hz | f\_d = 2v/λ |
| Rozdzielczość prędkości (T = 0,5 s) | 0,12 m/s | Δv = λ/(2T) |
| Oddech (klatka 5 mm) | Δφ ≈ 0,52 rad | Δφ = 4π·Δd/λ |
| Sweep SFCW | 2400–2483 MHz, krok 1 MHz | B = 83 MHz (patrz niżej) |
| Rozdzielczość odległości SFCW | \~1,8 m | ΔR = c/(2B), quasi-monostatycznie |
| Jednoznaczny zasięg SFCW | 150 m | R\_max = c/(2Δf) |
| Skan anteny | krok 10°, postój 0,5 s | \~9,5 s na 180° |

**Uwaga o paśmie sweepu:** nRF24 stroi się do 2525 MHz, ale powyżej 2483,5 MHz kończy się pasmo ISM i nie ma tam przydziału amatorskiego. Sweep ograniczamy do 2400–2483 MHz, co daje \~1,8 m zamiast \~1,2 m. Punkty na spurach ESP (2400, 2440, 2480 MHz) odrzucamy i interpolujemy.

**Budżet łącza** (równanie radarowe, cel monostatyczny):

```latex
P_r = \frac{P_t G_t G_r \lambda^2 \sigma}{(4\pi)^3 R^4}
```

| Wielkość | 5 m | 10 m |
| --- | --- | --- |
| P\_t + G\_t + G\_r | +12 dB | +12 dB |
| λ² (0,0146 m²) | −18,4 dB | −18,4 dB |
| σ człowieka (\~1 m²) | 0 dBsm | 0 dBsm |
| (4π)³ | −33,0 dB | −33,0 dB |
| R⁴ | −28,0 dB | −40,0 dB |
| **Echo P\_r** | **−67 dBm** | **−79 dBm** |
| Przeciek przy izolacji 30 dB | −30 dBm | −30 dBm |
| Echo względem przecieku | −37 dB | −49 dB |

Realnym ograniczeniem nie jest szum termiczny (\~−163 dBm w binie 2 Hz przy NF \~8 dB), tylko zakres dynamiki ADC w ESP i szum fazowy. Zysk przetwarzania z decymacji 125 kHz → 2 Hz wynosi \~51 dB. Założenia do weryfikacji: σ człowieka, NF i maksymalny poziom wejściowy odbiornika ESP.

## Antena: cantenna RX i monopol TX

Układ quasi-monostatyczny: pionowy monopol nRF24 na osi obrotu, 10–15 cm nad poziomą cantenną RX; obie anteny w polaryzacji pionowej. Spodziewana izolacja 20–35 dB — wystarczająca, a resztkowy przeciek służy jako referencja fazy.

**Cantenna (RX), mod TE11 przy 2483 MHz:**

| Wymiar | Wartość | Wzór / uzasadnienie |
| --- | --- | --- |
| Średnica puszki d | 80–90 mm (cel: 90 mm) | TE11 propaguje od d > 71 mm; TM01 wchodzi powyżej 92,5 mm |
| Częstotliwość odcięcia TE11 (d = 90 mm) | 1,95 GHz | f\_c = 1,841·c/(π·d) |
| Długość fali w falowodzie λg (d = 90 mm) | \~196 mm | λg = λ0/√(1 − (f\_c/f)²) |
| Odległość sondy od dna | \~49 mm | λg/4 |
| Długość sondy | \~29–30 mm | λ0/4, przycinać pod minimum odbicia |
| Długość puszki | ≥ 150 mm, najlepiej \~200 mm | ≥ 0,75·λg |

Sonda: drut miedziany 1,5–2 mm, gniazdo SMA do obudowy albo koncentryk RG-316/RG-174 przylutowany bezpośrednio. Sonda pionowo (co-pol z monopolem).

**Monopol (TX):**

- Drut λ/4 ≈ 28–29 mm przy 2483 MHz (30,2 mm × \~0,95), przycinać na miejscu.
- Przeciwwaga: krążek blachy lub laminatu Ø 60–70 mm albo 4 radiale po 30 mm odchylone o 45° w dół (podnosi impedancję z \~36 Ω do \~50 Ω).
- Przeróbka nRF24L01+: przeciąć ścieżkę anteny PCB za siecią dopasowującą, przylutować koncentryk (żyła do ścieżki, oplot do masy).
- Koncentryk prowadzić wzdłuż osi obrotu, z ferrytem lub dławikiem na oplocie — prąd płaszczowy to główna droga przecieku.

**Obrotnica:**

- Serwo 180° (np. MG996R) lub krokowiec; ESP32-S3 i cantenna jadą razem na platformie, kabel USB do Raspberry Pi z luzem na ±90°.
- Sterowanie PWM z ESP32-S3 albo z Raspberry Pi.

**Strojenie izolacji (na miejscu):** ESP-RX w trybie ciągłego IQ mierzy moc tonu przecieku w dBFS. Przesuwać monopol w pionie i poprawiać prowadzenie kabla do minimum, potem ustawić moc nRF24 tak, by przeciek był 10–20 dB pod saturacją.

**Kalibracja charakterystyki:** drugi nRF24 w trybie CW jako beacon 3–5 m od radaru; pełny skan zapisuje charakterystykę cantenny do późniejszego dopasowania kierunku.

## Oprogramowanie i DSP

Całe przetwarzanie odbywa się na Raspberry Pi w Pythonie (numpy, scipy, pyqtgraph). ESP32-S3 tylko dostarcza strumień IQ, a ESP32-DevKit tylko steruje nRF24 i serwem na komendy z Pi.

**Firmware:**

- RX: ESP-SDR na ESP32-S3 w trybie ciągłego IQ (decymacja na chipie, 15,6–250 kS/s po natywnym USB); host przez esp-sdr-bridge (z2labs) albo mostek rtl\_tcp.
- TX: ESP32-DevKit + biblioteka RF24, prosty protokół szeregowy od Pi: `CW <kanał> <moc>`, `OFF`, `SERVO <kąt>`; każda komenda odsyła `OK`.

```cpp
#include <RF24.h>
RF24 radio(4, 5); // CE, CSN
void setup() { Serial.begin(115200); radio.begin(); }
void loop() {
  if (!Serial.available()) return;
  String c = Serial.readStringUntil('\n');
  if (c.startsWith("CW")) {
    int ch, p; sscanf(c.c_str(), "CW %d %d", &ch, &p);
    radio.stopConstCarrier();
    radio.startConstCarrier((rf24_pa_dbm_e)p, ch); // p: 0..3 = -18..0 dBm
  } else if (c.startsWith("OFF")) radio.stopConstCarrier();
  Serial.println("OK");
}
```

**Potok DSP (Doppler):**

1. Akwizycja: 250 kS/s IQ z ESP32-S3, bloki po 0,5 s.
2. Korekcja niezrównoważenia IQ (bez niej obiekt ma lustrzanego ducha przy −f\_d).
3. Znalezienie tonu przecieku (offset kwarców, kilka kHz, dryfuje), zmieszanie do 0 Hz, decymacja do 500 S/s.
4. Referencja fazy: przeciek wyfiltrowany < 2 Hz; mnożenie przez jego sprzężenie usuwa dryf i szum fazowy obu kwarców.
5. MTI: odjęcie składowej < 1 Hz (clutter statyczny).
6. Spektrogram: okno Hanna 256 próbek (0,51 s), nakładanie 75%, zero-padding ×4, interpolacja paraboliczna piku, detekcja CFAR.

```python
import numpy as np
from scipy.signal import resample_poly, butter, sosfiltfilt, spectrogram

def iq_fix(x):
    I, Q = x.real - x.real.mean(), x.imag - x.imag.mean()
    Q = Q - np.mean(I*Q)/np.mean(I*I) * I
    Q *= np.sqrt(np.mean(I*I)/np.mean(Q*Q))
    return I + 1j*Q

def lp(x, fc, fs):
    return sosfiltfilt(butter(4, fc, fs=fs, output='sos'), x)

def doppler_block(x, fs=250e3):
    x = iq_fix(x)
    N = 1 << 16
    f0 = np.fft.fftfreq(N, 1/fs)[np.argmax(np.abs(np.fft.fft(x[:N])))]
    y = x * np.exp(-2j*np.pi*f0*np.arange(len(x))/fs)
    y = resample_poly(y, 1, 500)                 # 250 kS/s -> 500 S/s
    ref = lp(y, 2, 500)                          # przeciek = referencja
    z = y * np.conj(ref) / np.abs(ref)
    z_mti = z - lp(z, 1, 500)                    # usuń clutter statyczny
    f, t, S = spectrogram(z_mti, 500, window='hann', nperseg=256,
                          noverlap=192, nfft=1024, return_onesided=False)
    return z, np.fft.fftshift(f), np.fft.fftshift(S, axes=0)
```

**Oddech i przemieszczenie:** bez MTI (oddech to 0,2–0,5 Hz). Na z dopasować okrąg (metoda Kasy), przesunąć środek do zera, potem faza: Δd = λ/(4π)·Δφ.

```python
def displacement(z, lam=0.1208):
    A = np.c_[2*z.real, 2*z.imag, np.ones(len(z))]
    b = z.real**2 + z.imag**2
    cx, cy, _ = np.linalg.lstsq(A, b, rcond=None)[0]
    return np.unwrap(np.angle(z - (cx + 1j*cy))) * lam/(4*np.pi)  # metry
```

**Kierunek (PPI):** na każdym kącie postój 0,5 s, energia Dopplera w paśmie 2–100 Hz. Kierunek celu = dopasowanie skalibrowanej charakterystyki cantenny do profilu energia(kąt), nie samo maksimum; daje \~1/5–1/10 szerokości wiązki przy dobrym SNR.

**Odległość (SFCW, tylko amplitudy):**

1. Pi przestraja nRF24 i odbiornik ESP razem: 2400–2483 MHz co 1 MHz, z pominięciem spurów.
2. Po każdym kroku odrzuca 2 ms (lock PLL), mierzy moc tonu wąskim filtrem.
3. Sweep tła (pusta scena) odejmowany: ΔP(f) = P(f) − P\_bg(f).
4. Okno Hanna, FFT z zero-paddingiem, interpolacja piku: P(f) ∝ |a|² + |b|² + 2|ab|·cos(2πfτ), więc pik leży przy τ ≈ 2R/c.

```python
def sfcw_range(P, P_bg, df=1e6, pad=16):
    d = (P - P_bg) * np.hanning(len(P))
    D = np.abs(np.fft.rfft(d - d.mean(), n=pad*len(d)))
    tau = np.fft.rfftfreq(pad*len(d), df)        # oś w sekundach
    k = np.argmax(D[1:]) + 1
    return 3e8 * tau[k] / 2                      # R, quasi-monostatycznie
```

**Fuzja 2D:** odległość z SFCW × kierunek z PPI = punkt na mapie.

## Plan wykonania

Siedem faz z czterema bramkami (G1–G4); MVP zamrażamy najpóźniej w godzinie 16, a wszystko później to dodatki. Godziny liczone od startu hackathonu (T+0).

**Role (zakładając 4 osoby):**

| Rola | Odpowiada za |
| --- | --- |
| RF / antena | cantenna, monopol, przeróbka nRF24, izolacja, obrotnica |
| Firmware | ESP-SDR na S3, sterownik nRF24 i serwa, protokół szeregowy |
| DSP | potok Doppler, oddech, SFCW, kalibracja kierunku |
| Integracja / UI | akwizycja na Pi, GUI (spektrogram, PPI), nagrania, prezentacja |

**Faza 0 — przed startem:**

1. Sflashować ESP-SDR na ESP32-S3 przez ESP-WebSDR, sprawdzić widmo 2,4 GHz i spury 2400/2440/2480 MHz.
2. Sprawdzić tryb ciągłego IQ na S3 i mostek do Pythona (esp-sdr-bridge lub rtl\_tcp).
3. Przygotować środowisko na Pi: numpy, scipy, pyqtgraph, pyserial, biblioteka RF24 w Arduino IDE / PlatformIO.
4. Zebrać materiały: puszka Ø 80–90 mm, drut 1,5–2 mm, RG-316/RG-174, gniazda SMA, ferryty, blacha lub laminat, serwo, lutownica do RF.

**Faza 1 (T+0 – T+3) — tor CW:**

1. ESP32-DevKit + nRF24 z antenami PCB: `startConstCarrier` na kanale 83.
2. Odbiór tonu w ESP-WebSDR, potem w ciągłym IQ na Pi: wykres widma, pomiar offsetu i dryfu kwarców.
3. Ustawienie wzmocnienia RX ręcznie, sprawdzenie braku saturacji.

**G1:** stabilny ton 2483 MHz w IQ na Pi, bez saturacji, znany dryf (Hz/min).

**Faza 2 (T+1 – T+8, równolegle) — anteny i mechanika:**

1. Cantenna według wymiarów z sekcji Antena; strojenie długości sondy na maksimum sygnału z beaconu.
2. Przeróbka nRF24 na koncentryk, monopol z przeciwwagą.
3. Montaż quasi-monostatyczny na obrotnicy, ferryt na kablu, pomiar izolacji, dobór mocy TX.

**Faza 3 (T+3 – T+10) — Doppler:**

1. Implementacja `iq_fix`, `doppler_block`, spektrogram na żywo w pyqtgraph.
2. Test na antenach PCB: machanie ręką 1 m od RX.
3. Test na docelowych antenach: osoba idąca 2–8 m, sprawdzenie znaku prędkości.

**G2:** idąca osoba widoczna jako prążek z poprawnym znakiem, duch lustrzany ≥ 20 dB niżej.

**Faza 4 (T+10 – T+16) — skanowanie i PPI:**

1. Serwo: krok 10°, postój 0,5 s, synchronizacja kąta z blokami IQ.
2. Kalibracja charakterystyki cantenny beaconem (drugi nRF24 w CW, 3–5 m).
3. Wykres biegunowy energii Dopplera, dopasowanie charakterystyki do estymacji kierunku.

**G3 (MVP freeze, T+16):** działa spektrogram + PPI; nagrać wideo zapasowe demo.

**Faza 5 (T+14 – T+18) — oddech:** dopasowanie okręgu, faza, wykres przemieszczenia w mm; test z osobą siedzącą 2–4 m przed anteną.

**Faza 6 (T+16 – T+21) — SFCW:**

1. Test przestrajania: czas komendy, czas locka PLL nRF24 i odbiornika ESP.
2. Pełny sweep 2400–2483 MHz, sweep tła, detekcja piku odległości.
3. Weryfikacja metrówką: cel (blacha \~30×30 cm) na 2, 4, 6 m.
4. Fuzja 2D: odległość × kierunek na jednej mapie.

**G4:** błąd odległości ≤ 1 m dla blachy na 2–6 m; inaczej SFCW wypada z demo.

**Faza 7 (T+21 – T+24) — demo:** zamrożenie kodu, próba generalna, slajdy, gotowy plan awaryjny (pasywna mapa RF).

**Sen:** rotacja po 2–3 h od T+10, tak żeby zawsze były przytomne 3 osoby, w tym jedna od DSP.

## Ryzyka i otwarte pytania

Największe ryzyko to nasycenie odbiornika ESP przeciekiem; drugie to niestabilność trybu ciągłego IQ na S3, testowanego dotąd na niewielu płytkach.

| Ryzyko | Skutek | Wczesny test | Plan awaryjny |
| --- | --- | --- | --- |
| Saturacja RX przeciekiem | brak echa, zniekształcenia | G1, pomiar dBFS | niższa moc nRF24, większy odstęp, blacha między antenami |
| Ciągłe IQ na S3 niestabilne | brak Dopplera w Hz | faza 0 | tryb snapshot (16k próbek) tylko do PPI i mapy RF |
| Brak ręcznego wzmocnienia (AGC) | skoki amplitudy, fałszywe prążki | faza 1 | normalizacja przez referencję przecieku |
| Dryf kwarców szybszy niż okno | rozmyty Doppler | G1 (Hz/min) | śledzenie tonu co blok, krótsze okno |
| Niezrównoważenie IQ | duchy przy −f\_d | G2 | kalibracja na tonie przecieku |
| Wielodrogowość w hali | fałszywe kierunki i odległości | faza 4 | odejmowanie tła, demo przy ścianie z absorberem lub w otwartym miejscu |
| Wolne przestrajanie RX w ESP-SDR | sweep SFCW trwa sekundy | faza 6, krok 1 | rzadszy sweep (co 2–4 MHz) albo rezygnacja z SFCW |
| Kabel USB na obrotnicy | zerwanie, zakłócenia | faza 2 | zakres ±90°, ferryt, odciążenie |

**Otwarte pytania do researchu:**

- [ ] Czy ESP-SDR pozwala ustawić stałe wzmocnienie RX (wyłączyć AGC) i jak?
- [ ] Format i protokół strumienia IQ z S3 (bity na próbkę, esp-sdr-bridge vs rtl\_tcp) i jak przestrajać LO z hosta?
- [ ] Ile trwa przestrojenie odbiornika ESP i nRF24 (PLL lock) w praktyce?
- [ ] Maksymalny poziom wejściowy i NF odbiornika ESP32-S3 przy 2,4 GHz?
- [ ] Czy `startConstCarrier` w RF24 pozwala zmieniać kanał bez restartu i jaka jest czystość widmowa nośnej?
- [ ] Dokładny przydział pasma 13 cm w Polsce (zakres, status, moce) i czy licencja kolegi pokrywa planowaną emisję?
- [ ] Liczba osób w zespole i podział ról.

## Prawo, bezpieczeństwo i źródła

EIRP nadajnika to ok. 1,6 mW (0 dBm + 2 dBi), czyli poniżej limitów dla urządzeń krótkiego zasięgu w paśmie ISM 2400–2483,5 MHz; licencja amatorska nie jest do tego potrzebna.

- Limity orientacyjne wg ERC/REC 70-03: ok. 10 mW EIRP dla urządzeń niespecjalizowanych, ok. 25 mW EIRP dla radiolokacji/detekcji ruchu w tym paśmie — do potwierdzenia w aktualnym dokumencie i polskich przepisach.
- Nie nadawać powyżej 2483,5 MHz (koniec ISM); nRF24 technicznie tam sięga.
- Ciągła nośna zakłóca WiFi na sąsiednich kanałach słabiej niż ramki, ale przy demo uprzedzić organizatorów.
- Bezpieczeństwo: moce pomijalne biologicznie; uważać na lutowanie, zasilanie serwa (osobne 5 V, wspólna masa) i ruchomą obrotnicę.

**Źródła:**

- [ESPARGOS esp-sdr — README (tryby, chipy, ciągłe IQ na S3)](https://raw.githubusercontent.com/ESPARGOS/esp-sdr/main/README.md)
- [rtl-sdr.com — ukryte możliwości SDR w ESP32, eSpDR, mostek rtl\_tcp, spury 2400/2440 MHz](https://www.rtl-sdr.com/various-projects-independently-find-hidden/)
- [CNX Software — ESP-SDR i ESP-WebSDR](https://www.cnx-software.com/2026/10/04/esp-sdr-firmware-turns-esp32-into-a-2-4-5-ghz-software-defined-radio-sdr/)
- [esp-sdr-bridge (z2labs) — ciągłe IQ z ESP32-S3](https://github.com/z2labs/esp-sdr-bridge)
- [esp32-sdr-trx (DA2JH) — nadawanie przez ścieżkę ESP](https://github.com/jochenhammes/esp32-sdr-trx)
- [Biblioteka RF24 (startConstCarrier)](https://github.com/nRF24/RF24)
