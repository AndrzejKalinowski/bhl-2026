#!/usr/bin/env python3
"""Reczne sterowanie obrotnica z terminala (laptop albo Pi).

Uzycie:  python obrotnica_term.py [port]      np. COM9 albo /dev/ttyACM0 (domyslnie szuka Pico)

Wpisuj komendy firmware (GOTO 90, MOVE -15, HOME, POS?, SPEED 30, RUN 40, HOLD 15, EN 0, STOP...)
albo skroty:  +  /  -      obrot o +10 / -10 st     ++ / --   o +90 / -90 st
              p            POS?                     s         STOP
              h            HOME                     q         wyjscie
Odpowiedzi Pico (OK / ERR / DONE / POS) pojawiaja sie na biezaco.
"""
import sys
import threading
import time

import serial

SHORT = {"+": "MOVE 10", "-": "MOVE -10", "++": "MOVE 90", "--": "MOVE -90",
         "p": "POS?", "s": "STOP", "h": "HOME"}


def find_port():
    if len(sys.argv) > 1:
        return sys.argv[1]
    from serial.tools import list_ports
    for p in list_ports.comports():
        if p.vid == 0x2E8A:                          # Raspberry Pi (Pico)
            return p.device
    raise SystemExit("Nie widze Pico - podaj port, np. python obrotnica_term.py COM9")


def reader(s):
    while True:
        try:
            line = s.readline().decode(errors="replace").strip()
        except Exception:
            print("\n[port zamkniety]"); return
        if line:
            print(f"\r  << {line}\n> ", end="", flush=True)


port = find_port()
try:
    s = serial.Serial(port, 115200, timeout=0.2)
except serial.SerialException as e:
    raise SystemExit(f"Nie moge otworzyc {port}: {e}\n(zamknij Monitor portu w Arduino IDE / VS Code)")
time.sleep(0.2)
s.reset_input_buffer()
threading.Thread(target=reader, args=(s,), daemon=True).start()
print(__doc__.split("\n\n", 1)[1])
print(f"Polaczono z {port}.")
s.write(b"CFG?\n")
try:
    while True:
        cmd = input("> ").strip()
        if cmd in ("q", "quit", "exit"):
            break
        if cmd:
            s.write((SHORT.get(cmd, cmd) + "\n").encode())
            time.sleep(0.05)
except (KeyboardInterrupt, EOFError):
    pass
finally:
    s.close()
