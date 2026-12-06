# Co rozwiązuje nasz radar: zastosowania, dowody zapotrzebowania, narracja

Dokument wewnętrzny zespołu Rabyte. Cel: wybrać narrację na pitch i mieć odpowiedzi na pytania jury.
Liczby radaru pochodzą z `fakty.md`, źródła rynkowe i incydenty z `research.md` (pełne linki tam).

## Rekomendacja w skrócie

**Główna narracja: „Tani radar, który widzi ludzi tam, gdzie oczy i kamery są ślepe, i działa, gdy nie ma prądu ani sieci”.**
Główny scenariusz na pitch to **ratownik w strefie zero** (dym, gruz, ciemność): szukanie ruchu i oddechu.
Pasuje 1:1 do jednej z proponowanych ścieżek zadania HW („Sprzętowy asystent ratownika w strefie zero”) i do tematu BHL (kryzys).
Drugi filar: **schron / punkt ewakuacyjny w blackoucie**, czyli strażnik obwodowy i bezkontaktowy monitoring oddechu.
**Drony** pokazujemy jako trzeci scenariusz i jako rynek, z uczciwym „dziś metry, ścieżka do kilkudziesięciu metrów”. To mocny hak emocjonalny (wrzesień 2025 nad Polską), ale nasz zasięg jest dziś za mały, żeby był głównym obiecanym zastosowaniem.

Hasło przewodnie: **jedno tanie urządzenie, wiele kryzysów**, czyli ten sam sprzęt i inny tryb pracy.

## Co umiemy dziś (krótko, z `fakty.md`)

- Idący człowiek ~5 m (zmierzone), po ekranie ~8 m (model), z reflektorami narożnymi ~20 m (plan).
- Oddech osoby nieruchomej 2–3 m (zmierzone, ~16 s uśredniania, osoba i radar nieruchome).
- Znak ruchu: zbliża się / oddala. Prędkość 0,24–3,6 m/s, opóźnienie ~0,24 s.
- Zgrubna odległość SFCW (rozdzielczość ~1,8 m), obrotnica 360° do kierunku.
- Bez internetu, bez GSM, bez GPS, z powerbanku; interfejs w przeglądarce telefonu.
- Koszt części ~800 zł (szacunek).

Kluczowe zdanie fizyczne na pytania: **zasięg ogranicza izolacja i zysk anten, nie moc**. Każde +10 dB daje ×1,78 zasięgu. Dlatego droga do większego zasięgu to anteny i reflektory, a nie mocniejszy nadajnik (i dobrze, bo limit to 25 mW e.i.r.p.).

## Mapa zastosowań

Ocena 1–5: **W** = wpływ / wartość dla ludzi, **D** = wykonalność z naszym sprzętem dziś, **K** = pasowanie do kryteriów BHL.

| # | Zastosowanie | Dlaczego radar | Co umiemy dziś | Czego brakuje | W | D | K |
|---|---|---|---|---|---|---|---|
| 1 | Ratownik w zadymionym pomieszczeniu | dym i ciemność nie tłumią 2,4 GHz; kamera termowizyjna gubi ofiary przy wodzie i wysokiej temperaturze (NIST) | ruch do ~5 m, oddech 2–3 m, znak ruchu | wersja ręczna: IMU do bramkowania ruchu własnego, alarm dźwiękowy/wibracja | 5 | 4 | 5 |
| 2 | Żywi pod gruzami (zawalenie, trzęsienie ziemi) | fala przechodzi przez gruz i cienkie przegrody, radar wykrywa oddech (FINDER, Nepal 2015) | oddech w wolnej przestrzeni 2–3 m | test przez przegrody (cegła, beton), dłuższe uśrednianie, mniejsze martwe strefy co 1,5 cm | 5 | 3 | 5 |
| 3 | Strażnik obwodowy schronu / obozu w blackoucie | działa w ciemności, mgle, dymie; nie nagrywa obrazu, więc nie narusza prywatności | wykrycie wejścia człowieka do ~5–8 m, kierunek z obrotnicą | alarm lokalny bez ekranu, praca ciągła z akumulatora | 4 | 4 | 5 |
| 4 | Bezkontaktowy monitoring oddechu (punkt medyczny, schron) | nie trzeba niczego przyklejać do pacjenta, działa w ciemności | oddech 2–3 m przy nieruchomej osobie | alarm bezdechu, test z kilkoma osobami w pomieszczeniu | 4 | 3 | 4 |
| 5 | Alarm bezruchu ratownika (ze strony lokalizatora) | IMU na ratowniku wykrywa brak ruchu; radar potwierdza oddech | IMU + GPS + log CSV (lokalizator) | logika „man down” i alarm | 4 | 4 | 4 |
| 6 | Wykrywanie dronów nad schronem / akcją ratowniczą | drony przeszkadzają akcjom (Super Scooper LA 2025, strefy zakazu podczas powodzi 2024) i bywają zagrożeniem | z modelu: mały dron ~2,5–4 m, większy ~4–7 m | +40 dB do zasięgu ~50 m (anteny, izolacja), tor mikro-Dopplera wirników, sieć węzłów | 4 | 2 | 4 |
| 7 | Pasywny nasłuch 2,4 GHz (bez nadawania) | sterowanie wielu dronów i nadajników leży w 2,4 GHz; nasz odbiornik SDR to słyszy | odbiornik SDR działa; kierunek z obrotnicy | tryb „mapa źródeł RF” w podglądzie | 3 | 3 | 3 |
| 8 | Liczenie osób / wykrycie, czy ktoś został w budynku przy ewakuacji | szybki skan pomieszczenia bez wchodzenia | ruch tak, liczenie nie | rozdzielanie wielu celów (odległość + kąt) | 3 | 2 | 4 |
| 9 | Drgania konstrukcji po wstrząsie | faza echa mierzy przemieszczenia rzędu milimetrów | kanał fazy istnieje | kalibracja, odróżnienie od ruchu ludzi | 3 | 2 | 3 |

Czego **nie obiecujemy**: śledzenia wielu celów, obrazu sylwetki, pracy na setki metrów, rozpoznania drona od ptaka (to dopiero roadmapa z mikro-Dopplerem).

## Scenariusze kryzysowe na pitch (gotowe do opowiedzenia)

1. **Blackout + pożar w bloku.** Nie działa sieć komórkowa (jak w Hiszpanii 28.04.2025, gdzie ponad połowa użytkowników w dużej części kraju straciła zasięg). Strażak wchodzi w dym, kładzie radar w progu pokoju: „ruch: 0, oddech: TAK, ~2 m”. Wie, że ktoś leży nieprzytomny, zanim go zobaczy.
2. **Powódź, ewakuacja.** Jak we wrześniu 2024 w Kotlinie Kłodzkiej: prawie połowa stacji BTS nie działała, ~71 tys. odbiorców bez prądu. Punkt ewakuacyjny na powerbanku: radar pilnuje wejścia w nocy i monitoruje oddech śpiących chorych bez przyklejania czujników.
3. **Zawalenie budynku.** Ratownicy mają jeden drogi radar ratowniczy (26–60 tys. USD) na całą akcję. Za cenę jednego takiego urządzenia można mieć dziesiątki naszych węzłów rozstawionych przy każdym rumowisku na wstępne sprawdzenie.
4. **Dron nad akcją ratowniczą lub schronem.** Jak 9.01.2025 w Los Angeles, gdzie dron wyłączył samolot gaśniczy na 5 dni. Sieć tanich węzłów ostrzega lokalnie, bez internetu. To kierunek rozwoju, a nie obecna wersja.

## Dowody zapotrzebowania (wybór; pełne źródła w `research.md`)

**Drony jako zagrożenie i asymetria kosztów**
- 9/10 IX 2025: 19 naruszeń polskiej przestrzeni, szczątki 16 dronów w 5 województwach, art. 4 NATO (8. raz w historii Sojuszu). Drony-wabiki Gerbera ~10 tys. USD/szt., zestrzeliwane pociskami AIM-120 za ~1,5–2 mln USD/szt.
- Ukraina: sieć akustyczna Sky Fortress, ~9 500–14 000 czujników po ~400–500 USD, cała sieć < 5 mln USD. **Tanie rozproszone sensory to model, który działa w praktyce.**
- UE: European Drone Defence Initiative („ściana dronów”) ma być gotowa do końca 2027: sieć sensorów + zakłócanie + uzbrojenie. Polska: system SAN, ~15 mld zł, 18 baterii (umowa I 2026).
- Lotniska jesienią 2025: Kopenhaga (~4 h, ~20 000 pasażerów), Oslo, Aalborg, Monachium (~9 500 pasażerów w 2 noce), Bruksela (pierwsze zamknięcie w historii z powodu dronów) i Liège.

**Drony a imprezy masowe i regulacje (uczciwie)**
- NFL: 2 845 wtargnięć dronów nad stadiony w sezonie 2023 (w 2017 ok. tuzin). Euro 2024: nielegalne loty na wszystkich arenach, w NRW ~86 interwencji policji.
- **W Polsce nie ma obowiązku ochrony antydronowej imprez masowych.** Ustawa o bezpieczeństwie imprez masowych (Dz.U. 2023 poz. 616) w ogóle nie wspomina o dronach. Istnieją natomiast:
  - uprawnienie służb (Policja, SOP, SG i inne) do neutralizacji drona zakłócającego imprezę masową (Prawo lotnicze, art. 156ze),
  - zakaz lotów nad zgromadzeniami dla pilota (rozporządzenie UE 2019/947),
  - strefy geograficzne PAŻP, także czasowe (powódź 2024, 11 listopada).
- **Jak to mówić:** nie „regulacja wymaga”, tylko „służby mają prawo neutralizować drony, ale żeby zareagować, ktoś musi je najpierw wykryć; organizator ma obowiązek zapewnić bezpieczeństwo i łączność, a o dronach przepisy milczą”. Trend legislacyjny idzie w stronę wykrywania (EDDI, SAN, budżety na MŚ 2026: 500 mln USD w USA).

**Kryzys bez prądu i łączności**
- Blackout iberyjski 28.04.2025: 15 GW (~60% zapotrzebowania Hiszpanii) zniknęło w 5 s; ~60 mln osób bez prądu do 16 h (omówienia prasowe raportu ENTSO-E); ponad połowa użytkowników sieci komórkowych w dużej części Hiszpanii bez zasięgu (GSMA).
- Powódź IX 2024: 9 ofiar, prawie połowa stacji bazowych w Kotlinie Kłodzkiej nie działała, ~71 tys. odbiorców bez prądu, ponad 10 000 interwencji straży w jeden dzień.

**Ratownicy i poszukiwania**
- NIOSH: w latach 1997–2001 co najmniej 20 strażaków w USA zginęło po zgubieniu się lub utracie orientacji w płonącym budynku.
- Kamera termowizyjna nie widzi przez beton, mur ani szkło; woda i wysoka temperatura utrudniają odróżnienie ofiar (NIST TN 1499).
- FINDER (NASA JPL + DHS): radar wykrywający oddech i bicie serca pomógł uratować 4 osoby spod ~3 m gruzu w Nepalu (2015); używany też w Turcji (2023).
- Ceny: FINDER MK4 ~26 000 USD, radary Tempest ~40–60 tys. USD, kamera termowizyjna dla straży ~5–10 tys. USD. **Nasz radar: ~800 zł części**, czyli kilkadziesiąt razy taniej. Uwaga: to nie jest porównanie osiągów 1:1 (patrz niżej).

## Mocne i słabe strony

**Mocne**
- Działa: jest zmierzony zasięg, oddech, podgląd na żywo, nie tylko slajdy.
- Tani i z ogólnodostępnych modułów, więc można zbudować wiele węzłów i naprawiać je w terenie.
- Off-grid z definicji: zero chmury, zasilanie USB, interfejs w telefonie.
- Uczciwy model fizyczny zasięgu skalibrowany pomiarem: wiemy, co i o ile poprawić.
- Sprytna fizyka: przeciek, który zwykle psuje radary CW, jest u nas referencją fazy, co kasuje dryf tanich kwarców.

**Słabe (i co odpowiadamy)**
- *Zasięg kilka metrów.* To zasięg pokoju, korytarza i wejścia do schronu, czyli dokładnie skala, w której pracuje ratownik. Dalszy zasięg daje izolacja i anteny, policzone: +16 dB z reflektorów narożnych to ×2,5.
- *Prototyp na stole, kable USB.* Architektura jest modułowa; następny krok to jedna płytka i obudowa.
- *Brak rozdzielania wielu osób.* Doppler rozróżnia prędkości; SFCW i obrotnica dają odległość i kąt. Rozdzielanie celów jest w planie.
- *Drony dziś za blisko.* Tak, to kierunek. Pokazujemy tor do celu i fakt, że model zasięgu jest zweryfikowany na człowieku.
- *2,4 GHz jest zatłoczone (Wi-Fi).* Nadajemy na 2483 MHz, powyżej kanałów Wi-Fi, a przetwarzanie jest wąskopasmowe (Hz), więc ramki Wi-Fi to szum szerokopasmowy rozproszony w tle.

## Odpowiedzi na typowe zarzuty (skrót; pełna lista w `prezentacja/QA.md`)

- **„Czemu nie kamera termowizyjna?”** Termowizja nie widzi przez ścianę, szkło i parę wodną, kosztuje 5–10 tys. USD i nie daje oddechu ani prędkości. Radar ją uzupełnia.
- **„Czemu nie gotowy czujnik mmWave 24/60 GHz?”** Wyższe pasma gorzej przechodzą przez przeszkody i gruz. Nasz radar daje pełne surowe dane (spektrogram, faza, odległość), a nie tylko „jest / nie ma”.
- **„Czy to legalne?”** Pasmo ISM 2400–2483,5 MHz, < 2 mW EIRP przy limicie 25 mW dla urządzeń wykrywania ruchu (CEPT ERC/REC 70-03); firmware blokuje kanały powyżej 2483 MHz.
