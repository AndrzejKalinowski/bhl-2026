#!/usr/bin/env python3
"""Sterowanie obrotnica reflektora (Pico W, firmware obrotnica/obrotnica.ino) z Raspberry Pi.

Protokol: jedna komenda na linie; odpowiedz "OK ..." / "ERR ..." od razu, koniec ruchu
osobna linia "DONE <kat>". Ta klasa ukrywa to: goto() czeka na DONE.

Z linii polecen:
  python3 obrotnica.py pos
  python3 obrotnica.py home
  python3 obrotnica.py goto 90
  python3 obrotnica.py move -15
  python3 obrotnica.py scan -90 90 10 [postoj_s]    # krok po kroku, wypisuje kat na kazdym postoju
"""
import glob
import os
import sys
import time

import serial


def find_port():
    if os.environ.get("ROT_PORT"):
        return os.environ["ROT_PORT"]
    ports = sorted(glob.glob("/dev/serial/by-id/usb-Raspberry_Pi_Pico*"))
    if not ports:
        raise FileNotFoundError("nie widze Pico W na USB (ustaw ROT_PORT)")
    return ports[0]


class Rotator:
    SETTLE = 0.2              # drgania reflektora po zatrzymaniu [s] - przed pomiarem radarem

    def __init__(self, port=None):
        self.s = serial.Serial(port or find_port(), 115200, timeout=0.05)
        time.sleep(0.2)
        self.s.reset_input_buffer()
        self.buf = b""
        self.cmd("PING")
        self.cmd("HOLD 0")        # zasilanie z baterii: cewki bez pradu na postoju (prad tylko w ruchu)

    def _lines(self, timeout):
        end = time.time() + timeout
        while time.time() < end:
            d = self.s.read(1)
            if d and self.s.in_waiting:
                d += self.s.read(self.s.in_waiting)
            self.buf += d
            while b"\n" in self.buf:
                line, self.buf = self.buf.split(b"\n", 1)
                line = line.decode(errors="replace").strip()
                if line:
                    yield line
        raise TimeoutError("obrotnica: brak odpowiedzi")

    def cmd(self, c, timeout=2.0):
        """Wysyla komende, zwraca jej odpowiedz (OK/POS/CFG...); stare linie DONE pomija."""
        self.s.write((c + "\n").encode())
        for line in self._lines(timeout):
            if line.startswith("ERR"):
                raise RuntimeError(f"obrotnica {c}: {line}")
            if not line.startswith(("DONE", "READY")):
                return line

    def wait_done(self, timeout=60.0):
        for line in self._lines(timeout):
            if line.startswith("DONE"):
                return float(line.split()[1])
            if line.startswith("ERR"):
                raise RuntimeError(f"obrotnica: {line}")

    def pos(self):
        _, a, moving, homed, reed = self.cmd("POS?").split()
        return float(a), moving == "1", homed == "1", reed == "1"

    def home(self, timeout=90.0):
        self.cmd("HOME")
        return self.wait_done(timeout)

    def goto(self, deg, wait=True, timeout=60.0, settle=True):
        self.cmd(f"GOTO {deg:.2f}")
        if not wait:
            return None
        a = self.wait_done(timeout)
        if settle:
            time.sleep(self.SETTLE)
        return a

    def move(self, deg, **kw):
        a, _, _, _ = self.pos()
        return self.goto(a + deg, **kw)

    def scan(self, start, stop, step):
        """Generator: ustawia kolejne katy i oddaje kat po kazdym zatrzymaniu (pomiar w petli)."""
        n = int(round((stop - start) / step))
        for i in range(n + 1):
            yield self.goto(start + i * step)

    def close(self):
        self.s.close()


if __name__ == "__main__":
    r = Rotator()
    try:
        c = sys.argv[1] if len(sys.argv) > 1 else "pos"
        if c == "pos":
            print("kat %.2f  ruch %d  zbazowana %d  kontaktron %d" % r.pos())
            print(r.cmd("CFG?"))
        elif c == "home":
            print("zbazowano, kat", r.home())
        elif c == "goto":
            print("kat", r.goto(float(sys.argv[2])))
        elif c == "move":
            print("kat", r.move(float(sys.argv[2])))
        elif c == "scan":
            a0, a1, st = map(float, sys.argv[2:5])
            dwell = float(sys.argv[5]) if len(sys.argv) > 5 else 0.5
            for a in r.scan(a0, a1, st):
                print(f"postoj {a:7.2f} st", flush=True)
                time.sleep(dwell)
        else:
            print(r.cmd(" ".join(sys.argv[1:])))
    finally:
        r.close()
