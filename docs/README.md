# docs/: dokumentacja, prezentacja i materiały na BHL 2026 (Rabyte)

| Plik | Co to jest |
|---|---|
| `Rabyte_dokumentacja_techniczna.pdf` | dokumentacja techniczna dla jury (do maila) |
| `dokumentacja.html` | źródło dokumentacji (z niego powstaje PDF i wersja web) |
| `zastosowania.md` / `.html` | dokument wewnętrzny: zastosowania, dowody zapotrzebowania, narracja |
| `research.md` | fakty ze źródłami (URL, data); z niego cytują pozostałe dokumenty |
| `fakty.md` | karta faktów: każda liczba ze statusem zmierzone / model / szacunek / plan |
| `parametry.json` | parametry modelu zasięgu do wykresów |
| `PYTANIA.md` | pytania do zespołu i przyjęte założenia |
| `RAPORT.md` | co zrobiono w nocy, linki, placeholdery, szkic maila |
| `prezentacja/project/` | źródła slajdów (deck na claude.ai) |
| `prezentacja/Rabyte_prezentacja.pdf` | zapasowy PDF prezentacji (offline) |
| `prezentacja/QA.md` | pytania jury i odpowiedzi |
| `rysunki/` | wykresy, schematy i rendery CAD (jasne do dokumentu, ciemne do slajdów) |
| `cad/` | pliki STEP z Onshape |

## Aktualizacja po nowych pomiarach

1. Zmień wartości w `parametry.json` (np. `K_db`, `progi_dbc`, `oddech_zasieg_m`, `wiazka_deg`) i liczby w `fakty.md`.
2. `python docs/gen_wykresy.py`: odświeża `rysunki/echo_odleglosc_*`, `mapa_zasiegu_*`, `zasieg_cele_*`.
3. Schematy: `python docs/gen_schematy.py`. Rendery CAD: `python docs/render_cad.py` (wymaga `pip install gmsh`).
4. PDF dokumentacji (PowerShell / Git Bash):
   `"/c/Program Files (x86)/Microsoft/Edge/Application/msedge.exe" --headless=new --no-pdf-header-footer --virtual-time-budget=8000 --print-to-pdf="C:/Users/Rudolf/BHL2026/bhl-2026/docs/Rabyte_dokumentacja_techniczna.pdf" "file:///C:/Users/Rudolf/BHL2026/bhl-2026/docs/dokumentacja.html"`
5. Liczby w tekście dokumentacji i na slajdach zmień ręcznie: w `dokumentacja.html` (sekcje 7 i nagłówek), a w decku na slajdach `liczby`, `zasieg` i `offgrid`. Zapasowy PDF decku: `python docs/prezentacja/build_offline.py`.
