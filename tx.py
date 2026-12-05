#!/usr/bin/env python3
"""Komendy do nadajnika CW (XIAO ESP32C3 + nRF24, firmware esp-nosna).

Uzycie: python3 tx.py "CW 83 0" STATUS      |  python3 tx.py OFF
Uwaga: otwarcie portu zwykle resetuje XIAO (nosna gasnie), dlatego skrypt czeka do 4 s
na READY i dopiero wtedy wysyla komendy (kazda odpowiada OK). Po zamknieciu portu nosna
zostaje wlaczona.
"""
import os
import sys
import time

import serial

PORT = os.environ.get(
    "TX_PORT", "/dev/serial/by-id/usb-Espressif_USB_JTAG_serial_debug_unit_14:63:93:BD:94:A0-if00")

s = serial.Serial(PORT, 115200, timeout=0.3)
t0, buf = time.time(), b""
while b"READY" not in buf and time.time() - t0 < 4:
    buf += s.read(256)
for c in sys.argv[1:]:
    s.write((c + "\n").encode())
    time.sleep(0.3)
    print(c, "->", s.read(256).decode(errors="replace").strip())
s.close()
