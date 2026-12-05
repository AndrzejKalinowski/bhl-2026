# CLAUDE.md

## Raspberry Pi

- Adres: `10.121.220.220`
- Login: `admin` (hasło podaje użytkownik — nie trzymamy go w repo)
- Połączenie: `ssh admin@10.121.220.220` (na Windows brak `sshpass` — do nieinteraktywnego logowania hasłem używać Pythona + `paramiko`)
- Przygotowanie systemu: `setup_pi.sh` (kopiowany do `~/setup_pi.sh` i uruchamiany na Pi)

## Git

- Każdą skończoną zmianę commitujemy (małe, opisowe commity po polsku).
- Pracujemy na `master`; osobną gałąź zakładamy tylko, gdy jest realna potrzeba (np. eksperyment, który może zepsuć działający kod, albo równoległa praca kilku osób na tym samym pliku).
- Dane pomiarowe (`*.npy`) nie trafiają do repo — zostają na Pi.
