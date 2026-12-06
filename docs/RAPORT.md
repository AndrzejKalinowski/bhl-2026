# Raport z nocnej pracy (Claude, 6.12.2026, ~7:00–7:20)

## Gotowe

| Produkt | Gdzie |
|---|---|
| Dokumentacja techniczna dla jury, wersja web | https://claude.ai/artifact/MoRWutA1H2XPHoASzf8Bga |
| Dokumentacja techniczna, PDF do maila (10 stron) | `docs/Rabyte_dokumentacja_techniczna.pdf` |
| Prezentacja (13 slajdów, notatki prelegenta z czasami, ~8 min) | https://claude.ai/artifact/Qu3DmFX9X3Smyf2KayjkD3 |
| Prezentacja, zapasowy PDF offline | `docs/prezentacja/Rabyte_prezentacja.pdf` |
| Pytania jury z odpowiedziami | `docs/prezentacja/QA.md` |
| Dokument wewnętrzny o zastosowaniach | https://claude.ai/artifact/8n6UrMyLHh2XLTYqrxUt9J oraz `docs/zastosowania.md` |
| Research ze źródłami | `docs/research.md` |
| Karta faktów, parametry, skrypty rysunków | `docs/fakty.md`, `docs/parametry.json`, `docs/gen_*.py`, `docs/render_cad.py` |

**Wszystkie trzy linki są prywatne.** Przed wysłaniem maila otwórz prezentację (i ewentualnie dokumentację) na claude.ai i udostępnij ją przyciskiem Share (link publiczny). Nie mogę tego zrobić za was. Prezentację można też pobrać z claude.ai jako PDF lub PPTX.

## Do uzupełnienia przed 12:00

1. **Zdjęcie/film demo** na slajd „Demo” (pusta ramka po lewej). Najlepiej zrzut `radar_live` z prążkiem idącej osoby i kanałem oddechu, albo krótki film.
2. **Zdjęcie prototypu** na slajd „Rozwiązanie” (teraz jest tam render CAD) i ewentualnie do dokumentacji (sekcja 4).
3. **Zrzuty złożenia z Onshape** (izometria, bok). Eksport STEP rozsypał złożenie, więc mój widok poglądowy jest orientacyjny.
4. **Pytania z `docs/PYTANIA.md`**: model Pi, materiał reflektora, położenie anten, przełożenie, druk 3D, czy SFCW mierzony metrówką. Jeśli odpowiedź różni się od mojego założenia, popraw dokumentację (miejsca podane w pytaniach).
5. **Skład zespołu i role** na slajdach „cover” i „zespol”: wpisałem 4 nazwiska z commitów.

### Lista zdjęć do zrobienia
- Radar w całości, 3/4 z przodu, na neutralnym tle (slajd „Rozwiązanie”, dokumentacja rys. 4).
- Zbliżenie elektroniki: ESP32-S3, XIAO + nRF24, Pico + L298N (dokumentacja, sekcja 5).
- Reflektor na obrotnicy z widocznym zębnikiem i wieńcem (dokumentacja, sekcja 4).
- Ekran telefonu z podglądem radaru podczas testu (slajd „Demo”).
- Zespół przy stanowisku (slajd „zespol”, opcjonalnie).

## Decyzje podjęte bez pytania

- Główna narracja: **ratownik w strefie zero** (dym, gruz), bo pasuje 1:1 do ścieżki zadania HW i do tematu kryzysu. Drony jako trzeci scenariusz i kierunek rozwoju, uczciwie z zasięgiem z modelu (wyjaśnienie w `zastosowania.md`).
- Zasięgi dla ekranu, reflektorów i dronów to **model** (K = 61 / 77 dB, σ drona z literatury), wszędzie oznaczony.
- Pobór mocy, czas pracy na powerbanku i ceny BOM to **szacunki**, tak oznaczone.
- Nazwy części CAD nadałem po geometrii: „reflektor kątowy 90°”, „wieniec zębaty wewnętrzny”, „silnik NEMA17” (słownik `NAMES` w `render_cad.py`).
- Szerokość wiązki ~55° na mapie zasięgu to założenie ze specyfikacji (cantenna).
- Wygląd: granat + magenta, Red Hat Display/Text, spójny z artefaktem „Osiągi radaru”.
- Nie robiłem schematów w KiCadzie (zgodnie z prośbą). Schemat elektryczny jest generowany skryptem z pinów w firmware.
- Plik `docs/cad/Assembly_main.zip` nie trafił do repo, bo to duplikat folderu `Assembly_main`.

## Czego nie udało się potwierdzić (z researchu)

- Ostateczna liczba zestrzelonych dronów 10.09.2025 (źródła sprzeczne). W decku używam tylko „19 naruszeń”.
- Polskie statystyki KG PSP o zgonach strażaków w dymie: brak. Używam danych NIOSH (USA).
- Wartości limitów mocy z polskiego rozporządzenia (Dz.U. 2022 poz. 567): podaję limity CEPT 70-03.
- „60 mln osób / 16 h” w Hiszpanii pochodzi z omówień prasowych raportu ENTSO-E. W decku używam liczby z transkryptu premiera (15 GW w 5 s) i z GSMA.

## Szkic maila (NIE wysłany)

**Do:** cyprian.romanowski@best.pw.edu.pl
**Temat:** [BHL][HW][Rabyte]

> Dzień dobry,
>
> w załączniku przesyłamy dokumentację techniczną projektu drużyny Rabyte: „Radar 2,4 GHz, który widzi ruch i oddech przez dym i ciemność”.
>
> Link do prezentacji: https://claude.ai/artifact/Qu3DmFX9X3Smyf2KayjkD3
> Wersja web dokumentacji: https://claude.ai/artifact/MoRWutA1H2XPHoASzf8Bga
>
> Pozdrawiamy,
> drużyna Rabyte (Andrzej Kalinowski, Mikołaj Szmigielski, Michał Kowalski, Jerzy Rudolf)

Załącznik: `docs/Rabyte_dokumentacja_techniczna.pdf`. Przed wysłaniem udostępnij linki publicznie (patrz wyżej).
