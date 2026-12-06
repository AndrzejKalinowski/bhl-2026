# Rabyte: radar 2,4 GHz (Best Hacking League 2026, kategoria Hardware)

Tani, autonomiczny radar Dopplerowski z części za ~800 zł: widzi ruch, kierunek ruchu, oddech i zgrubną odległość
przez dym i ciemność, bez internetu i sieci 230 V. Nadajnik nRF24L01+ (ciągła nośna 2483 MHz), odbiornik SDR na
ESP32-S3, przetwarzanie i interfejs WWW na Raspberry Pi 4B, kierunek ustawia obrotnica z reflektorem kątowym.

**Dokumentacja techniczna:** [`docs/Rabyte_dokumentacja_techniczna.pdf`](docs/Rabyte_dokumentacja_techniczna.pdf)
(źródło: `docs/dokumentacja.html`). Prezentacja: `docs/prezentacja/`. Opis katalogu `docs/`: [`docs/README.md`](docs/README.md).

## Zasada działania
Nadajnik emituje falę ciągłą. Echo od poruszającego się celu jest przesunięte o 2v/λ (16,6 Hz na 1 m/s). Odbiornik
przesyła próbki IQ po USB do Raspberry Pi, które usuwa przeciek i nieruchome odbicia i rysuje spektrogram Dopplera.
Zasięg ogranicza izolacja anten i szum fazy oscylatorów, a nie moc (idący człowiek ~5 m, po ekranie ~8 m, oddech 2–3 m).

## Tryby pracy (jedna strona, cztery zakładki)
| Zakładka | Co robi |
|---|---|
| Doppler | spektrogram, zbliża się / oddala, suwaki ustawień, kierunek reflektora |
| Odległość | przemiatanie 2401–2483 MHz (SFCW), profil odległości względem tła, kalibracja |
| Skan | obrót reflektora w kółko, wykres biegunowy energii ruchu |
| Oddech | tempo oddechu, alarm bezdechu, szacunek ruchu klatki z amplitudy przecieku |

## Uruchomienie
Po włączeniu Raspberry Pi usługa `radar` startuje sama. Otwórz **http://rabyte-bhl.local:8080** (albo adres IP Pi).
Instalacja autostartu (raz, na Pi): `sudo bash deploy/install_autostart.sh`.
Sterowanie: `sudo systemctl restart|stop|start radar`, logi: `journalctl -u radar -f`.
Ręcznie: `python3 radar_live.py --gain 10`. Przygotowanie świeżego Pi: `setup_pi.sh`.

## Struktura repozytorium
| Ścieżka | Zawartość |
|---|---|
| `radar_live.py`, `radar_live.html` | serwer, sterowanie sprzętem i interfejs (zakładki, suwaki) |
| `radar_dsp.py` | tor Dopplera: korekcja IQ, mieszacz śledzący, decymacja, PLL, MTI |
| `range_sfcw.py` | pomiar odległości przemiataniem częstotliwości |
| `breath.py` | wykrywanie oddechu z amplitudy |
| `rtltcp.py`, `phase0_check.py`, `record.py`, `doppler_view.py` | klient rtl_tcp, testy toru, nagrania, spektrogramy offline |
| `tx.py`, `radar_up.sh`, `radar_down.sh` | ręczne sterowanie nadajnikiem i mostkiem (bez usługi) |
| `obrotnica/obrotnica.ino`, `obrotnica.py`, `obrotnica_term.py` | firmware Pico W (L298N + kontaktron), klient i sterowanie z terminala |
| `esp-nosna/main/main.ino` | firmware nadajnika (XIAO ESP32-C3 + nRF24L01+) |
| `lokalizator/` | osobny moduł: Pico W + GPS + IMU (PlatformIO) |
| `deploy/` | usługa systemd i skrypt instalacji autostartu |
| `docs/` | dokumentacja, schematy, CAD, zdjęcia, prezentacja |

## Zasilanie
Dwa obwody z baterii: 2× 18650 → step-down → USB-C do Pi (Pi zasila resztę po USB), osobno 8× AA do silnika obrotnicy
(L298N). Silnik dostaje prąd tylko w ruchu (`HOLD 0`). Schemat: `docs/rysunki/schemat_zasilania_jasny.png`.

## Pinout
Numery pinów są w nagłówkach firmware oraz na schemacie `docs/rysunki/schemat_elektryczny_jasny.png`.
