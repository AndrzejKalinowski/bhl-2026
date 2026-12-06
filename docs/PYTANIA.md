# Pytania do zespołu (zebrane w nocy przez Claude)

Żadne nie blokuje prezentacji: przy każdym jest założenie, które przyjąłem. Popraw, jeśli jest złe; miejsca do zmiany są podane.

1. **Model Raspberry Pi?** Założenie: „Raspberry Pi” bez modelu; pobór mocy ~3–5 W. → `fakty.md`, BOM w `dokumentacja.html`.
2. **Z czego jest reflektor kątowy** (dwie ścianki ~160×130 mm w CAD)? Druk 3D + folia aluminiowa / taśma miedziana / blacha? Założenie: druk 3D pokryty warstwą przewodzącą, opisane jako „do potwierdzenia”. → sekcja „Techniki wytwórcze”.
3. **Gdzie stoją anteny TX i RX** względem reflektora i ekranu? Założenie: antena RX przed reflektorem kątowym, TX odsunięta, między nimi ekran. → schemat elektryczny, opis mechaniki.
4. **Przełożenie obrotnicy**: ile zębów ma wieniec Ø190 mm? Firmware ma jeszcze `GEAR_RATIO = 1.0`. Założenie: nie podaję liczby, piszę „zębnik 16 z + wieniec wewnętrzny”.
5. **Części drukowane:** materiał (PLA/PETG?), drukarka, czas druku? Założenie: druk 3D FDM z PLA.
6. **Eksport CAD:** pliki STEP mają każdą część w osobnym układzie, więc złożenie się „rozsypuje”. Najlepiej dorzućcie 2–3 zrzuty ekranu złożenia z Onshape (izometria, bok, widok rozstrzelony) do `docs/cad/` i podmieńcie rysunek „cad_zlozenie_izo.png”. Nazwy części nadałem po geometrii (w `render_cad.py`, słownik `NAMES`).
7. **Czy SFCW (pomiar odległości) był sprawdzany metrówką?** Jaki błąd? Założenie: „zaimplementowane, dokładność do potwierdzenia”.
8. **Czy obrotnica była już zintegrowana z radarem** (mapa energii w funkcji kąta)? Założenie: firmware i klient gotowe, mapa kierunkowa w toku.
9. **Lokalizator (GPS + IMU) jest na radarze czy osobno?** Założenie: osobny moduł, który da się zamontować na radarze (opisany jako kompensacja ruchu własnego / geotag).
10. **Zasilanie silnika (napięcie zasilacza L298N)** i czy ktoś mierzył pobór prądu całości? Założenie: szacunki w `fakty.md`.
11. **Skład zespołu na slajd**: z commitów wynikają Andrzej Kalinowski, Mikołaj Szmigielski, Michał Kowalski, Jerzy Rudolf. Wpisałem te cztery imiona i nazwiska; popraw role.
12. **Zdjęcia/filmy z demo:** potrzebne do slajdów „Demo” i „Prototyp” (lista ujęć w `RAPORT.md`).
13. **Czy K = 52 dB zmierzono już z półką z ekranem między TX a RX?** W CAD półka Ø84 mm z ekranem oddziela antenę nadawczą (góra) od odbiorczej (połowa wysokości), a w dokumentacji „ekran między antenami” (K = 61 dB) wciąż figuruje jako wariant rozwojowy. Założenie: pomiar 5.12 był bez ekranu. Jeśli był z ekranem, trzeba przesunąć warianty w `parametry.json` i poprawić sekcję 7 dokumentacji oraz slajdy `liczby`/`zasieg`.
14. ~~Zdjęcia okablowania~~: dostałem, są w `docs/zdjecia/` i w dokumentacji (sekcje 4 i 5). Do sprawdzenia: czy oba pomarańczowe kable to USB z Raspberry Pi (nadajnik nad ekranem, odbiornik pod ekranem) i czy wysokość z anteną to ~45 cm.
