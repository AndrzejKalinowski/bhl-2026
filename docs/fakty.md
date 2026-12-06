# Karta faktów: radar 2,4 GHz (Rabyte, BHL 2026)

Jedno źródło liczb dla dokumentacji, prezentacji i dokumentu o zastosowaniach. Statusy:
**ZMIERZONE** (pomiar lub obserwacja zespołu), **Z MODELU** (równanie radarowe skalibrowane pomiarem),
**SZACUNEK** (nikt nie mierzył), **PLAN** (jeszcze nie istnieje). Parametry wykresów: `parametry.json`.

## Sprzęt (stan z kodu, 6.12.2026 rano)

| Parametr | Wartość | Status | Źródło |
|---|---|---|---|
| Nadajnik | nRF24L01+ na XIAO ESP32-C3, ciągła nośna (CW) | ZMIERZONE (działa) | `esp-nosna/main/main.ino`, commit 37d37d1 |
| Częstotliwość | 2483 MHz (kanał 83), λ = 12,08 cm | ZMIERZONE | `main.ino`, `radar_live.py` |
| Moc nadajnika | −18 dBm domyślnie (do wyboru −18/−12/−6/0 dBm) | ZMIERZONE | `main.ino` |
| EIRP | < 2 mW (0 dBm + ~2 dBi w najgorszym razie) | Z MODELU | specyfikacja |
| Odbiornik | ESP32-S3 z firmware ESP-SDR, IQ 250 kS/s, 8 bit, USB | ZMIERZONE | `radar_live.py`, artefakt osiągów |
| Komputer | Raspberry Pi (model do potwierdzenia), Python + NumPy | ZMIERZONE | `setup_pi.sh` |
| Obrotnica | Pico W + L298N + silnik krokowy 1,8° + kontaktron (zero) | ZMIERZONE (firmware) | `obrotnica/obrotnica.ino` |
| Napęd obrotnicy | zębnik 16 z (moduł ≈ 2) + wieniec zębaty wewnętrzny Ø190 mm | Z CAD | `docs/cad` |
| Zakres obrotu | programowo −720…+720°, prędkość 60°/s, przysp. 120°/s² | ZMIERZONE (firmware) | `obrotnica.ino` |
| Lokalizator | Pico W + GPS GY-GPS6MU2 + IMU MPU6050, strona WWW, log CSV | ZMIERZONE (firmware) | `lokalizator/src/main.cpp` |
| Reflektor | reflektor kątowy 90° (dwie ścianki ~160×130 mm) na obrotnicy | Z CAD (materiał do potwierdzenia) | `docs/cad` |

## Osiągi

| Parametr | Wartość | Status | Źródło |
|---|---|---|---|
| Idący człowiek (σ ≈ 1 m²) | ~5 m | ZMIERZONE | artefakt „Osiągi radaru”, kalibracja 5.12.2026 |
| Idący człowiek po ekranie TX–RX | ~8 m | Z MODELU (K = 61 dB) | artefakt |
| Idący człowiek z reflektorami 2×8 dBi | ~20 m | Z MODELU (K = 77 dB) — PLAN | `gen_wykresy.py` |
| Ruch dłoni (σ ≈ 0,015 m²) | ~1,7 m dziś, ~2,9 m po ekranie | Z MODELU | `gen_wykresy.py` |
| Mały dron (σ ≈ 0,01 m²), szybki ruch | ~2,5 m dziś, ~4 m po ekranie, ~10 m roadmapa | Z MODELU | `gen_wykresy.py` |
| Dron σ ≈ 0,1 m² | ~4,4 m dziś, ~7 m po ekranie, ~18 m roadmapa | Z MODELU | `gen_wykresy.py` |
| Oddech osoby nieruchomej | 2–3 m (kanał amplitudy, ~16 s uśredniania) | ZMIERZONE | artefakt |
| Prędkości w podglądzie | 0,24–3,6 m/s (teoretycznie do ~9 m/s) | ZMIERZONE / Z MODELU | artefakt, `--fmax` |
| Rozdzielczość prędkości | 0,24 m/s (okno 0,26 s); 0,12 m/s przy oknie 0,51 s | Z MODELU | artefakt |
| Opóźnienie obrazu | ~240 ms | ZMIERZONE | artefakt |
| Kierunek ruchu | zbliża się / oddala (znak Dopplera), lustro −21 dB | ZMIERZONE | artefakt |
| Odległość (SFCW) | przemiatanie 2401–2483 MHz, rozdzielczość ~1,8 m, zakres profilu 1–15 m | zaimplementowane; dokładność DO POTWIERDZENIA | `range_sfcw.py`, commity 9da58a3…d79f093 |
| Kierunek przestrzenny | obrót reflektora, pomiar na postoju | firmware gotowy; integracja z mapą DO POTWIERDZENIA | `obrotnica.py` |
| Doppler 1 m/s | 16,6 Hz | fizyka | f = 2v/λ |
| Model echa | E = K − 51,3 + 10·log σ − 40·log R [dBc] | Z MODELU | artefakt |
| Ograniczenie zasięgu | szum fazy przecieku; zasięg rośnie z izolacją i zyskiem anten, nie z mocą | Z MODELU + pomiar szumu 5.12 | artefakt |

## Energia i koszt

| Parametr | Wartość | Status |
|---|---|---|
| Pobór mocy radaru (Pi + ESP32-S3 + XIAO + nRF24) | ~4–7 W | SZACUNEK |
| Obrotnica w ruchu / na postoju | +3–8 W / +1–4 W (zależy od zasilania L298N) | SZACUNEK |
| Lokalizator (Pico W + GPS + IMU) | ~0,5 W | SZACUNEK |
| Czas pracy z powerbanku 20 000 mAh (74 Wh), bez obrotnicy | ~8–12 h | SZACUNEK |
| Koszt części | ~700–900 zł | SZACUNEK (ceny detaliczne) |
