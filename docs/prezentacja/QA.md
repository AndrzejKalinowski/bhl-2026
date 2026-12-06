# Pytania jury: krótkie, uczciwe odpowiedzi

Liczby z `docs/fakty.md`, źródła z `docs/research.md`.

1. **Jak wykryjecie drona, skoro zasięg to kilka metrów?**
   Dziś nie obiecujemy wykrywania dronów w terenie. Model skalibrowany na człowieku daje dla małego drona ~2,5 m dziś, ~4 m po ekranie i ~10 m z reflektorami narożnymi. Do kilkudziesięciu metrów trzeba ok. +40 dB izolacji i zysku anten. Pokazujemy zasadę działania i tor rozwoju: sieć tanich węzłów, jak ukraińska sieć Sky Fortress (~10 000 czujników po ~500 USD).

2. **Czym to się różni od czujnika PIR albo gotowego radaru mmWave 24/60 GHz?**
   PIR widzi tylko ciepło w ruchu i nie przechodzi przez przeszkody. mmWave gorzej przechodzi przez gruz i przegrody. My mamy pełne surowe dane: spektrogram, znak prędkości, fazę (oddech) i tryb odległości. Moduły są ogólnodostępne, a całość działa bez chmury.

3. **Czy nadawanie na 2,4 GHz jest legalne?**
   Tak. Pasmo ISM 2400–2483,5 MHz, nadajemy na 2483 MHz z mocą −18 dBm (EIRP < 2 mW). Limit dla urządzeń wykrywania ruchu wg CEPT ERC/REC 70-03 to 25 mW e.i.r.p. Firmware nie pozwala wyjść powyżej kanału 83.

4. **Co z zakłóceniami od Wi-Fi?**
   2483 MHz leży powyżej kanałów Wi-Fi. Przetwarzanie jest wąskopasmowe (pojedyncze herce po decymacji do 500 S/s), więc ramki Wi-Fi to rozproszony szum. Zakłócenia własne ESP (2400/2440/2480 MHz) omijamy w trybie odległości.

5. **Ile to pobiera prądu i jak długo działa?**
   Szacunek: radar bez obrotnicy ~4–7 W, czyli ~8–12 h z powerbanku 20 000 mAh. Nie zmierzyliśmy tego jeszcze watomierzem. Obrotnicę można wyłączyć albo skanować okresowo.

6. **Co, jeśli strażak trzyma radar w ręce i się rusza?**
   Radar Dopplera widzi ruch własny jako ruch całej sceny. Mamy moduł z IMU MPU6050: w wersji ręcznej wynik pokazuje się tylko wtedy, gdy urządzenie stoi, a docelowo IMU kompensuje ruch. Najprostszy scenariusz: położyć radar w progu pokoju.

7. **Czy widzicie przez ściany?**
   2,4 GHz przechodzi przez dym, płyty, drewno i cienkie przegrody, a beton i metal mocno tłumią. Pomiaru przez ścianę jeszcze nie robiliśmy. To następny test, ważny dla scenariusza z gruzami.

8. **Ile osób rozróżniacie?**
   Doppler rozdziela cele o różnych prędkościach. Pełne rozdzielanie wielu osób (odległość + kąt) jest w planie. Dziś to detektor obecności, ruchu i oddechu.

9. **Jak mierzycie odległość, skoro to radar CW?**
   Przemiatamy częstotliwość nadajnika po kanałach 2401–2483 MHz (SFCW). Echo z opóźnieniem τ moduluje moc tonu w funkcji częstotliwości, a FFT po kanałach daje profil odległości. Rozdzielczość to c/2B ≈ 1,8 m. Cel musi stać kilka sekund.

10. **Skąd wiecie, że zasięg to 5 m, a nie np. 3 m?**
    To obserwacja z testów: idący człowiek znikał na spektrogramie około 5 m. Z niej skalibrowaliśmy stałą K = 52 dB w równaniu radarowym. Błąd ±3 dB to ±20% zasięgu. Reszta liczb (ekran, reflektory, drony) wynika z tego modelu i tak ją oznaczamy.

11. **Dlaczego nie zwiększycie mocy?**
    Zasięg ogranicza szum fazy, który przechodzi razem z przeciekiem z nadajnika do odbiornika. Większa moc podnosi i echo, i szum. Pomaga izolacja anten i ich zysk, a przy okazji zostajemy w limicie mocy i oszczędzamy baterię.

12. **Gdzie tu są dwa czujniki i element wykonawczy?**
    Czujniki: odbiornik radarowy (ESP32-S3 SDR), kontaktron pozycji zerowej, IMU MPU6050 i GPS. Element wykonawczy: silnik krokowy obrotnicy na L298N. Komunikacja bezprzewodowa: Wi-Fi do podglądu i nadajnik nRF24.

13. **Ile kosztuje i czy da się to produkować?**
    Części ~800 zł (szacunek). Najdroższy jest Raspberry Pi. Docelowo jedna płytka z ESP32-S3 + nRF24 + mikrokomputer, części drukowane, a koszt jednostki niższy.

14. **Czy jest obowiązek ochrony imprez masowych przed dronami?**
    W Polsce nie. Ustawa o bezpieczeństwie imprez masowych nie wspomina o dronach. Służby (Policja, SOP, SG i inne) mogą jednak neutralizować drona zakłócającego imprezę (Prawo lotnicze, art. 156ze). Żeby zareagować, trzeba go najpierw wykryć.

15. **Co najbardziej zaskoczyło was technicznie?**
    Że przeciek, czyli wróg każdego radaru CW, okazał się najlepszym wzorcem fazy. Pętla PLL na przecieku kasuje dryf i szum fazy tanich kwarców obu modułów.
